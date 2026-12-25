# Legacy material layout and migration

## What the original Host did

The original local Host scanned every project on startup and moved files from
legacy `audio/`, `midi/`, `stems/`, and `score/` subfolders into the project's
flat root. It could also rename conflicting files.

That automatic behavior is intentionally removed from the Host Core.

## Current behavior

- Startup does not scan, move, rename, or delete project materials.
- Legacy subfolders remain where they are.
- The read-only `GET /projects` response still lists legacy subfolder contents
  under their kind, for compatibility with older clients.
- `GET /dhf/list`, `GET /dhf/file`, `POST /dhf/save`, renaming, and project
  deletion can be used without moving materials.
- New material writes go to the flat project root, preserving the existing
  current-layout behavior.
- The instance lock file `.hornet-host.lock` is a separate control file and is
  never treated as a project material.

## Future explicit migration

If a migration is needed for an older project, it must be a separate operation
with:

1. an explicit user confirmation;
2. a dry-run or preview listing;
3. a backup of every file before moving or renaming;
4. collision-safe naming and a written report; and
5. no implicit execution during Host startup.

No migration command is included in the 0.1.0 Core. This keeps the first
release focused on preserving existing files rather than rewriting project
layouts.
