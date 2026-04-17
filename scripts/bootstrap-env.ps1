$root = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $root ".env"
$localExample = Join-Path $root ".env.local.example"
$genericExample = Join-Path $root ".env.example"

if (Test-Path $envFile) {
    Write-Host ".env already exists at $envFile"
    exit 0
}

$exampleFile = $null
if (Test-Path $localExample) {
    $exampleFile = $localExample
} elseif (Test-Path $genericExample) {
    $exampleFile = $genericExample
}

if (-not $exampleFile) {
    Write-Error "No env template found. Expected .env.local.example or .env.example in $root"
    exit 1
}

Copy-Item $exampleFile $envFile
Write-Host "Created .env from $(Split-Path -Leaf $exampleFile) at $envFile"
