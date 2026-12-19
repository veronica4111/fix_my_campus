#!/usr/bin/env bash
set -euo pipefail
# Identify the Azure managed disk attached at LUN 0.
DEVICE=/dev/disk/azure/scsi1/lun0
# Wait up to one minute for the device to appear.
for _ in $(seq 1 30); do [[ -b "$DEVICE" ]] && break; sleep 2; done
# Stop if the expected managed disk did not appear.
[[ -b "$DEVICE" ]] || { echo "LUN 0 disk not found" >&2; exit 1; }
# Format as ext4 only when the disk has no filesystem.
if ! sudo blkid "$DEVICE" >/dev/null 2>&1; then sudo mkfs.ext4 "$DEVICE"; fi
# Read the filesystem UUID for stable mounting.
UUID=$(sudo blkid -s UUID -o value "$DEVICE")
# Create the MySQL data mount directory.
sudo mkdir -p /data/mysql
# Add an idempotent UUID fstab entry that allows boot when the disk is absent.
grep -q "UUID=$UUID" /etc/fstab || echo "UUID=$UUID /data/mysql ext4 defaults,nofail 0 2" | sudo tee -a /etc/fstab
# Mount the managed disk at the MySQL data directory.
sudo mount /data/mysql
# Set ownership for the MySQL container's UID.
sudo chown 999:999 /data/mysql
