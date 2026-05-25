# Certbot image with a DNS-01 plugin (build arg matches certbot flag, e.g. dns-cloudflare).
ARG CERTBOT_DNS_PLUGIN=dns-cloudflare
FROM certbot/certbot:latest
RUN pip install --no-cache-dir "certbot-${CERTBOT_DNS_PLUGIN}"
