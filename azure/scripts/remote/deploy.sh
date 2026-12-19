#!/usr/bin/env bash
set -euo pipefail
# Select the application checkout path on the VM.
APP_DIR="${APP_DIR:-/opt/fixmycampus}"
# Clone the requested repository branch if the checkout is missing.
if [[ ! -d "$APP_DIR/.git" ]]; then sudo git clone --branch azure https://github.com/veronica4111/fix_my_campus.git "$APP_DIR"; fi
# Pull the latest azure branch changes using fast-forward only.
sudo git -C "$APP_DIR" pull --ff-only origin azure
# Create .env from its safe template when no VM environment file exists.
if [[ ! -f "$APP_DIR/.env" ]]; then sudo cp "$APP_DIR/.env.azure.example" "$APP_DIR/.env"; sudo chown "$(id -u):$(id -g)" "$APP_DIR/.env"; echo "Created $APP_DIR/.env. Fill CHANGE_ME values and rerun this script."; exit 2; fi
# Require the managed disk to be mounted before starting MySQL.
mountpoint -q /data/mysql || { echo "/data/mysql is not mounted; run mount-disk.sh first." >&2; exit 1; }
# Build and start the application and database containers.
cd "$APP_DIR" && docker compose up -d --build
# Check application liveness on the VM.
curl -fsS http://localhost/healthz
# Check Flask database connectivity on the VM.
curl -fsS http://localhost/healthz/db
# Check storage connectivity; managed identity needs container access to Azure IMDS at 169.254.169.254.
curl -fsS http://localhost/healthz/storage
