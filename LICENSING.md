# Licensing status

## Source code

The inspected original local Host files contained no explicit license file or
license header, and no license file was found in the inspected Host directory.
This companion repository therefore does not add or assert a license for the
Host Core source in this phase. The project owner must confirm the license for
the companion source before public distribution.

The Core source was adapted from the original local Host's project/file
implementation; optional tool code and data are not included.

The main Hornet repository's root `LICENSE` was not copied or modified. This
repository has no runtime dependency on the main repository.

## Runtime dependencies

The Host Core uses only the Python standard library at runtime (for example
`http.server`, `pathlib`, and Windows/POSIX file-locking modules). No
third-party Python packages are required or bundled by the Core.

Python itself is embedded into the Windows executable by the packaging step;
the Python Software Foundation license and notices should be included as part
of the final distribution review.

## Build-time tooling

`scripts/build-windows.ps1` installs PyInstaller `6.22.3` into a local build
virtual environment. PyInstaller is a build tool, not a runtime dependency.
Its own license/notice and the license/notice requirements of the produced
bootloader must be reviewed before distributing binaries.

## Optional tools and models

Demucs, MuScriptor, PianoTrans, MuseScore, external GUI tools, ffmpeg, and model
caches are not included in this repository or executable. Their licenses and
any redistribution obligations remain separate decisions.
