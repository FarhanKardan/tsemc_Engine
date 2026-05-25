# TLS certificates (offline VPS deploy)

Production nginx reads PEM files from this directory. **Do not commit** `*.pem` or private keys.

## Layout

```
certs/
  node1.rclabs.ir/
    fullchain.pem   # ssl_certificate
    privkey.pem     # ssl_certificate_key (mode 600 on disk)
```

## Issue locally (internet + Docker)

1. Copy [`.env.certs.example`](../.env.certs.example) to `.env.certs` at the repo root.
2. Create DNS API credentials at `secrets/dns-credentials.ini` (see plugin docs in `.env.certs.example`).
3. From repo root (full guide: [`scripts/certs/README.md`](../scripts/certs/README.md)):

   ```bash
   ./scripts/certs/issue.sh
   ```

   Windows: `.\scripts\certs\issue.ps1`

   Certbot state is stored in `certbot-config/`; PEMs are copied into `certs/<DOMAIN>/`.

## Transfer to air-gapped VPS

Copy only the domain folder (or all of `certs/`):

```bash
rsync -av certs/ USER@VPS:/path/to/iran_tsetmc_reader/certs/
```

Ensure `certs/node1.rclabs.ir/fullchain.pem` and `privkey.pem` exist on the VPS **before** `docker compose -f compose-prod.yaml up`.

## Renewal (~every 60–90 days)

On your connected machine:

```bash
./scripts/certs/renew.sh
rsync -av certs/ USER@VPS:/path/to/iran_tsetmc_reader/certs/
```

On the VPS:

```bash
docker compose -f compose-prod.yaml restart nginx
```

Certbot does **not** run on the VPS.
