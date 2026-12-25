[CmdletBinding()]
param(
  [string]$Python = "",
  [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot

# Keep pip/PyInstaller work files inside the checkout. Some Windows profiles
# deny child processes the use of the system temp directory during cleanup.
$buildTemp = Join-Path $repoRoot ".tmp-build"
New-Item -ItemType Directory -Force -Path $buildTemp | Out-Null
$env:TEMP = $buildTemp
$env:TMP = $buildTemp

if (-not $Python) {
  $candidates = @()
  if ($env:HORNET_HOST_BUILD_PYTHON) {
    $candidates += $env:HORNET_HOST_BUILD_PYTHON
  }
  $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
  if ($pyLauncher) {
    try {
      $candidate = & $pyLauncher.Source -3.11 -c "import sys; print(sys.executable)" 2>$null
      if ($candidate) {
        $candidates += $candidate.Trim()
      }
    } catch {
      # Fall through to a PATH lookup below.
    }
  }
  $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
  if ($pythonCommand) {
    $candidates += $pythonCommand.Source
  }
  $Python = $candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
}

if (-not $Python) {
  throw "Python 3.11 was not found. Pass -Python <path-to-python.exe>."
}
$pythonVersion = & $Python -c "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')"
if ($pythonVersion -ne "3.11") {
  throw "Python 3.11 is required for this build; found $pythonVersion."
}
$pythonBits = & $Python -c "import struct; print(struct.calcsize('P') * 8)"
if ($pythonBits -ne "64") {
  throw "A 64-bit Python 3.11 is required for the x64 build; found $pythonBits-bit."
}

$venv = Join-Path $repoRoot ".build-venv"
$venvPython = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path -LiteralPath $venvPython)) {
  & $Python -m venv $venv
  if ($LASTEXITCODE -ne 0) { throw "Failed to create the build virtual environment." }
}
if (-not $SkipInstall) {
  & $venvPython -m pip install `
    --disable-pip-version-check `
    --no-cache-dir `
    --only-binary=:all: `
    --timeout 20 `
    --retries 1 `
    -r (Join-Path $repoRoot "requirements-build.txt")
  if ($LASTEXITCODE -ne 0) { throw "Failed to install build requirements." }
}

$env:PYTHONPATH = Join-Path $repoRoot "src"
$version = (& $venvPython -c "from hornet_host_core.version import HOST_VERSION; print(HOST_VERSION)").Trim()
if (-not $version) { throw "Could not read HOST_VERSION." }

$artifactDir = Join-Path $repoRoot "artifacts"
$rawDist = Join-Path $artifactDir "raw"
$workPath = Join-Path $repoRoot "build\pyinstaller"
$specPath = Join-Path $repoRoot "build"
if (Test-Path -LiteralPath $artifactDir) {
  Remove-Item -LiteralPath $artifactDir -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $rawDist | Out-Null

& $venvPython -m PyInstaller `
  --noconfirm `
  --clean `
  --onedir `
  --console `
  --name HornetHostCore `
  --distpath $rawDist `
  --workpath $workPath `
  --specpath $specPath `
  --paths (Join-Path $repoRoot "src") `
  (Join-Path $repoRoot "src\hornet_host_entry.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

$versionedDir = Join-Path $artifactDir "hornet-host-core-$version-windows-x64"
New-Item -ItemType Directory -Force -Path $versionedDir | Out-Null
$builtDir = Join-Path $rawDist "HornetHostCore"
if (-not (Test-Path -LiteralPath (Join-Path $builtDir "HornetHostCore.exe"))) {
  throw "Expected executable directory not found: $builtDir"
}
Copy-Item -Path (Join-Path $builtDir "*") -Destination $versionedDir -Recurse -Force
Remove-Item -LiteralPath $rawDist -Recurse -Force
Copy-Item -LiteralPath (Join-Path $repoRoot "config.example.json") -Destination (Join-Path $versionedDir "config.example.json") -Force
$archive = Join-Path $artifactDir "hornet-host-core-$version-windows-x64.zip"
if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive -Force }
Compress-Archive -Path (Join-Path $versionedDir "*") -DestinationPath $archive
Remove-Item -LiteralPath $buildTemp -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "Built:"
Write-Host "  $versionedDir"
Write-Host "  $archive"
