param([ValidateRange(1024, 65535)][int]$Puerto = 5000)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
& '.\.venv\Scripts\python.exe' run.py --port $Puerto
exit $LASTEXITCODE
