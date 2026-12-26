# Hornet Host Core

Standalone local project-file service for Hornet.

- **Host version:** `0.1.0`
- **API version:** `1`
- **Status:** initial Core extraction (pre-release)
- **First packaging target:** Windows x64

This component serves Hornet's editor over an authenticated loopback HTTP API.
It contains the project-file operations needed by Hornet, but no Demucs,
MuScriptor, PianoTrans, MuseScore, or other optional AI/tool integrations. The
main Hornet repository's Windows Electron app starts this Core, validates its
health, and manages its lifecycle; the browser/Vite development path starts the
Core separately. See [docs/RELATIONSHIP.md](docs/RELATIONSHIP.md).

This is a separate companion repository. The original local Host installation
remains untouched and is not a runtime dependency of this Core.

## Public repositories

The Host Core is published as a standalone public companion repository at
https://github.com/jsk2562863/hornet-host-core, separate from the main Hornet
repository at https://github.com/jsk2562863/hornet.

For the shared two-repository development environment, including Hornet's
browser/Electron setup, see Hornet's
[Development Setup](https://github.com/jsk2562863/hornet/blob/main/DEVELOPMENT_SETUP.md).

The Core's project/file implementation was adapted from the existing local
Host, with optional tool routes excluded. It does not import or depend on that
original installation at runtime.

## Core scope

- List, read, save, rename, and delete projects.
- Save and delete project materials.
- List and import files from the inbox.
- Preserve the existing `.dhf` request/response behavior.
- Preserve atomic `.dhf` replacement.
- Do not move or rename project materials automatically on startup.

Legacy material subfolders are still visible in the read-only project-material
listing, but they are not migrated. See [docs/MIGRATION.md](docs/MIGRATION.md).

## Requirements

- Python 3.11 or newer for running from source
- No Python packages are required at runtime
- PowerShell 5.1 or newer and Python 3.11 x64 for building the Windows executable

The Windows application folder produced by the build script embeds Python and
does not require a Python installation on the target computer.

On Windows, if `python` is not on `PATH`, use `py -3.11` in the commands below.

## Run from source

```powershell
$env:PYTHONPATH = "src"
python -m hornet_host_core --config config.example.json --token "replace-me"
```

Or let the Host generate a per-launch token:

```powershell
$env:PYTHONPATH = "src"
python -m hornet_host_core --config config.example.json
```

The generated token is printed to standard error only and is not written to
the Host log. For application-managed launches, pass the token with the
`HORNET_HOST_TOKEN` environment variable.

The placeholder tokens in the examples above are exclusively for isolated local
development and must never be used in production or reused as real credentials.

Useful checks:

```powershell
$env:PYTHONPATH = "src"
python -m hornet_host_core --version
python -m hornet_host_core --config config.example.json --print-config
python -m unittest discover -s tests -v
```

## Build the Windows executable

From the repository root, with Python 3.11 x64 available:

```powershell
.\scripts\build-windows.ps1
```

The script creates the repository-local `.build-venv`, installs the pinned
PyInstaller build dependency, and writes the executable folder and `.zip` under
`artifacts/`. See [docs/WINDOWS_PACKAGING.md](docs/WINDOWS_PACKAGING.md) for the
full prerequisites, output layout, and PowerShell execution-policy fallback.

## Configuration

Configuration precedence is:

1. Command-line options
2. Environment variables
3. JSON config file (`--config` or `HORNET_HOST_CONFIG`)
4. Platform-appropriate defaults

Supported settings:

| Setting | CLI | Environment |
| --- | --- | --- |
| Projects directory | `--projects-dir` | `HORNET_HOST_PROJECTS_DIR` |
| Inbox directory | `--inbox-dir` | `HORNET_HOST_INBOX_DIR` |
| Material/output directory | `--materials-dir` | `HORNET_HOST_MATERIALS_DIR` |
| Log directory | `--log-dir` | `HORNET_HOST_LOG_DIR` |
| Port | `--port` | `HORNET_HOST_PORT` |
| Allowed browser origins | `--allowed-origin` (repeatable) | `HORNET_HOST_ALLOWED_ORIGINS` (comma-separated) |

The default project directory is `Documents/Hornet Projects` under the user's
home directory. Inbox, material/output, and log defaults live under the
platform application-data directory (`%LOCALAPPDATA%\Hornet\Host` on Windows).
The default port is `8320`. The server always binds to `127.0.0.1`; there is no
option to expose it on another interface.

Pointing `projects_dir` at an existing folder reads and writes that folder, but
does not move any existing project or material. For a Hornet installation that
already uses another project folder, set the configured path explicitly.

The example `config.example.json` uses Windows environment-variable syntax.
Paths are resolved relative to the config file when relative entries are used
there.

## Authentication and origins

Every API request except CORS `OPTIONS` preflight requires:

```text
Authorization: Bearer <per-launch-token>
```

Requests without a valid token receive `401`. The token is per launch and must
not be written into persistent project files. A random token is generated when
neither `--token` nor `HORNET_HOST_TOKEN` is supplied.

If a request has an `Origin` header, it must match an origin configured in
`allowed_origins`. There is no wildcard or `null` origin support. Allowed
origins receive CORS response headers; disallowed origins receive `403`.
The default allow-list is empty. For Vite development, add the frontend origin,
for example:

```powershell
--allowed-origin http://127.0.0.1:3000
```

The Host's default empty allow-list is deliberate: browser callers must be
explicitly configured and still need the per-launch token.

## API and documentation

- [docs/API.md](docs/API.md) — endpoints, request formats, response formats,
  authentication, origins, capabilities, and removed optional routes.
- [docs/RELATIONSHIP.md](docs/RELATIONSHIP.md) — relationship to the main
  Hornet repository and the integration contract.
- [docs/MIGRATION.md](docs/MIGRATION.md) — why startup migration was removed
  and how legacy material folders are handled.
- [docs/WINDOWS_PACKAGING.md](docs/WINDOWS_PACKAGING.md) — build and artifact
  instructions.
- [LICENSING.md](LICENSING.md) — licensing decision, remaining provenance
  question, and dependencies.

## Safety notes

- The Host rejects paths outside its configured project, inbox, and
  material/output roots.
- `.dhf` project saves and material writes use temporary files and atomic
  replacement.
- `.dhf` files and the instance lock file cannot be overwritten or deleted
  through material endpoints.
- One Host process locks the configured projects directory; a second process
  using the same directory refuses to start.
- There is no automatic migration, no source import, and no destructive
  cleanup on startup.
- This is still a local service. Do not expose it to a network interface or
  share its token.

## License

The Hornet Host Core is intended to be distributed under the MIT License; see
[LICENSE](LICENSE). The original local Host provenance and the remaining
ownership confirmation are recorded in [LICENSING.md](LICENSING.md). The
optional tools listed in [docs/RELATIONSHIP.md](docs/RELATIONSHIP.md) are
outside this repository and its licensing scope.
