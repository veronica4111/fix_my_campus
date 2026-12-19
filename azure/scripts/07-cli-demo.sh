#!/usr/bin/env bash
set -euo pipefail
# Load the shared resource names.
source "$(dirname "$0")/00-vars.sh"
# Display VM state and address for the compute demonstration.
az vm list -d -o table
# Display public subnet inbound rules for the networking demonstration.
az network nsg rule list -g "$RG" --nsg-name "$NSG_PUBLIC" -o table
# Display managed disks for the disk demonstration.
az disk list -g "$RG" -o table
# Display blobs using the signed-in identity for the Blob Storage demonstration.
az storage blob list --account-name "$STORAGE_ACCOUNT" --container-name "$CONTAINER" --auth-mode login -o table
# Resolve the storage account scope for RBAC demonstration.
STORAGE_ID=$(az storage account show -g "$RG" -n "$STORAGE_ACCOUNT" --query id -o tsv)
# Display role assignments scoped to this account.
az role assignment list --scope "$STORAGE_ID" --all -o table
