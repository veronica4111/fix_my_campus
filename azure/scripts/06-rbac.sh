#!/usr/bin/env bash
set -euo pipefail
# Load the shared resource names.
source "$(dirname "$0")/00-vars.sh"
# Resolve the exact storage account resource ID for the role scope.
STORAGE_ID=$(az storage account show -g "$RG" -n "$STORAGE_ACCOUNT" --query id -o tsv)
# Resolve the VM system identity principal ID.
VM_PRINCIPAL=$(az vm show -g "$RG" -n "$VM_NAME" --query identity.principalId -o tsv)
# Assign Blob Data Contributor only on the storage account; it supports uploads and delegation key issuance without subscription Owner privileges.
az role assignment create --assignee-object-id "$VM_PRINCIPAL" --assignee-principal-type ServicePrincipal --role "Storage Blob Data Contributor" --scope "$STORAGE_ID" -o table
# List assignments at the storage account scope to verify least privilege.
az role assignment list --scope "$STORAGE_ID" --all -o table
