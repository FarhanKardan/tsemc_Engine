# SSL certificates (Let's Encrypt, DNS-01, offline VPS)

This folder contains scripts to **issue and renew** TLS certificates on a machine with **Docker and internet**. The production VPS (`node1.rclabs.ir`) has **no outbound internet** — you copy the generated PEM files into `certs/` and start [`compose-prod.yaml`](../../compose-prod.yaml) (nginx terminates HTTPS).

## How it works

```text
[Your PC / CI]                    [Air-gapped VPS]
  issue.sh / renew.sh               certs/node1.rclabs.ir/*.pem
  certbot (DNS-01)        ──scp──►  nginx :443 → aggregator_node :8000
  → certs/<domain>/
```

- Validation uses **DNS-01**: certbot creates a TXT record via your DNS provider API. The VPS does not need to be reachable from the internet for issuance.
- Certbot account and renewal metadata live in `certbot-config/` (gitignored).
- Nginx-ready files are copied to `certs/<DOMAIN>/fullchain.pem` and `privkey.pem`.

## Prerequisites

| Requirement | Notes |
|-------------|--------|
| Docker + Docker Compose | Same as the rest of this repo |
| Internet on the **issuing** machine | Not required on the VPS |
| DNS API access | Token/key with permission to create TXT records for `rclabs.ir` |
| Domain | Default: `node1.rclabs.ir` (set in `.env.certs`) |

## One-time setup

All paths below are from the **repository root** (`iran_tsetmc_reader/`).

### 1. Configure environment

```bash
cp .env.certs.example .env.certs
```

Edit `.env.certs` (never commit this file):

```ini
DOMAIN=node1.rclabs.ir
EMAIL=you@example.com
CERTBOT_DNS_PLUGIN=dns-cloudflare
DNS_CREDENTIALS_FILE=./secrets/dns-credentials.ini
```

