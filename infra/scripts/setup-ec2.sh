#!/usr/bin/env bash
# DevOps Incident Copilot - EC2 base setup
# Run as root or with sudo on a fresh Amazon Linux 2 / Ubuntu 22.04 instance.
# Usage: ./setup-ec2.sh

set -e

echo "[setup-ec2] Installing Docker..."
if command -v docker &>/dev/null; then
    echo "[setup-ec2] Docker already installed."
else
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        if [ "$ID" = "amzn" ] || [ "$ID" = "rhel" ]; then
            yum update -y
            yum install -y docker
            systemctl enable docker
            systemctl start docker
        elif [ "$ID" = "ubuntu" ] || [ "$ID" = "debian" ]; then
            apt-get update
            apt-get install -y ca-certificates curl
            install -m 0755 -d /etc/apt/keyrings
            curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
            chmod a+r /etc/apt/keyrings/docker.asc
            echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | tee /etc/apt/sources.list.d/docker.list > /dev/null
            apt-get update
            apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
        fi
    fi
    systemctl enable docker
    systemctl start docker
fi

echo "[setup-ec2] Installing Docker Compose plugin..."
if docker compose version &>/dev/null; then
    echo "[setup-ec2] Docker Compose already available."
else
    echo "[setup-ec2] Ensure Docker Compose V2 plugin is installed (docker compose version)."
fi

echo "[setup-ec2] Installing Nginx..."
if command -v nginx &>/dev/null; then
    echo "[setup-ec2] Nginx already installed."
else
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        if [ "$ID" = "amzn" ] || [ "$ID" = "rhel" ]; then
            yum install -y nginx
        elif [ "$ID" = "ubuntu" ] || [ "$ID" = "debian" ]; then
            apt-get install -y nginx
        fi
    fi
    systemctl enable nginx
fi

echo "[setup-ec2] Creating app directory..."
mkdir -p /opt/devops-copilot
mkdir -p /var/www/certbot

echo "[setup-ec2] Done. Next steps:"
echo "  1. Copy app code and infra to /opt/devops-copilot"
echo "  2. Copy infra/nginx/nginx.conf to /etc/nginx/sites-available/devops-copilot and set YOUR_DOMAIN"
echo "  3. Create .env with OPENROUTER_API_KEY and other secrets"
echo "  4. Run ./infra/scripts/deploy.sh"
echo "  5. Run ./infra/scripts/ssl-renew.sh to obtain Let's Encrypt certificate (then enable HTTPS in nginx.conf)"
