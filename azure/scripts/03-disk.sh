#!/usr/bin/env bash
set -euo pipefail
# Load the shared deployment names.
source "$(dirname "$0")/00-vars.sh"
# Create a 16 GiB Premium SSD, falling back to Standard SSD when restricted.
az disk create -g "$RG" -n "${VM_NAME}-data" --size-gb 16 --sku Premium_LRS -o none || az disk create -g "$RG" -n "${VM_NAME}-data" --size-gb 16 --sku StandardSSD_LRS -o none
# Attach the data disk at LUN 0 for MySQL files.
az vm disk attach -g "$RG" --vm-name "$VM_NAME" --name "${VM_NAME}-data" --lun 0 -o table
