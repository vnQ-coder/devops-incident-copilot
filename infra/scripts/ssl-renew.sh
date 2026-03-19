#!/usr/bin/env bash
# DevOps Incident Copilot - Let's Encrypt certificate obtain/renew
# Requires: certbot, nginx (or standalone). Replace YOUR_DOMAIN and YOUR_EMAIL.
# Usage: ./infra/scripts/ssl-renew.sh

set -e

DOMAIN="${DOMAIN:-YOUR_DOMAIN}"
EMAIL="${EMAIL:-YOUR_EMAIL}"

if [ "$DOMAIN" = "YOUR_DOMAIN" ] || [ "$EMAIL" = "YOUR_EMAIL" ]; then
    echo "Set DOMAIN and EMAIL (e.g. export DOMAIN=app.example.com EMAIL=admin@example.com)"
    exit 1
fi

echo "[ssl-renew] Obtaining/renewing certificate for $DOMAIN..."

# Ensure certbot is installed
if ! command -v certbot &>/dev/null; then
    echo "Installing certbot..."
    if [ -f /etc/redhat-release ]; then
        yum install -y certbot python3-certbot-nginx || true
    else
        apt-get update && apt-get install -y certbot python3-certbot-nginx || true
    fi
fi

# Webroot method (nginx serving .well-known)
mkdir -p /var/www/certbot
certbot certonly \
    --webroot \
    --webroot-path=/var/www/certbot \
    -d "$DOMAIN" \
    --email "$EMAIL" \
    --agree-tos \
    --no-eff-email \
    --force-renewal

echo "[ssl-renew] Certificate updated. Reload nginx to use new certs:"
echo "  sudo nginx -t && sudo systemctl reload nginx"
echo ""
echo "To auto-renew, add to crontab:"
echo "  0 3 * * * /path/to/ssl-renew.sh && nginx -t && systemctl reload nginx"
