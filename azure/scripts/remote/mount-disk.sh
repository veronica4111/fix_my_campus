
#!/usr/bin/env bash
set -euo pipefail

# Identify the Azure managed disk attached at LUN 0.
DEVICE=/dev/disk/azure/scsi1/lun0

# Wait up to one minute for the disk to appear.
for _ in $(seq 1 30); do
    [[ -e "$DEVICE" ]] && break
    sleep 2
done

# Resolve the symbolic link to the actual block device.
REAL_DEVICE=$(readlink -f "$DEVICE")

# Stop if the expected managed disk is unavailable.
[[ -b "$REAL_DEVICE" ]] || {
    echo "LUN 0 disk not found or is not a block device" >&2
    exit 1
}

echo "LUN 0 device: $REAL_DEVICE"

# Verify that the disk already has a filesystem.
if ! sudo blkid "$REAL_DEVICE" >/dev/null 2>&1; then
    echo "No filesystem found. Stopping to protect existing data." >&2
    exit 1
fi

# Read the filesystem UUID.
UUID=$(sudo blkid -s UUID -o value "$REAL_DEVICE")

# Create the MySQL data mount directory.
sudo mkdir -p /data/mysql

# Add an idempotent UUID fstab entry.
grep -q "UUID=$UUID" /etc/fstab ||
    echo "UUID=$UUID /data/mysql ext4 defaults,nofail 0 2" |
    sudo tee -a /etc/fstab

# Mount only if it is not already mounted.
if ! mountpoint -q /data/mysql; then
    sudo mount /data/mysql
fi

echo "Disk mount status:"
findmnt /data/mysql

echo "Disk usage:"
df -h /data/mysql
