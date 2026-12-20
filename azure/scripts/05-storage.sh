
#!/usr/bin/env bash
set -euo pipefail

# Load the shared account and container names.
source "$(dirname "$0")/00-vars.sh"

# Choose a harmless sample filename.
SAMPLE=azure-storage-sample.txt

# Create or update the StorageV2 account with private blobs and TLS 1.2 minimum.
az storage account create \
  -g "$RG" \
  -n "$STORAGE_ACCOUNT" \
  -l "$LOCATION" \
  --sku Standard_LRS \
  --kind StorageV2 \
  --allow-blob-public-access false \
  --min-tls-version TLS1_2 \
  -o table

# Create the private container using Azure AD authentication.
az storage container create \
  --account-name "$STORAGE_ACCOUNT" \
  -n "$CONTAINER" \
  --auth-mode login \
  -o table

# Write sample content for upload and download verification.
printf 'Fix My Campus Azure Blob sample\n' > "$SAMPLE"

# Upload the sample blob.
az storage blob upload \
  --account-name "$STORAGE_ACCOUNT" \
  --container-name "$CONTAINER" \
  --name "$SAMPLE" \
  --file "$SAMPLE" \
  --auth-mode login \
  --overwrite \
  -o table

# Download the sample blob.
az storage blob download \
  --account-name "$STORAGE_ACCOUNT" \
  --container-name "$CONTAINER" \
  --name "$SAMPLE" \
  --file azure-storage-sample-download.txt \
  --auth-mode login \
  --overwrite \
  -o table

# Calculate the SAS expiry using Python (Windows/Git Bash compatible).
if command -v python3 >/dev/null 2>&1; then
    PYTHON_CMD=python3
elif [[ -f ".venv/Scripts/python.exe" ]]; then
    PYTHON_CMD=".venv/Scripts/python.exe"
else
    echo "ERROR: Python executable not found."
    exit 1
fi

EXPIRY=$("$PYTHON_CMD" -c "from datetime import datetime, timezone, timedelta; print((datetime.now(timezone.utc) + timedelta(minutes=1)).strftime('%Y-%m-%dT%H:%MZ'))")
# Generate a read-only user delegation SAS.
SAS=$(az storage blob generate-sas \
  --account-name "$STORAGE_ACCOUNT" \
  --container-name "$CONTAINER" \
  --name "$SAMPLE" \
  --permissions r \
  --expiry "$EXPIRY" \
  --auth-mode login \
  --as-user \
  -o tsv | tr -d '\r\n')

# Remove a possible leading question mark.
SAS="${SAS#\?}"

# Stop if SAS generation returned an empty value.
[[ -n "$SAS" ]] || {
  echo "ERROR: SAS generation returned an empty token."
  exit 1
}

# Construct the Blob URL and the temporary SAS URL.
BLOB_URL="https://${STORAGE_ACCOUNT}.blob.core.windows.net/${CONTAINER}/${SAMPLE}"
SAS_URL="${BLOB_URL}?${SAS}"

# Store the temporary SAS URL in the ignored generated-output directory.
mkdir -p azure/.generated
printf '%s\n' "$SAS_URL" > azure/.generated/sample-sas-url.txt

# Prove that the read-only SAS retrieves the sample.
echo "Testing access using SAS..."
curl --globoff -fsS "$SAS_URL"
echo
echo "SAS access successful."

# Prove that unauthenticated access is denied.
echo "Testing access without SAS..."
ANON_STATUS=$(curl --globoff -sS -o /dev/null -w '%{http_code}' "$BLOB_URL")

[[ "$ANON_STATUS" != 2* ]] || {
  echo "ERROR: Unexpected unauthenticated success."
  exit 1
}

echo "Unauthenticated access denied with HTTP $ANON_STATUS"

# Wait until the SAS expiry time has passed.
sleep 65

# Verify that the expired SAS can no longer read the sample.
echo "Testing expired SAS..."
EXPIRED_STATUS=$(curl --globoff -sS -o /dev/null -w '%{http_code}' "$SAS_URL")

[[ "$EXPIRED_STATUS" != 2* ]] || {
  echo "ERROR: Expired SAS unexpectedly returned HTTP $EXPIRED_STATUS"
  exit 1
}

echo "Expired SAS denied with HTTP $EXPIRED_STATUS"
echo "Azure Blob Storage tests completed successfully."
