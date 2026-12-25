# Changelog

## 0.1.0 — 2026-12-26

- Initial extraction of the local project-file service as a standalone
  companion component.
- Preserved project `.dhf` listing, reading, atomic saving, renaming, and
  deletion behavior.
- Preserved material saving/deletion and inbox listing/import.
- Removed Demucs, MuScriptor, PianoTrans, MuseScore, and external tool-launch
  endpoints from the Core.
- Added explicit configuration for directories, loopback port, origins, and
  log location.
- Added Host/API version identifiers, health metadata, capability reporting,
  per-launch bearer-token authentication, origin validation, path validation,
  atomic material writes, and a project-directory instance lock.
- Removed automatic startup migration of legacy material folders.
- Added Windows packaging build script and tests using temporary directories.
