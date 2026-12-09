#!/usr/bin/env bash
# Run this ON the Oracle Ubuntu VM (as ubuntu user).
# It installs Docker, opens firewall, and starts EduBridge.
set -euo pipefail

if [ "${EUID}" -eq 0 ]; then echo "Run as the ubuntu user, not root."; exit 1; fi

DOMAIN="${1:-}"
if [ -z "$DOMAIN" ]; then
  echo "Usage: bash deploy/oracle-setup.sh api.yourdomain.com"
  exit 1
fi

echo "==> Installing Docker..."
sudo apt-get update -y
sudo apt-get install -y ca-certificates curl gnupg openssl ufw
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update -y
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER" || true

echo "==> Opening firewall (Ubuntu + Oracle iptables)..."
sudo ufw allow OpenSSH || true
sudo ufw allow 80/tcp || true
sudo ufw allow 443/tcp || true
sudo ufw --force enable || true
# Oracle images often have restrictive iptables rules; open 80/443 there too.
if sudo iptables -L INPUT -n | grep -q "REJECT"; then
  sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT || true
  sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT || true
  sudo netfilter-persistent save 2>/dev/null || sudo sh -c 'iptables-save > /etc/iptables/rules.v4' 2>/dev/null || true
fi

echo "==> Configuring EduBridge..."
cd "$(dirname "$0")/.."
cd deploy

if [ ! -f .env.production ]; then
  cp .env.production.example .env.production
  JWT=$(openssl rand -base64 48 | tr -d '\n')
  DBP=$(openssl rand -base64 24 | tr -d '\n' | tr '+/' 'Aa')
  sed -i "s|JWT_SECRET=.*|JWT_SECRET=${JWT}|" .env.production
  sed -i "s|DB_PASSWORD=.*|DB_PASSWORD=${DBP}|" .env.production
  sed -i "s|CORS_ORIGINS=.*|CORS_ORIGINS=https://${DOMAIN}|" .env.production
  sed -i "s|TRUSTED_HOSTS=.*|TRUSTED_HOSTS=${DOMAIN}|" .env.production
  echo "Created deploy/.env.production (secrets generated)."
else
  echo "deploy/.env.production already exists; leaving it."
fi

# Set domain in Caddyfile
sed -i "s|api.yourdomain.com|${DOMAIN}|g" Caddyfile

echo "==> Starting services..."
sudo docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build

echo "==> Waiting for health..."
sleep 15
curl -fsS "http://127.0.0.1:8000/health" || true
echo
echo "==> DONE. Check: https://${DOMAIN}/health"
echo "Next: create admin:"
echo "  cd $(pwd) && sudo docker compose -f docker-compose.prod.yml --env-file .env.production exec -T backend python - < bootstrap_admin.py"
