# Issue Let's Encrypt cert via DNS-01 (Windows + Docker Desktop).
# Requires .env.certs and secrets/dns-credentials.ini (see .env.certs.example).
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

$EnvFile = Join-Path $Root ".env.certs"
if (-not (Test-Path $EnvFile)) {
    Write-Error "Missing .env.certs - copy .env.certs.example to .env.certs and configure it."
}

Get-Content $EnvFile | ForEach-Object {
    if ($_ -match '^\s*#' -or $_ -match '^\s*$') { return }
    $pair = $_ -split '=', 2
    if ($pair.Count -eq 2) {
        Set-Item -Path "env:$($pair[0].Trim())" -Value $pair[1].Trim()
    }
}

if (-not $env:DOMAIN) { throw "Set DOMAIN in .env.certs" }
if (-not $env:EMAIL) { throw "Set EMAIL in .env.certs" }
if (-not $env:CERTBOT_DNS_PLUGIN) { throw "Set CERTBOT_DNS_PLUGIN in .env.certs" }
if (-not $env:DNS_CREDENTIALS_FILE) { $env:DNS_CREDENTIALS_FILE = "./secrets/dns-credentials.ini" }
if (-not (Test-Path $env:DNS_CREDENTIALS_FILE)) {
    throw "DNS credentials file not found: $($env:DNS_CREDENTIALS_FILE)"
}

docker compose -f compose-certs.yaml build
docker compose -f compose-certs.yaml run --rm certbot certonly `
  --non-interactive `
  --agree-tos `
  --email $env:EMAIL `
  -d $env:DOMAIN `
  --$($env:CERTBOT_DNS_PLUGIN) `
  --$($env:CERTBOT_DNS_PLUGIN)-credentials /secrets/dns-credentials.ini

$Live = Join-Path $Root "certbot-config\live\$($env:DOMAIN)"
$Dest = Join-Path $Root "certs\$($env:DOMAIN)"
if (-not (Test-Path (Join-Path $Live "fullchain.pem"))) {
    throw "Certbot did not produce fullchain.pem under certbot-config/live/$($env:DOMAIN)/"
}
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
Copy-Item (Join-Path $Live "fullchain.pem") (Join-Path $Dest "fullchain.pem") -Force
Copy-Item (Join-Path $Live "privkey.pem") (Join-Path $Dest "privkey.pem") -Force
Write-Host "Copied PEMs to certs/$($env:DOMAIN)/"
Write-Host "Transfer to VPS: rsync -av certs/ USER@VPS:/path/to/iran_tsetmc_reader/certs/"
