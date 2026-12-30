# Builds dist\VoucherWallet.exe and prints its MD5. Run from the project folder: .\build_windows_exe.ps1
# Only the code and the static folder go into the program; the data folder never does.
$ErrorActionPreference = "Stop"
$project = $PSScriptRoot
$build = Join-Path $env:TEMP "voucher-wallet-build"
$python = Join-Path $build "venv\Scripts\python.exe"

if (-not (Test-Path $python)) { python -m venv (Join-Path $build "venv") }
& $python -m pip install --quiet --disable-pip-version-check -r (Join-Path $project "requirements.txt") pyinstaller
if ($LASTEXITCODE) { throw "pip failed" }

# PyInstaller writes its log to stderr, which must not count as a failure.
$ErrorActionPreference = "Continue"
& $python -m PyInstaller --noconfirm --clean --onefile --name VoucherWallet --log-level WARN `
    --icon (Join-Path $project "static\icon.ico") --add-data "$project\static;static" `
    --distpath (Join-Path $project "dist") --workpath (Join-Path $build "work") --specpath $build `
    (Join-Path $project "main.py")
if ($LASTEXITCODE) { throw "PyInstaller failed" }

$exe = Join-Path $project "dist\VoucherWallet.exe"
"{0}  ({1:N0} MB)" -f $exe, ((Get-Item $exe).Length / 1MB)
"MD5 " + (Get-FileHash $exe -Algorithm MD5).Hash.ToLower()