- **`EMAIL`**: Let's Encrypt account contact (expiry notices).
- **`CERTBOT_DNS_PLUGIN`**: Certbot authenticator name. The Docker image installs the matching pip package `certbot-<plugin>` (e.g. `dns-cloudflare` → `certbot-dns-cloudflare`).
- [List of official DNS plugins](https://eff-certbot.readthedocs.io/en/stable/using.html#dns-plugins)

### 2. DNS provider credentials

Create `secrets/dns-credentials.ini` (gitignored). Format depends on the plugin.

**Cloudflare** (`CERTBOT_DNS_PLUGIN=dns-cloudflare`):

```ini
# Token needs Zone:DNS:Edit for the zone (or appropriate scoped token)
dns_cloudflare_api_token = YOUR_CLOUDFLARE_API_TOKEN
```

**DigitalOcean** (`dns-digitalocean`):

```ini
dns_digitalocean_token = YOUR_DO_TOKEN
```

**AWS Route 53** (`dns-route53`):

Use the plugin’s documented INI keys or IAM role; see [certbot-dns-route53](https://certbot-dns-route53.readthedocs.io/).

**Hetzner** (`dns-hetzner`):

```ini
dns_hetzner_api_token = YOUR_TOKEN
```

If your provider is not listed, search for `certbot-dns-<name>` and match `CERTBOT_DNS_PLUGIN` to the plugin’s `--dns-*` flag name.

### 3. DNS for the hostname

Ensure `node1.rclabs.ir` (or your `DOMAIN`) points to the **VPS IP** in DNS (A/AAAA). That is for **clients** reaching HTTPS after deploy; DNS-01 issuance only needs API access to edit records in the zone.

## Issue a new certificate (first time)

### Semi-manual DNS-01 (no API token — ArvanCloud panel)

Use this when your DNS provider has **no API token** (or you prefer not to use one). Certbot prints a **TXT** record; you create it in the ArvanCloud DNS UI, wait for propagation, then press **Enter** in the terminal.

Only **DOMAIN** and **EMAIL** are required in `.env.certs` (no `CERTBOT_DNS_PLUGIN`, no `secrets/dns-credentials.ini`).

**Windows (PowerShell):**

```powershell
.\scripts\certs\issue-manual.ps1
```

**Linux / macOS / Git Bash:**

```bash
chmod +x scripts/certs/issue-manual.sh
./scripts/certs/issue-manual.sh
```

**ArvanCloud steps (each time certbot pauses):**

1. Open your domain DNS zone in [ArvanCloud panel](https://panel.arvancloud.ir).
2. Add a **TXT** record exactly as certbot shows (`_acme-challenge.test.node1.rclabs.ir` → the long random value).
3. Wait 1–2 minutes (sometimes longer), then press **Enter** in the certbot terminal.
4. Certbot may ask you to add a **second** TXT for renewal validation — repeat if prompted.

Renewal later is also manual (re-run the same script, or use `certbot renew` with manual hooks). For production, consider switching to an API-based plugin when available.

### Automated DNS-01 (API token)

### Linux / macOS / Git Bash

```bash
chmod +x scripts/certs/issue.sh scripts/certs/renew.sh
./scripts/certs/issue.sh
```

### Windows (PowerShell)

```powershell
.\scripts\certs\issue.ps1
```

### What the script does

1. Loads `.env.certs`
2. Builds the certbot image (`compose-certs.yaml`)
3. Runs `certbot certonly` with your DNS plugin
4. Copies PEMs to `certs/<DOMAIN>/`

On success you should see:

```text
certs/node1.rclabs.ir/fullchain.pem
certs/node1.rclabs.ir/privkey.pem
```

## Deploy certificates to the VPS

Copy the `certs/` tree (or only the domain folder):

```bash
rsync -av certs/ USER@VPS:/path/to/iran_tsetmc_reader/certs/
```

Or with `scp`:

```bash
scp certs/node1.rclabs.ir/fullchain.pem certs/node1.rclabs.ir/privkey.pem \
  USER@VPS:/path/to/iran_tsetmc_reader/certs/node1.rclabs.ir/
```

On the VPS, set permissions if needed:

```bash
chmod 600 certs/node1.rclabs.ir/privkey.pem
```

Start or update production stack (certs must exist **before** nginx starts):

```bash
docker compose -f compose-prod.yaml up -d --build
```

HTTPS URL: `https://node1.rclabs.ir`

### Application CORS

In the VPS `.env`, set origins to match HTTPS, then restart the stack:

```ini
ALLOWED_ORIGINS=https://node1.rclabs.ir
```

## Renew (every ~60–90 days)

Let's Encrypt certificates are short-lived. Renew on your **connected** machine, then copy files again.

```bash
./scripts/certs/renew.sh
rsync -av certs/ USER@VPS:/path/to/iran_tsetmc_reader/certs/
```

On the VPS:

```bash
docker compose -f compose-prod.yaml restart nginx
```

Certbot does **not** run on the VPS.

## Scripts reference

| File | Purpose |
|------|---------|
| [`issue.sh`](issue.sh) | First issuance (`certbot certonly`) |
| [`renew.sh`](renew.sh) | Renewal (`certbot renew`) + refresh `certs/` |
| [`issue.ps1`](issue.ps1) | Windows equivalent of `issue.sh` |
| [`_common.sh`](_common.sh) | Shared env load and PEM copy (sourced by shell scripts) |
| [`Dockerfile`](Dockerfile) | `certbot/certbot` + DNS plugin from build arg |
| [`../../compose-certs.yaml`](../../compose-certs.yaml) | Compose service used only for issuance |

## Troubleshooting

| Problem | What to check |
|---------|----------------|
| `Missing .env.certs` | Copy `.env.certs.example` → `.env.certs` |
| `DNS credentials file not found` | Path in `DNS_CREDENTIALS_FILE`; file must exist before running |
| Certbot DNS plugin / auth errors | Token permissions, correct INI key names for your plugin, `CERTBOT_DNS_PLUGIN` matches installed package |
| Docker build fails on plugin | Plugin name must be `dns-<provider>` as used by certbot (e.g. `dns-cloudflare`, not `cloudflare`) |
| `certbot-config/live/...` missing after run | Read certbot stderr in the compose run output; DNS propagation or API errors |
| nginx exits on VPS | `fullchain.pem` and `privkey.pem` missing under `certs/node1.rclabs.ir/` |
| Browser shows wrong cert | Old files on VPS — re-rsync and `restart nginx` |
| CORS errors from browser | `ALLOWED_ORIGINS` must include `https://node1.rclabs.ir`; restart API containers |

### Manual certbot (debugging)

From repo root, after `.env.certs` is set:

```bash
docker compose -f compose-certs.yaml build
docker compose -f compose-certs.yaml run --rm certbot certificates
```

## Security

- Do **not** commit `.env.certs`, `secrets/dns-credentials.ini`, `certbot-config/`, or `*.pem`.
- Keep `privkey.pem` mode `600` on the VPS.
- Use a DNS API token with **minimum** permissions (DNS edit only, scoped zone if possible).

## Related docs

- [`certs/README.md`](../../certs/README.md) — operator checklist for the `certs/` directory on the VPS
- [`README.md`](../../README.md) — production compose and TLS overview
- [`deploy/nginx/nginx.prod.conf`](../../deploy/nginx/nginx.prod.conf) — nginx TLS and proxy settings
