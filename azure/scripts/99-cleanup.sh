#!/usr/bin/env bash
set -euo pipefail
# Load the shared resource group and VM names.
source "$(dirname "$0")/00-vars.sh"
# Explain how to deallocate the VM to stop compute charges without deleting resources.
echo "To deallocate compute before full cleanup: az vm deallocate --resource-group '$RG' --name '$VM_NAME'"
# Require explicit confirmation before removing the resource group.
read -r -p "Delete Azure resource group $RG and all resources? Type yes: " CONFIRM
# Cancel cleanup unless the user typed the expected confirmation.
[[ "$CONFIRM" == yes ]] || { echo "Cleanup cancelled."; exit 0; }
# Start asynchronous deletion of the project resource group.
az group delete --name "$RG" --yes --no-wait
