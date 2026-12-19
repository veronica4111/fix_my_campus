#!/usr/bin/env bash
set -euo pipefail
# Load the shared deployment names.
source "$(dirname "$0")/00-vars.sh"
# Set snapshot and recovery disk resource names.
DISK="${VM_NAME}-data"
SNAP="${VM_NAME}-data-snapshot"
RECOVERY="${VM_NAME}-recovery"
# Write a marker on the attached data disk before taking the snapshot.
ssh azureuser@"$(az vm show -d -g "$RG" -n "$VM_NAME" --query publicIps -o tsv)" "echo snapshot-marker-$(date +%s) | sudo tee /data/mysql/recovery-marker.txt"
# Snapshot the data disk with its marker file.
az snapshot create -g "$RG" -n "$SNAP" --source "$DISK" -o table
# Delete the marker from the live data disk to demonstrate recovery.
ssh azureuser@"$(az vm show -d -g "$RG" -n "$VM_NAME" --query publicIps -o tsv)" "sudo rm /data/mysql/recovery-marker.txt"
# Create a new disk from the snapshot.
az disk create -g "$RG" -n "$RECOVERY" --source "$SNAP" --sku StandardSSD_LRS -o table
# Attach the recovery disk as LUN 1.
az vm disk attach -g "$RG" --vm-name "$VM_NAME" --name "$RECOVERY" --lun 1 -o table
# Mount the recovered filesystem read-only and print the recovered marker.
ssh azureuser@"$(az vm show -d -g "$RG" -n "$VM_NAME" --query publicIps -o tsv)" 'sudo mkdir -p /data/recovery && sudo mount -o ro /dev/disk/azure/scsi1/lun1 /data/recovery && sudo cat /data/recovery/recovery-marker.txt'
