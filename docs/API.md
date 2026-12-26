# Host Core API

Host Core API version: **1**  
Host executable version: **0.1.0**

The server listens on `http://127.0.0.1:<port>` by default. The existing Hornet
development proxy strips a frontend `/host` prefix; the Host itself receives
the paths documented here without that prefix.

## Authentication

All requests except CORS preflight (`OPTIONS`) require:

```http
Authorization: Bearer <per-launch-token>
```

Missing or invalid tokens receive `401 Unauthorized` with
`WWW-Authenticate: Bearer`. There is no unauthenticated health or read endpoint.

The token comes from `--token` or `HORNET_HOST_TOKEN`. If neither is supplied,
the process generates a random token for that launch and prints it once to
standard error. The token is not written to the Host log.

## Origin validation and CORS

If an `Origin` header is present, it must exactly match an entry in
`allowed_origins`. Wildcard and `null` origins are rejected during
configuration. Requests from disallowed origins receive `403`.

For an allowed origin, the Host sends:

```http
Access-Control-Allow-Origin: <configured origin>
Vary: Origin
```

Preflight `OPTIONS` requests from allowed origins are answered without a token:

```http
Access-Control-Allow-Methods: GET, POST, OPTIONS
Access-Control-Allow-Headers: Authorization, Content-Type
Access-Control-Max-Age: 600
```

Requests without an `Origin` header are allowed when the token is valid; this
supports native clients and server-side local bridges.

## Health and status

### `GET /health`

Returns Host and API identity plus the Core capability list.

```json
{
  "ok": true,
  "service": "hornet-host-core",
  "host_version": "0.1.0",
  "api_version": "1",
  "capabilities": [
    "project.list",
    "project.read",
    "project.save",
    "project.rename",
    "project.delete",
    "project.materials.list",
    "material.save",
    "material.delete",
    "material.read",
    "inbox.list",
    "inbox.import",
    "inbox.open"
  ],
  "port": 8320,
  "pid": 1234,
  "time": 1760000000.0,
  "auth_required": true,
  "loopback_only": true
}
```

The capability list contains only Core features. Optional tools are not
advertised because they are not part of this executable.

## Project endpoints

### `GET /dhf/list`

Lists root-level `.dhf` files and `.dhf` files in project folders. The response
is compatible with the original Host:

```json
{
  "ok": true,
  "projects": [
    {
      "name": "Example",
      "project": "Example",
      "path": "C:\\Users\\example\\Documents\\Hornet Projects\\Example\\Example.dhf",
      "mtime": 1760000000.0,
      "size": 123456
    }
  ]
}
```

`project` is empty for a root-level file and contains the project folder name
for a project-folder file. Results are sorted newest-first.

### `GET /dhf/file?path=<path>`

Returns the raw bytes of a `.dhf` file. `path` must resolve inside the
configured `projects_dir`. Paths outside that root receive `403`; non-`.dhf`
files and missing files receive `404`.

### `POST /dhf/save?project=<name>`

Request body: raw `.dhf` ZIP bytes. The body must start with `PK\x03\x04` and
contain an end-of-central-directory marker in its last 65,557 bytes.

The Host writes to a temporary file in the project folder and atomically
replaces:

```text
<projects_dir>/<project>/<project>.dhf
```

The project name uses the legacy cleanup rules plus path-component validation.
An empty project parameter defaults to `未命名工程`. A successful response
matches the original Host:

```json
{
  "ok": true,
  "name": "Example",
  "path": "C:\\...\\projects\\Example\\Example.dhf",
  "bytes": 123456
}
```

This is the save/autosave path. `.dhf` serialization is unchanged.

### `POST /project/rename?from=<old>&to=<new>`

Renames a project folder and its `<name>.dhf`, plus a matching root-level
`.dhf` when present. Returns:

```json
{ "ok": true, "from": "Old", "to": "New" }
```

An existing destination folder receives `409`. An empty or dot-only name
receives `400`.

### `POST /project/delete?name=<name>`

Deletes the whole project folder and the matching root-level `<name>.dhf`.
This is intentionally irreversible and should be called only after the UI's
confirmation:

```json
{ "ok": true, "name": "Example", "removed": true }
```

## Material endpoints

### `POST /save?project=<name>&kind=<kind>&name=<file>`

Request body: raw file bytes. `kind` must be one of `audio`, `midi`, `stems`,
or `score`. Files are stored flat in the project root, as in the current Host:

```text
<projects_dir>/<project>/<name>
```

Material writes now use a temporary file and atomic replacement. Response:

```json
{ "path": "C:\\...\\projects\\Example\\clip.wav", "bytes": 1234 }
```

Names ending in `.dhf` and the instance lock filename are reserved and receive
`400`.

### `POST /delete?project=<name>&kind=<kind>&name=<file>`

Deletes a material in the project root or in a legacy `<kind>/` subfolder. The
kind whitelist and name validation are enforced. The response is
`{"ok": true}`, or `404` if nothing was found. `.dhf` and lock-file names cannot
be deleted through this endpoint.

### `GET /projects`

Compatibility read endpoint that lists projects and visible materials. It
reports flat audio/MIDI files and still lists legacy `audio`, `midi`, `stems`,
and `score` subfolders when they exist. It does not move anything.

### `GET /file?path=<path>`

Returns bytes from the configured material/output directory with
`Content-Type: audio/wav` for compatibility. The path must resolve inside
`materials_dir`; outside paths receive `403`.

## Inbox endpoints

### `GET /inbox`

Creates the inbox directory if needed and lists files:

```json
{
  "ok": true,
  "dir": "C:\\...\\Hornet\\Host\\inbox",
  "files": [
    { "name": "take.wav", "size": 1234, "mtime": 1760000000.0 }
  ]
}
```

### `GET /inbox/file?name=<name>`

Returns one inbox file's bytes. The filename is resolved against `inbox_dir`
and cannot escape it. Audio/MIDI content types follow the original Host
(`audio/wav`, `audio/mpeg`, `audio/midi`, and so on).

### `POST /inbox/open`

Opens the configured inbox directory in the operating system's file manager.
This is a convenience operation; no file path comes from the request.

## Removed optional routes

The following routes exist only in the original all-in-one Host and are not
implemented in the Core:

- `POST /open-tool`
- `POST /separate`
- `GET /jobs`
- `GET /jobs/<id>`
- `POST /muscriptor/ensure`

Optional tools and model integrations are outside this executable. See
[../README.md](../README.md) and [RELATIONSHIP.md](RELATIONSHIP.md).
The Core retains `GET /file` only as the `materials_dir` reader documented
above; there is no job creation, so it no longer serves job output.

## Error responses

Errors are JSON objects with an `error` field. Stable status usage:

- `400` — invalid name/kind, empty body, invalid content length, incomplete
  body, or invalid ZIP.
- `401` — missing or invalid bearer token.
- `403` — path outside a configured root or disallowed Origin.
- `404` — missing file/route.
- `409` — rename destination exists.
- `503` — atomic replacement could not complete because the file was busy.
- `500` — unexpected server error.

`OPTIONS` preflight success is `204` with no body.

## Compatibility notes

- The existing Core route names, query parameters, request bodies, and success
  response shapes are preserved where practical.
- Legacy `.dhf` files are read and written as raw bytes; no project
  serialization or schema change is made here.
- Authentication and origin validation are new mandatory checks. The main Hornet
  repository's packaged Windows bridge and Vite development proxy supply the
  token header and use allowed origins; browser clients must do the same.
- The old Host's automatic startup migration is intentionally not preserved.
  Legacy subfolders are left untouched and remain visible to `GET /projects`.
