param([string]$BackupDirectory = ".\backups")
$ErrorActionPreference = "Stop"
$ComposeFile = if (Test-Path "docker-compose.offline.yml") { "docker-compose.offline.yml" } else { "docker-compose.production.yml" }
if (-not (Test-Path $ComposeFile)) { throw "Run from the deployment root; no supported Compose file was found." }
if (-not (Test-Path ".env")) { throw "The branch .env file is required." }
New-Item -ItemType Directory -Force -Path $BackupDirectory | Out-Null
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$Name = "sbps-microfinance-$Stamp.dump"
$Container = (docker compose --env-file .env -f $ComposeFile ps -q db).Trim()
if ($LASTEXITCODE -ne 0 -or -not $Container) { throw "Database container is not running." }
$Inside = "/tmp/$Name"
$DumpCommand = 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f "{0}"' -f $Inside
docker compose --env-file .env -f $ComposeFile exec -T db sh -c $DumpCommand
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed." }
try {
    $Destination = Join-Path $BackupDirectory $Name
    docker cp "${Container}:$Inside" $Destination
    if ($LASTEXITCODE -ne 0) { throw "Could not copy the database backup to the host." }
    $Hash = (Get-FileHash -Algorithm SHA256 $Destination).Hash
    "$Hash  $Name" | Set-Content -Encoding ASCII "$Destination.sha256"
    Write-Host "Plaintext backup created: $Destination"
    Write-Host "Encrypt this dump with SBPS-approved backup encryption before moving it to removable/off-site media."
    Write-Host "SHA256: $Hash"
} finally {
    docker compose --env-file .env -f $ComposeFile exec -T db rm -f $Inside | Out-Null
}
