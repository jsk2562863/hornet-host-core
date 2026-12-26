# Licensing

## Current status

The project owner has selected the MIT License for the Hornet Host Core. The
repository's [LICENSE](LICENSE) records that decision with the project-level
attribution "Hornet contributors".

The inspected original local Host files contained no explicit license file or
license header, and no license file was found in the inspected Host directory.
The provenance audit identified no substantial third-party code in the
retained Host Core project/file service, which uses only the Python standard
library at runtime, but it could not establish an individual author or
copyright holder from those original files. Nothing in this repository should
be read as a public-domain dedication or as identifying an individual author.
The "Hornet contributors" notice is the project-level attribution chosen for
this distribution; it does not assert a particular individual as the original
Host's author.

## Minimum outstanding rights question

Before public release, the project owner should confirm that they hold or
control the rights needed to license the original local Host-derived
project/file code under the MIT License. This is the minimum outstanding
rights question for the retained Host Core source. Any previously unrecorded
external snippets or contributors would need the same confirmation; no
specific third-party permission is known to be required for this source.

## Relationship to the original Host

The Core source was adapted from the original local Host's project/file
implementation; optional tool code and data are not included. The main Hornet
repository's root `LICENSE` is separate and is not copied here. This repository
has no runtime dependency on the main repository.

## Excluded tools and models

Demucs, MuScriptor, PianoTrans, MuseScore, external GUI tools, ffmpeg, and model
caches are not included in this repository or executable. Their licenses and
any redistribution obligations remain separate decisions and are outside the
Host Core licensing scope.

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
