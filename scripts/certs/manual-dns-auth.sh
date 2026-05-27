#!/bin/sh
# Waits until secrets/dns-manual-ready exists on the host (mounted at /secrets).
READY="/secrets/dns-manual-ready"
INFO="/secrets/acme-challenge.txt"

NAME="_acme-challenge.${CERTBOT_DOMAIN}"
VALUE="${CERTBOT_VALIDATION}"

printf 'domain=%s\ntxt_name=%s\ntxt_value=%s\n' "${CERTBOT_DOMAIN}" "${NAME}" "${VALUE}" > "${INFO}"

echo ""
echo "============================================================"
echo "Add this TXT record in ArvanCloud DNS:"
echo ""
echo "  Name:  ${NAME}"
echo "  Value: ${VALUE}"
echo ""
echo "Then reply in chat to continue (agent creates dns-manual-ready)."
echo "============================================================"
echo ""

rm -f "${READY}"
while [ ! -f "${READY}" ]; do
  sleep 3
done

echo "dns-manual-ready found — waiting 180s for DNS propagation..."
sleep 180
exit 0
