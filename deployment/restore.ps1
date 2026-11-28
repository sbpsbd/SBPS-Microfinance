param(
    [Parameter(Mandatory=$true)][string]$BackupFile
)
$ErrorActionPreference = "Stop"
$ComposeFile = "docker-compose.production.yml"
if (-not (Test-Path $BackupFile)) { throw "Backup file not found: $BackupFile" }
$BackupFile = (Resolve-Path $BackupFile).Path
$HashFile = "$BackupFile.sha256"
if (Test-Path $HashFile) {
    $Expected = ((Get-Content $HashFile -Raw).Trim() -split '\\s+')[0]
    $Actual = (Get-FileHash -Algorithm SHA256 $BackupFile).Hash
    if ($Expected -ne $Actual) { throw "Backup SHA256 does not match. Restore cancelled." }
}
Write-Warning "RESTORE REPLACES DATABASE CONTENT. Stop application writes and verify this backup first."
$Confirm = Read-Host "Type RESTORE to continue"
if ($Confirm -cne "RESTORE") { throw "Restore cancelled." }
$Container = (docker compose -f $ComposeFile ps -q db).Trim()
if (-not $Container) { throw "Database container is not running." }
$Name = "sbps-restore-$([guid]::NewGuid().ToString('N')).dump"
$Inside = "/tmp/$Name"
docker cp $BackupFile "${Container}:$Inside"
if ($LASTEXITCODE -ne 0) { throw "Could not copy backup into database container." }
try {
    docker compose -f $ComposeFile exec -T db sh -c "pg_restore -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" --clean --if-exists --no-owner --no-privileges '$Inside'"
    if ($LASTEXITCODE -ne 0) { throw "pg_restore failed; inspect database state before restarting the API." }
    Write-Host "Restore command completed. Verify application data and accounting balances before reopening service."
} finally {
    docker compose -f $ComposeFile exec -T db rm -f $Inside | Out-Null
}
