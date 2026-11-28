param([Parameter(Mandatory=$true)][string]$Hostname,[Parameter(Mandatory=$true)][string]$LanIp,[string]$OutputDirectory=".\certs")
$ErrorActionPreference="Stop"
if (-not (Get-Command openssl -ErrorAction SilentlyContinue)) { throw "OpenSSL is required on the controlled admin/staging PC." }
$root=Join-Path (Get-Location) $OutputDirectory
$caPrivate=Join-Path $root "ca-private"; $caPublic=Join-Path $root "ca-public"; $server=Join-Path $root "server"
New-Item -ItemType Directory -Force -Path $caPrivate,$caPublic,$server | Out-Null
$caKey=Join-Path $caPrivate "ca.key"; $caCert=Join-Path $caPublic "ca.crt"
$key=Join-Path $server "tls.key"; $csr=Join-Path $server "tls.csr"; $cert=Join-Path $server "tls.crt"; $ext=Join-Path $server "tls.ext"
if (-not (Test-Path $caKey)) { openssl genrsa -out $caKey 4096; if ($LASTEXITCODE -ne 0) { throw "CA key generation failed." } }
if (-not (Test-Path $caCert)) { openssl req -x509 -new -key $caKey -sha256 -days 3650 -out $caCert -subj "/CN=SBPS Branch Internal CA"; if ($LASTEXITCODE -ne 0) { throw "CA certificate generation failed." } }
openssl genrsa -out $key 2048
if ($LASTEXITCODE -ne 0) { throw "Server key generation failed." }
openssl req -new -key $key -out $csr -subj "/CN=$Hostname"
if ($LASTEXITCODE -ne 0) { throw "CSR generation failed." }
@"
basicConstraints=CA:FALSE
keyUsage=digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:$Hostname,IP:$LanIp
"@ | Set-Content -Encoding ascii $ext
openssl x509 -req -in $csr -CA $caCert -CAkey $caKey -CAcreateserial -out $cert -days 825 -sha256 -extfile $ext
if ($LASTEXITCODE -ne 0) { throw "Server certificate signing failed." }
Remove-Item $csr,$ext -Force
Write-Host "Server certificate: $cert"
Write-Host "Install CA certificate on trusted branch clients: $caCert"
Write-Host "Keep CA private key offline: $caKey"
Write-Host "Never commit certs/ or distribute tls.key/ca.key."
