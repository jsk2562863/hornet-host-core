# Relationship to the main Hornet repository

## Current relationship

The Host Core is a separate, versioned companion component. The main Hornet
repository (`PUBLIC_HORNET_REPOSITORY_URL`, placeholder pending publication)
remains the home of the editor, Electron shell, and SoundFont assets. This
repository (`PUBLIC_HORNET_HOST_CORE_REPOSITORY_URL`, placeholder pending
publication) contains only the local project-file service and its packaging
infrastructure.

The original local Host installation remains untouched and is not a runtime
dependency of the Core. The main Hornet repository's Windows Electron build
stages this Core and manages its lifecycle.

## Why it is separate

- Host operations have their own security boundary: local filesystem access,
  authentication, and process lifecycle.
- The Host can be packaged as a small self-contained executable without
  bundling Electron or optional AI/tool dependencies.
- The API has an independent version that Hornet can validate at startup.
- Future optional tool packs can be released separately from core project
  operations.

## Integration contract

The main Hornet repository implements this contract for packaged Windows builds
and for Vite development:

1. Hornet's Windows desktop launcher starts the packaged Host Core as a child
   process with a random loopback port, a per-launch token, and configured
   directories.
2. Hornet checks the Host's `/health` response and verifies `api_version`
   compatibility before enabling project operations.
3. Electron main keeps the token and its same-origin bridge adds it to Host
   requests; the Vite development proxy injects it server-side. The token must
   not be committed, persisted in project data, logged, or exposed to the
   renderer.
4. Hornet's renderer sends the existing Host routes. The packaged bridge and
   development proxy strip the browser `Origin`; packaged use does not need a
   browser origin in the Host allow-list, while Vite development requires the
   frontend origin to be allowed explicitly.
5. On application exit, Hornet stops the Host child process. The Host's
   project-directory lock prevents an accidental second Core process from
   writing to the same projects.

The existing Host paths are intentionally unversioned to preserve compatibility.
`api_version` is the compatibility contract; if a future change requires an
incompatible path or payload shape, a new API version will be introduced.

## Optional tools

The following existing Host features are intentionally absent from this Core:

- Demucs separation and job APIs (`/separate`, `/jobs`, `/jobs/<id>`, `/file`)
- MuScriptor service startup (`/muscriptor/ensure`)
- External tool launching (`/open-tool`)

They remain candidates for separately versioned optional packs. They must not
be required for project creation, opening, saving, autosaving, import, rename,
or deletion.

## Licensing boundary

The project owner has selected the MIT License for the Host Core; see
[../LICENSE](../LICENSE) and [../LICENSING.md](../LICENSING.md). The original
local Host's project/file code was adapted into this repository, and the
original Host had no recorded license or author metadata. The minimum
remaining rights question is confirmation that the project owner holds or
controls the rights needed to license that adapted code under MIT. This does
not identify an individual author or dedicate the code to the public domain.
The Python standard library used by this Core has its own Python license; no
third-party runtime Python packages are required. The optional tools listed
above remain outside this repository's licensing scope.
