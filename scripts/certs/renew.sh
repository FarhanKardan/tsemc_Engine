#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=_common.sh
source "${SCRIPT_DIR}/_common.sh"

ROOT="$(certs_repo_root)"
certs_load_env "$ROOT"
cd "$ROOT"

docker compose -f compose-certs.yaml build
docker compose -f compose-certs.yaml run --rm certbot renew \
  --"${CERTBOT_DNS_PLUGIN}" \
  --"${CERTBOT_DNS_PLUGIN}-credentials" /secrets/dns-credentials.ini

certs_sync_to_repo "$ROOT"
echo "On VPS after transfer: docker compose -f compose-prod.yaml restart nginx"
