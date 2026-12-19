#!/usr/bin/env bash
set -euo pipefail
# Load the shared account and container names.
source "$(dirname "$0")/00-vars.sh"
# Choose a harmless sample filename.
SAMPLE=azure-storage-sample.txt
# Create a StorageV2 account with private blobs and TLS 1.2 minimum.
az storage account create -g "$RG" -n "$STORAGE_ACCOUNT" -l "$LOCATION" --sku Standard_LRS --kind StorageV2 --allow-blob-public-access false --min-tls-version TLS1_2 -o table
# Create the private container using Azure AD authentication.
az storage container create --account-name "$STORAGE_ACCOUNT" -n "$CONTAINER" --auth-mode login -o table
# Write sample content for upload and download verification.
printf 'Fix My Campus Azure Blob sample\n' > "$SAMPLE"
# Upload the sample blob using the signed-in Azure identity.
az storage blob upload --account-name "$STORAGE_ACCOUNT" --container-name "$CONTAINER" --name "$SAMPLE" --file "$SAMPLE" --auth-mode login --overwrite -o table
# Download the sample blob using the signed-in Azure identity.
az storage blob download --account-name "$STORAGE_ACCOUNT" --container-name "$CONTAINER" --name "$SAMPLE" --file /tmp/azure-storage-sample-download.txt --auth-mode login --overwrite -o table
# Generate a one-minute read-only user delegation SAS so expiry can be verified in this run.
SAS=$(az storage blob generate-sas --account-name "$STORAGE_ACCOUNT" --container-name "$CONTAINER" --name "$SAMPLE" --permissions r --expiry "$(date -u -d '+1 minute' '+%Y-%m-%dT%H:%MZ')" --auth-mode login --as-user -o tsv)
# Store the temporary SAS URL in the ignored generated-output directory.
mkdir -p azure/.generated && printf '%s\n' "https://${STORAGE_ACCOUNT}.blob.core.windows.net/${CONTAINER}/${SAMPLE}?${SAS}" > azure/.generated/sample-sas-url.txt
# Prove that the read-only SAS retrieves the sample.
curl -fsS "https://${STORAGE_ACCOUNT}.blob.core.windows.net/${CONTAINER}/${SAMPLE}?${SAS}"
# Prove that an unauthenticated request is denied.
if curl -sS -o /dev/null -w '%{http_code}' "https://${STORAGE_ACCOUNT}.blob.core.windows.net/${CONTAINER}/${SAMPLE}" | grep -q '^2'; then echo 'Unexpected unauthenticated success' >&2; exit 1; fi
# Wait until the SAS expiry time has passed.
sleep 65
# Verify that the expired SAS can no longer read the sample.
EXPIRED_STATUS=$(curl -sS -o /dev/null -w '%{http_code}' "https://${STORAGE_ACCOUNT}.blob.core.windows.net/${CONTAINER}/${SAMPLE}?${SAS}")
# Fail if the expired SAS still receives a successful HTTP status.
[[ "$EXPIRED_STATUS" != 2* ]] || { echo "Expired SAS unexpectedly returned $EXPIRED_STATUS" >&2; exit 1; }
# Display the denied HTTP status for the demonstration evidence.
echo "Expired SAS denied with HTTP $EXPIRED_STATUS"
