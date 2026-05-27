#!/usr/bin/env bash
# Issue Let's Encrypt cert via manual DNS-01 (no DNS API token).
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
cd "$ROOT"

if [[ ! -f .env.certs ]]; then
  echo "Missing .env.certs — copy .env.certs.example to .env.certs and set DOMAIN + EMAIL." >&2
  exit 1
fi
set -a
# shellcheck disable=SC1091
source .env.certs
set +a
: "${DOMAIN:?Set DOMAIN in .env.certs}"
: "${EMAIL:?Set EMAIL in .env.certs}"

echo ""
echo "Manual DNS-01 for: ${DOMAIN}"
echo "When certbot shows a TXT record, add it in ArvanCloud DNS, wait 1-2 min, then press Enter."
echo ""

docker compose -f compose-certs-manual.yaml run --rm -it certbot certonly \
  --manual \
  --preferred-challenges dns \
  --agree-tos \
  --email "$EMAIL" \
  -d "$DOMAIN"

live="${ROOT}/certbot-config/live/${DOMAIN}"
dest="${ROOT}/certs/${DOMAIN}"
if [[ ! -f "${live}/fullchain.pem" ]]; then
  echo "Certbot did not produce fullchain.pem under certbot-config/live/${DOMAIN}/" >&2
  exit 1
fi
mkdir -p "$dest"
cp "${live}/fullchain.pem" "${dest}/fullchain.pem"
cp "${live}/privkey.pem" "${dest}/privkey.pem"
chmod 600 "${dest}/privkey.pem"
echo ""
echo "Copied PEMs to certs/${DOMAIN}/"
