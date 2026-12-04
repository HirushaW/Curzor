# Builds CurzorSetup-<version>.exe on Windows. Run from the repo root in PowerShell:
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
# Needs: Python 3.12 (x64) on PATH as "py -3.12" or "python", and Inno Setup 7 installed.
# Steps follow docs/INSTALLER.md section 4.
param(
    [switch]$SkipTests,
    [string]$Python = ""
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$version = (Select-String -Path curzor\__init__.py -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
Write-Host "Building Curzor $version"

# 1. Virtual environment with the hash-locked requirements: pip refuses any wheel whose
#    SHA-256 is not in requirements-dev.lock, so a swapped package on the index can't get
#    into an installer that runs as admin. (pip itself comes from the Python install.)
if (-not (Test-Path .venv)) {
    if ($Python) { & $Python -m venv .venv }
    elseif (Get-Command py -ErrorAction SilentlyContinue) { py -3.12 -m venv .venv }
    else { python -m venv .venv }
}
$py = ".venv\Scripts\python.exe"
& $py -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version"
& $py -m pip install --require-hashes --only-binary :all: -r requirements-dev.lock
if ($LASTEXITCODE) { throw "pip install failed" }

# 2. Tests
if (-not $SkipTests) {
    $env:QT_QPA_PLATFORM = "offscreen"
    & $py -m pytest -q
    if ($LASTEXITCODE) { throw "tests failed" }
    Remove-Item Env:\QT_QPA_PLATFORM
}

# 3. Model checksum
& $py -c "from curzor import paths; p = paths.verify_model(paths.model_path()); assert p is None, p"
if ($LASTEXITCODE) { throw "model check failed" }

# 4. PyInstaller one-folder build
& $py -m PyInstaller --noconfirm --clean packaging\curzor.spec
if ($LASTEXITCODE) { throw "PyInstaller failed" }

# 5. Smoke test the built exe (windowed exe: results go to a JSON file)
New-Item -ItemType Directory -Force build | Out-Null
$st = Start-Process -FilePath dist\Curzor\Curzor.exe -ArgumentList "--self-test", "--self-test-out", "build\self-test.json" -Wait -PassThru
Get-Content build\self-test.json
if ($st.ExitCode -ne 0) { throw "self-test failed (exit $($st.ExitCode))" }

# 6. Visual C++ runtime, downloaded once at build time and embedded in Setup
New-Item -ItemType Directory -Force packaging\redist | Out-Null
$redist = "packaging\redist\vc_redist.x64.exe"
if (-not (Test-Path $redist)) {
    Invoke-WebRequest -Uri "https://aka.ms/vc14/vc_redist.x64.exe" -OutFile $redist
}
$sig = Get-AuthenticodeSignature $redist
if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "Microsoft Corporation") {
    throw "vc_redist.x64.exe is not validly signed by Microsoft ($($sig.Status))"
}
$vc = [Version](Get-Item $redist).VersionInfo.FileVersion
Write-Host "Bundling VC++ runtime $vc"

# 7. Compile the installer
# Prefer the Inno Setup 7 install folders: an older Inno Setup 6 on PATH (as on GitHub's
# Windows runners) does not know SetupArchitecture and would fail to compile.
$candidates = @("$env:ProgramFiles\Inno Setup 7\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe")
$onPath = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if ($onPath) { $candidates += $onPath.Source }
# (ISCC.exe's file-version resource is not a reliable major-version check, so go by the
# "Inno Setup 7" install folder name.)
$iscc = $candidates | Where-Object { (Test-Path $_) -and ($_ -match '\\Inno Setup 7\\') } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 7 (ISCC.exe) not found. Install it from https://jrsoftware.org/isdl.php" }
Write-Host "Using $iscc (file version '$((Get-Item $iscc).VersionInfo.FileVersion)')"
& $iscc "/DAppVersion=$version" "/DVCMajor=$($vc.Major)" "/DVCMinor=$($vc.Minor)" "/DVCBld=$($vc.Build)" packaging\installer.iss
if ($LASTEXITCODE) { throw "ISCC failed" }
Get-ChildItem Output\CurzorSetup-*.exe | ForEach-Object { Write-Host "Built $($_.FullName) ($([math]::Round($_.Length / 1MB)) MB)" }
