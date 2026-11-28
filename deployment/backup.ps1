param(
    [string]$BackupDirectory = ".\\backups"
)
$ErrorActionPreference = "Stop"
$ComposeFile = "docker-compose.production.yml"
if (-not (Test-Path $ComposeFile)) { throw "Run this script from the repository root; $ComposeFile was not found." }
New-Item -ItemType Directory -Force -Path $BackupDirectory | Out-Null
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$Name = "sbps-microfinance-$Stamp.dump"
$Container = (docker compose -f $ComposeFile ps -q db).Trim()
if (-not $Container) { throw "Database container is not running." }
$Inside = "/tmp/$Name"
docker compose -f $ComposeFile exec -T db sh -c "pg_dump -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" -Fc -f '$Inside'"
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed." }
try {
    $Destination = Join-Path $BackupDirectory $Name
    docker cp "${Container}:$Inside" $Destination
    if ($LASTEXITCODE -ne 0) { throw "Could not copy the database backup to the host." }
    $Hash = (Get-FileHash -Algorithm SHA256 $Destination).Hash
    "$Hash  $Name" | Set-Content -Encoding ASCII "$Destination.sha256"
    Write-Host "Backup created: $Destination"
    Write-Host "SHA256: $Hash"
} finally {
    docker compose -f $ComposeFile exec -T db rm -f $Inside | Out-Null
}
