#!/bin/sh
echo "You may remove the _acme-challenge TXT record for ${CERTBOT_DOMAIN} in ArvanCloud."
rm -f /secrets/dns-manual-ready 2>/dev/null || true
exit 0
