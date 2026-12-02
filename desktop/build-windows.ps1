<#
.SYNOPSIS
  Build (and install) the UTP desktop app for Windows from this repository.

.DESCRIPTION
  Makes desktop\dist\UTP-Setup-<version>.exe, installs it for this user (Start menu and desktop shortcut,
  no admin needed) and points the installed app at this git checkout, so what you do in the app (new words,
  batches, languages) lands here, ready to commit and push. File > Update from Gitea (or GitHub) in the app pulls this
  checkout; rebuild only when desktop\package.json (the Electron version) changes.

  Needs Python 3.8+ (winget install Python.Python.3.12) and Node.js 18+ (winget install OpenJS.NodeJS.LTS).

  Easiest: double-click desktop\Build UTP.bat. Typing .\desktop\build-windows.ps1 alone fails with "running scripts
  is disabled on this system" (Windows' default); the .bat and the command below allow this script for one run only.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File desktop\build-windows.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File desktop\build-windows.ps1 -Pull -Test
#>
param(
  [switch]$Pull,       # git pull --ff-only first
  [switch]$Test,       # run the engine tests before building
  [switch]$NoInstall,  # build only; don't install or touch settings
  [switch]$Clean       # reinstall node_modules and remove old builds
)
$ErrorActionPreference = "Stop"
$Desktop = $PSScriptRoot
$Repo = (Resolve-Path (Join-Path $Desktop "..")).Path
$env:PYTHONUTF8 = "1"

function Step($text) { Write-Host "`n== $text" -ForegroundColor Cyan }
function Fail($text) { Write-Host "`n$text" -ForegroundColor Red; exit 1 }

# A real Python 3.8+ (not the Microsoft Store placeholder).
function Find-Python {
  $candidates = @(@("py", "-3"), @("python"))
  $local = Join-Path $env:LOCALAPPDATA "Programs\Python"
  if (Test-Path $local) {
    Get-ChildItem $local -Directory -Filter "Python3*" | Sort-Object Name -Descending | ForEach-Object {
      $exe = Join-Path $_.FullName "python.exe"
      if (Test-Path $exe) { $candidates += , @($exe) }
    }
  }
  foreach ($c in $candidates) {
    try {
      $extra = @($c | Select-Object -Skip 1)
      & $c[0] @extra -c "import sys; sys.exit(sys.version_info < (3, 8))" 2>$null | Out-Null
      if ($LASTEXITCODE -eq 0) { return , $c }
    } catch { }
  }
  return $null
}

Step "Checking tools"
$py = Find-Python
if (-not $py) { Fail "Python 3.8+ was not found. Install it:  winget install Python.Python.3.12   then run this again." }
$pyExe = $py[0]; $pyArgs = @($py | Select-Object -Skip 1)
Write-Host ("Python: " + (& $pyExe @pyArgs -c "import sys; print(sys.executable, sys.version.split()[0])"))
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Fail "Node.js was not found. Install it:  winget install OpenJS.NodeJS.LTS   then run this again." }
Write-Host ("Node:   " + (node --version))

if ($Pull) {
  Step "Updating from the server (git pull)"
  git -C $Repo pull --ff-only
  if ($LASTEXITCODE -ne 0) { Fail "git pull failed (offline, or your changes conflict: commit or stash them first)." }
}

if ($Test) {
  Step "Running the engine tests"
  foreach ($t in @("test_vulcan_pack.py", "test_builder.py", "test_interlingua.py", "test_offline_tools.py", "test_app.py")) {
    & $pyExe @pyArgs (Join-Path $Repo "utp\tests\$t") | Select-Object -Last 1
    if ($LASTEXITCODE -ne 0) { Fail "utp\tests\$t failed; not building." }
  }
}

Push-Location $Desktop
try {
  if ($Clean) {
    Step "Cleaning"
    foreach ($d in @("node_modules", "dist")) { if (Test-Path $d) { Remove-Item -Recurse -Force $d } }
  }
  if (-not (Test-Path "node_modules\electron-builder") -or -not (Test-Path "node_modules\electron\install.js")) {
    Step "Installing Electron (first time only)"
    npm install --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { Fail "npm install failed." }
  }
  # Newer npm may skip dependencies' install scripts; Electron's fetches the window runtime that `npm start`
  # and Start UTP.bat use (the installer build downloads its own), so run it if it did not.
  if (-not (Test-Path "node_modules\electron\dist\electron.exe")) {
    Step "Fetching the Electron runtime"
    node node_modules\electron\install.js
    if ($LASTEXITCODE -ne 0) { Fail "Could not fetch Electron (offline?)." }
  }
  Step "Building the installer"
  npm run dist:win
  if ($LASTEXITCODE -ne 0) { Fail "The build failed (see above)." }
} finally { Pop-Location }

$version = (Get-Content (Join-Path $Desktop "package.json") -Raw | ConvertFrom-Json).version
$setup = Join-Path $Desktop "dist\UTP-Setup-$version.exe"
if (-not (Test-Path $setup)) { Fail "Expected $setup but it is not there." }
Write-Host "Built: $setup"
Write-Host ("Or run without installing: " + (Join-Path $Desktop "dist\win-unpacked\UTP.exe"))

if ($NoInstall) { exit 0 }

Step "Pointing the app at this checkout"
# The installed app reads "desktop": {"repo": ...} from ~/.utp/config.json and works in that folder.
$code = "import sys; sys.path.insert(0, sys.argv[1]); from utp.core import config as C; C.update({'desktop': {'repo': sys.argv[1]}}); print(C.path())"
& $pyExe @pyArgs -c $code $Repo
if ($LASTEXITCODE -ne 0) { Fail "Could not save the setting." }

Step "Installing for this user"
Get-Process UTP -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Process -FilePath $setup -ArgumentList "/S" -Wait
# electron-builder installs per-user apps under the package name (utp-desktop)
$installed = @("utp-desktop", "UTP") | ForEach-Object { Join-Path $env:LOCALAPPDATA "Programs\$_\UTP.exe" } | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($installed) {
  Write-Host "Installed: $installed" -ForegroundColor Green
  Write-Host "Start it from the Start menu or the UTP icon on your desktop."
} else {
  Write-Host "The installer ran; if UTP is not in the Start menu, double-click $setup." -ForegroundColor Yellow
}
