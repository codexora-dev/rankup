$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    py -3.14 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create Python 3.14 environment." }
}
& $python -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
& $python -m PyInstaller --noconfirm --distpath $PSScriptRoot RankUp.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }
Write-Host (Join-Path $PSScriptRoot "RankUp.exe")

