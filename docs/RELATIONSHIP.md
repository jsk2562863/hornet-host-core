# Relationship to the main Hornet repository

## Current relationship

The Host Core is a separate, versioned companion component. The main Hornet
repository remains the home of the editor, Electron shell, and SoundFont
assets. This repository contains only the local project-file service and its
packaging infrastructure.

This phase did not modify the Main Hornet repository. The original local Host
installation also remains untouched and is not a runtime dependency of the
Core.

## Why it is separate

- Host operations have their own security boundary: local filesystem access,
  authentication, and process lifecycle.
- The Host can be packaged as a small self-contained executable without
  bundling Electron or optional AI/tool dependencies.
- The API has an independent version that Hornet can validate at startup.
- Future optional tool packs can be released separately from core project
  operations.

## Intended integration contract

The following is the planned integration surface; the corresponding changes in
the main Hornet repository are a later task.

1. Hornet's desktop launcher starts the Host Core as a child process with a
   random loopback port, a per-launch token, and configured directories.
2. Hornet checks the Host's `/health` response and verifies `api_version`
   compatibility before enabling project operations.
3. Hornet supplies the token to the UI or a small same-origin local bridge. The
   token must not be committed, persisted in project data, or logged.
4. Hornet's UI sends the existing Host routes, with authentication added. The
   current renderer does not yet send a token, so it is not expected to talk to
   this Core without the later integration change.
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

See [../LICENSING.md](../LICENSING.md). The current Host source has no explicit
license file or header. The project owner must confirm the companion component's
license before public distribution. The Python standard library used by this
Core has its own Python license; no third-party runtime Python packages are
required.
