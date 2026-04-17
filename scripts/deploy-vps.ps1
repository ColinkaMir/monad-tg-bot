param(
    [Parameter(Mandatory = $true)]
    [string]$Host,

    [Parameter(Mandatory = $true)]
    [string]$User,

    [string]$TargetDir = "/opt/monat-tg-bot"
)

$root = Split-Path -Parent $PSScriptRoot

Write-Host "This script prints the upload/deploy commands for your VPS."
Write-Host ""
Write-Host "1. Upload project archive or copy repository contents"
Write-Host "   Example with scp:"
Write-Host "   scp -r `"$root`" $User@$Host:`"$TargetDir`""
Write-Host ""
Write-Host "2. SSH into the server"
Write-Host "   ssh $User@$Host"
Write-Host ""
Write-Host "3. On the server, run:"
Write-Host "   cd $TargetDir"
Write-Host "   cp prod.env.example .env"
Write-Host "   nano .env"
Write-Host "   bash deploy/scripts/bootstrap-server.sh"
Write-Host "   bash deploy/scripts/migrate.sh"
Write-Host "   bash deploy/scripts/install-systemd.sh"
Write-Host "   bash deploy/scripts/install-nginx.sh"
Write-Host "   bash deploy/scripts/restart-services.sh"
Write-Host "   bash deploy/scripts/smoke-test.sh"

