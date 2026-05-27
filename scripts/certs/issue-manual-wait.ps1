# Manual DNS-01 with pause: certbot waits until secrets/dns-manual-ready exists.
# Run once to start; after DNS is set, run:  New-Item -Force secrets/dns-manual-ready
# Or tell the agent to continue.
param(
    [switch]$Continue
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

$EnvFile = Join-Path $Root ".env.certs"
if (-not (Test-Path $EnvFile)) {
    Write-Error "Missing .env.certs"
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

$Ready = Join-Path $Root "secrets\dns-manual-ready"
$Info = Join-Path $Root "secrets\acme-challenge.txt"

if ($Continue) {
    if (-not (Test-Path $Info)) {
        throw "No secrets/acme-challenge.txt - run issue-manual-wait.ps1 first (without -Continue)."
    }
    New-Item -ItemType File -Force -Path $Ready | Out-Null
    Write-Host "Created secrets/dns-manual-ready - certbot should continue validation."
    exit 0
}

Remove-Item $Ready -Force -ErrorAction SilentlyContinue
Remove-Item $Info -Force -ErrorAction SilentlyContinue

Write-Host "Starting certbot (manual DNS-01, pauses until DNS is set)..."
Write-Host "Domain: $($env:DOMAIN)"
Write-Host ""

docker compose -f compose-certs-manual.yaml run --rm certbot certonly `
  --manual `
  --preferred-challenges dns `
  --manual-auth-hook "/bin/sh /hooks/manual-dns-auth.sh" `
  --manual-cleanup-hook "/bin/sh /hooks/manual-dns-cleanup.sh" `
  --agree-tos `
  --email $env:EMAIL `
  -d $env:DOMAIN

$Live = Join-Path $Root "certbot-config\live\$($env:DOMAIN)"
$Dest = Join-Path $Root "certs\$($env:DOMAIN)"
if (-not (Test-Path (Join-Path $Live "fullchain.pem"))) {
    throw "Certbot did not produce fullchain.pem"
}
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
Copy-Item (Join-Path $Live "fullchain.pem") (Join-Path $Dest "fullchain.pem") -Force
Copy-Item (Join-Path $Live "privkey.pem") (Join-Path $Dest "privkey.pem") -Force
Write-Host "Copied PEMs to certs/$($env:DOMAIN)/"
