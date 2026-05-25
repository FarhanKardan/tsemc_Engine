#!/usr/bin/env bash
# Shared helpers for issue.sh / renew.sh (source only).
set -euo pipefail

certs_repo_root() {
  cd "$(dirname "$0")/../.." && pwd
}

certs_load_env() {
  local root="$1"
  cd "$root"
  if [[ ! -f .env.certs ]]; then
    echo "Missing .env.certs — copy .env.certs.example to .env.certs and configure it." >&2
    exit 1
  fi
  set -a
  # shellcheck disable=SC1091
  source .env.certs
  set +a
  : "${DOMAIN:?Set DOMAIN in .env.certs}"
  : "${EMAIL:?Set EMAIL in .env.certs}"
  : "${CERTBOT_DNS_PLUGIN:?Set CERTBOT_DNS_PLUGIN in .env.certs}"
  DNS_CREDENTIALS_FILE="${DNS_CREDENTIALS_FILE:-./secrets/dns-credentials.ini}"
  if [[ ! -f "$DNS_CREDENTIALS_FILE" ]]; then
    echo "DNS credentials file not found: $DNS_CREDENTIALS_FILE" >&2
    exit 1
  fi
  export DOMAIN EMAIL CERTBOT_DNS_PLUGIN DNS_CREDENTIALS_FILE
}

certs_sync_to_repo() {
  local root="$1"
  local live="${root}/certbot-config/live/${DOMAIN}"
  local dest="${root}/certs/${DOMAIN}"
  if [[ ! -f "${live}/fullchain.pem" || ! -f "${live}/privkey.pem" ]]; then
    echo "Expected cert files under certbot-config/live/${DOMAIN}/ — certbot may have failed." >&2
    exit 1
  fi
  mkdir -p "$dest"
  cp "${live}/fullchain.pem" "${dest}/fullchain.pem"
  cp "${live}/privkey.pem" "${dest}/privkey.pem"
  chmod 600 "${dest}/privkey.pem"
  echo "Copied PEMs to certs/${DOMAIN}/"
  echo "Transfer to VPS: rsync -av certs/ USER@VPS:/path/to/iran_tsetmc_reader/certs/"
}
