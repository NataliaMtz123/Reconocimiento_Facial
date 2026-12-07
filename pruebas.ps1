param([switch]$Navegador)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = '.\.venv\Scripts\python.exe'
& $python -m pip check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $python -m unittest discover -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if ($Navegador) {
    & $python -m tests.browser_check
    exit $LASTEXITCODE
}
