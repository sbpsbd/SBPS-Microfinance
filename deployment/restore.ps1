param([Parameter(Mandatory=$true)][string]$BackupFile)
$ErrorActionPreference = "Stop"
$ComposeFile = if (Test-Path "docker-compose.offline.yml") { "docker-compose.offline.yml" } else { "docker-compose.production.yml" }
if (-not (Test-Path $ComposeFile)) { throw "Run from the deployment root; no supported Compose file was found." }
if (-not (Test-Path ".env")) { throw "The branch .env file is required." }
if (-not (Test-Path $BackupFile)) { throw "Backup file not found: $BackupFile" }
$BackupFile = (Resolve-Path $BackupFile).Path
$HashFile = "$BackupFile.sha256"
if (Test-Path $HashFile) {
    $Expected = ((Get-Content $HashFile -Raw).Trim() -split '\s+')[0]
    $Actual = (Get-FileHash -Algorithm SHA256 $BackupFile).Hash
    if ($Expected -ne $Actual) { throw "Backup SHA256 does not match. Restore cancelled." }
}
Write-Warning "RESTORE REPLACES DATABASE CONTENT. Stop application writes and verify this backup first."
$Confirm = Read-Host "Type RESTORE to continue"
if ($Confirm -cne "RESTORE") { throw "Restore cancelled." }
$Container = (docker compose --env-file .env -f $ComposeFile ps -q db).Trim()
if ($LASTEXITCODE -ne 0 -or -not $Container) { throw "Database container is not running." }
$Name = "sbps-restore-$([guid]::NewGuid().ToString('N')).dump"
$Inside = "/tmp/$Name"
docker cp $BackupFile "${Container}:$Inside"
if ($LASTEXITCODE -ne 0) { throw "Could not copy backup into database container." }
try {
    $RestoreCommand = 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --no-privileges "{0}"' -f $Inside
    docker compose --env-file .env -f $ComposeFile exec -T db sh -c $RestoreCommand
    if ($LASTEXITCODE -ne 0) { throw "pg_restore failed; inspect database state before restarting the API." }
    Write-Host "Restore command completed. Verify application startup and financial balances before reopening service."
} finally {
    docker compose --env-file .env -f $ComposeFile exec -T db rm -f $Inside | Out-Null
}
