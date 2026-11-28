param([string]$Release="pilot-candidate")
$ErrorActionPreference="Stop"
$root=Get-Location; $env:SBPS_RELEASE=$Release
$envFile=Join-Path $root ".env"; $imageTar=Join-Path $root "sbps-images.tar"; $hashFile=Join-Path $root "sbps-images.tar.sha256"
if (-not (Test-Path $envFile)) { throw "Create .env from .env.example and set unique branch secrets." }
if (-not (Test-Path (Join-Path $root "certs\server\tls.crt")) -or -not (Test-Path (Join-Path $root "certs\server\tls.key"))) { throw "Put this branch's TLS certificate/key in certs\server." }
if (-not (Test-Path $imageTar) -or -not (Test-Path $hashFile)) { throw "Image archive/checksum missing." }
$expected=(Get-Content $hashFile -Raw).Trim(); $actual=(Get-FileHash -Algorithm SHA256 $imageTar).Hash
if ($actual -ne $expected) { throw "Image archive checksum mismatch. Stop." }
docker image load -i $imageTar
if ($LASTEXITCODE -ne 0) { throw "Docker image load failed." }
$compose=Join-Path $root "docker-compose.production.yml"
docker compose --env-file $envFile -f $compose up -d db
if ($LASTEXITCODE -ne 0) { throw "Database startup failed." }
docker compose --env-file $envFile -f $compose run --rm api python manage.py migrate --noinput
if ($LASTEXITCODE -ne 0) { throw "Database migration failed." }
docker compose --env-file $envFile -f $compose run --rm api python manage.py collectstatic --noinput
if ($LASTEXITCODE -ne 0) { throw "Static collection failed." }
docker compose --env-file $envFile -f $compose up -d
if ($LASTEXITCODE -ne 0) { throw "Application startup failed." }
Write-Host "Create first administrator:"
Write-Host "docker compose --env-file .env -f docker-compose.production.yml exec api python manage.py createsuperuser"
Write-Host "This is a pilot candidate only; complete the branch acceptance checklist before live use."
