# Windows packaging

## Target

The first target is a Windows x64 Host Core application folder. It contains the
Host Core executable and an embedded Python 3.11 runtime. The target computer
does not need a separate Python installation.

The executable is a console build so that startup errors and an
auto-generated per-launch token are visible when it is run manually. The future
Hornet launcher can start it hidden and supply the token through
`HORNET_HOST_TOKEN`.

## Build prerequisites

- Windows x64
- PowerShell 5.1 or newer
- Python 3.11 for the build machine
- Network access to install the pinned build dependency; Python packages are
  installed only into the repository-local `.build-venv`
- PyInstaller `6.22.3` (installed by the script)

## Build

From the repository root:

```powershell
.\scripts\build-windows.ps1
```

If the local PowerShell execution policy blocks scripts, run it through:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build-windows.ps1
```

If Python 3.11 is not discovered automatically:

```powershell
.\scripts\build-windows.ps1 -Python "C:\Path\To\Python311\python.exe"
```

The script creates:

- `artifacts\hornet-host-core-<version>-windows-x64\HornetHostCore.exe`
- `artifacts\hornet-host-core-<version>-windows-x64\_internal\` (runtime files)
- `artifacts\hornet-host-core-<version>-windows-x64\config.example.json`
- `artifacts\hornet-host-core-<version>-windows-x64.zip`

Build intermediates are placed under `build\` and are ignored by Git. The
executable is built locally and is not signed by this script.

The onedir layout is deliberate: it avoids one-file temporary extraction at
startup and is more robust on machines with restrictive temporary-directory
policies. Keep the `.exe` and `_internal` directory together when installing
or launching the Host.

## Run the built executable

```powershell
$env:HORNET_HOST_TOKEN = "replace-with-a-per-launch-secret"
.\HornetHostCore.exe --config .\config.example.json
```

Passing the token through the environment avoids putting it in the process
command line. If neither the environment variable nor `--token` is supplied,
the executable generates a token for that process and prints it to standard
error; it is not written to the persistent log.

The process stays in the foreground until stopped. In the intended product
lifecycle, Hornet's desktop launcher will manage it as a child process and
terminate it on exit.

## Configuration and origins

The built executable behaves the same as running from source. See
[../README.md](../README.md) for configuration precedence and paths.

For a Vite development frontend, add the development origin explicitly:

```powershell
.\HornetHostCore.exe --config .\config.example.json `
  --allowed-origin http://127.0.0.1:3000
```

The Host always binds to `127.0.0.1`; there is no remote-bind switch.

## Not included in this build

- no Demucs, MuScriptor, PianoTrans, MuseScore, or other optional tools
- no original `.dhf` project data
- no Python installation on the target
- no code-signing or installer wrapper yet

Code signing, Windows SmartScreen reputation, installer integration, and
clean-machine release testing remain subsequent packaging work. See
[../LICENSING.md](../LICENSING.md) for the current source-license status.
