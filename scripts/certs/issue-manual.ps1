# Issue Let's Encrypt cert via manual DNS-01 (no API token).
# You will add a TXT record in ArvanCloud when certbot prompts you.
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

$EnvFile = Join-Path $Root ".env.certs"
if (-not (Test-Path $EnvFile)) {
    Write-Error "Missing .env.certs - copy .env.certs.example to .env.certs and set DOMAIN + EMAIL."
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

Write-Host ""
Write-Host "Manual DNS-01 for: $($env:DOMAIN)"
Write-Host "When certbot shows a TXT record, add it in ArvanCloud DNS, wait 1-2 minutes, then press Enter in this window."
Write-Host ""

docker compose -f compose-certs-manual.yaml run --rm -it certbot certonly `
  --manual `
  --preferred-challenges dns `
  --agree-tos `
  --email $env:EMAIL `
  -d $env:DOMAIN

$Live = Join-Path $Root "certbot-config\live\$($env:DOMAIN)"
$Dest = Join-Path $Root "certs\$($env:DOMAIN)"
if (-not (Test-Path (Join-Path $Live "fullchain.pem"))) {
    throw "Certbot did not produce fullchain.pem under certbot-config/live/$($env:DOMAIN)/"
}
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
Copy-Item (Join-Path $Live "fullchain.pem") (Join-Path $Dest "fullchain.pem") -Force
Copy-Item (Join-Path $Live "privkey.pem") (Join-Path $Dest "privkey.pem") -Force
Write-Host ""
Write-Host "Copied PEMs to certs/$($env:DOMAIN)/"
Write-Host "Transfer to VPS: rsync -av certs/ USER@VPS:/path/to/iran_tsetmc_reader/certs/"
Write-Host "On VPS: docker compose -f compose-prod.yaml restart nginx"
