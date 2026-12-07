$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    & py -3.11 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Instala Python 3.11 x64 y su lanzador py.' }
}
& $python -c 'import sys; assert sys.version_info[:2] == (3, 11)'
if ($LASTEXITCODE -ne 0) { throw 'El entorno virtual necesita Python 3.11.' }
& $python -m pip --use-feature=truststore install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'Falló la actualización de pip.' }
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Falló la instalación de dependencias.' }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Hay incompatibilidades entre dependencias.' }
& $python preparar.py
if ($LASTEXITCODE -ne 0) { throw 'Faltan recursos locales.' }
& $python inicializar_db.py
exit $LASTEXITCODE
