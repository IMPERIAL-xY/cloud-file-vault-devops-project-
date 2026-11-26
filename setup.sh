#!/bin/bash
# One-command server setup for S3 File Vault (Ubuntu 22.04 / 24.04 on EC2).
# Run it from the project folder:   bash deploy/setup.sh
set -e

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_USER="$(whoami)"

echo "=== S3 File Vault setup ==="
read -r -p "S3 bucket name: " BUCKET
read -r -p "Bucket region (example ap-southeast-2): " REGION

if [ -z "$BUCKET" ] || [ -z "$REGION" ]; then
  echo "Bucket name and region are required."; exit 1
fi

echo "--- Installing packages ---"
sudo apt-get update -y
sudo apt-get install -y python3-pip python3-venv nginx

echo "--- Creating virtual environment ---"
cd "$APP_DIR"
python3 -m venv venv
./venv/bin/pip install -r requirements.txt

echo "--- Writing .env ---"
SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
cat > "$APP_DIR/.env" <<ENVEOF
S3_BUCKET=$BUCKET
AWS_REGION=$REGION
SECRET_KEY=$SECRET
ENVEOF
chmod 600 "$APP_DIR/.env"

echo "--- Creating systemd service ---"
sudo tee /etc/systemd/system/vault.service > /dev/null <<SVCEOF
[Unit]
Description=S3 File Vault
After=network.target

[Service]
User=$APP_USER
WorkingDirectory=$APP_DIR
EnvironmentFile=$APP_DIR/.env
ExecStart=$APP_DIR/venv/bin/gunicorn -w 2 -b 127.0.0.1:8000 app:app
Restart=always

[Install]
WantedBy=multi-user.target
SVCEOF
sudo systemctl daemon-reload
sudo systemctl enable vault
sudo systemctl restart vault

echo "--- Configuring Nginx ---"
sudo cp "$APP_DIR/deploy/nginx-vault.conf" /etc/nginx/sites-available/vault
sudo ln -sf /etc/nginx/sites-available/vault /etc/nginx/sites-enabled/vault
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx

echo "--- Health check ---"
sleep 3
curl -s http://localhost/health || echo "Health check failed. Run: sudo journalctl -u vault -n 30 --no-pager"
echo
echo "Done. Open http://<YOUR-EC2-PUBLIC-IP> in your browser (use http://, not https://)."
