$root = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $root ".venv\Scripts\python.exe"

if (Test-Path $venvPython) {
    & $venvPython -m app.workers.run
    exit $LASTEXITCODE
}

$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) {
    & py -3.11 -m app.workers.run
    exit $LASTEXITCODE
}

$python = Get-Command python -ErrorAction SilentlyContinue
if ($python) {
    & python -m app.workers.run
    exit $LASTEXITCODE
}

Write-Error "Python 3.11 was not found. Install Python or create .venv first."
exit 1
