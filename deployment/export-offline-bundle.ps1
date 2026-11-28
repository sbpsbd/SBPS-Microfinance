param([string]$Release="pilot-candidate")
$ErrorActionPreference="Stop"
$root=Split-Path -Parent $PSScriptRoot
$env:SBPS_RELEASE=$Release
$compose=Join-Path $root "docker-compose.production.yml"; $envFile=Join-Path $root ".env"
if (-not (Test-Path $envFile)) { throw "Create and validate .env before building." }
$bundle=Join-Path $root "offline-bundle"
if (Test-Path $bundle) { Remove-Item $bundle -Recurse -Force }
New-Item -ItemType Directory -Force -Path $bundle | Out-Null
docker compose --env-file $envFile -f $compose build api web
if ($LASTEXITCODE -ne 0) { throw "API/web image build failed." }
docker pull postgres:16-alpine
if ($LASTEXITCODE -ne 0) { throw "PostgreSQL image pull failed." }
docker pull nginx:1.27-alpine
if ($LASTEXITCODE -ne 0) { throw "Nginx image pull failed." }
$images=@("postgres:16-alpine","nginx:1.27-alpine","sbps/api:$Release","sbps/web:$Release")
$imageTar=Join-Path $bundle "sbps-images.tar"
docker image save -o $imageTar $images
if ($LASTEXITCODE -ne 0) { throw "Docker image export failed." }
$hash=(Get-FileHash -Algorithm SHA256 $imageTar).Hash
Set-Content -Encoding ascii (Join-Path $bundle "sbps-images.tar.sha256") $hash
Copy-Item (Join-Path $root "docker-compose.offline.yml") $bundle
Copy-Item (Join-Path $root ".env.example") $bundle
New-Item -ItemType Directory -Force -Path (Join-Path $bundle "deployment") | Out-Null
foreach($file in @("nginx.conf","install-offline-bundle.ps1","backup.ps1","restore.ps1")) { Copy-Item (Join-Path $PSScriptRoot $file) (Join-Path $bundle "deployment") }
Set-Content -Encoding ascii (Join-Path $bundle "RELEASE.txt") ("SBPS release: $Release" + [Environment]::NewLine + "Image archive SHA256: $hash")
$zip=Join-Path $root "SBPS-Microfinance-$Release-offline.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path (Join-Path $bundle "*") -DestinationPath $zip -CompressionLevel Optimal
Write-Host "Offline bundle created: $zip"
Write-Host "Copy the ZIP, branch-specific .env, and TLS files to the branch server using approved media."
