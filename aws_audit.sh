#!/usr/bin/env bash
# aws_audit.sh - Read-only inventory of EC2, EBS and S3 using AWS CLI v2.
#
# Usage:   ./aws_audit.sh <region> <bucket-name> [object-key]
# Example: ./aws_audit.sh us-east-1 my-lab-bucket reports/test.txt
#
# Credentials: taken from "aws configure", AWS_PROFILE, SSO or an IAM role.
#              Never write access keys inside this script.
# Exit codes:  0 = all OK, 1 = some step failed, 2 = bad input or setup.

set -u -o pipefail          # stop on unset variables, catch pipe failures

# ---- Inputs -------------------------------------------------------------
if [ $# -lt 2 ] || [ $# -gt 3 ]; then
  echo "Usage: $0 <region> <bucket-name> [object-key]" >&2
  exit 2
fi
REGION="$1"
BUCKET="$2"
KEY="${3:-}"                # optional

# ---- Pre-flight checks --------------------------------------------------
command -v aws >/dev/null 2>&1 || { echo "ERROR: AWS CLI not installed." >&2; exit 2; }

# Fails early if credentials are missing or expired
aws sts get-caller-identity --region "$REGION" --output table \
  || { echo "ERROR: cannot authenticate. Check credentials/region." >&2; exit 2; }

FAILED=0

# Run one step; report a failure but continue with the next steps
run() {
  local title="$1"; shift
  echo
  echo "=== $title ==="
  if ! "$@"; then
    echo "WARNING: step failed: $title" >&2
    FAILED=1
  fi
}

# ---- 1) EC2: instances --------------------------------------------------
run "EC2 instances" aws ec2 describe-instances --region "$REGION" \
  --query 'Reservations[].Instances[].[InstanceId,InstanceType,State.Name]' \
  --output table

# ---- 2) EBS: volumes ----------------------------------------------------
run "EBS volumes" aws ec2 describe-volumes --region "$REGION" \
  --query 'Volumes[].[VolumeId,Size,VolumeType,State,Encrypted]' \
  --output table

# ---- 3) EBS: snapshots owned by this account only -----------------------
run "EBS snapshots" aws ec2 describe-snapshots --region "$REGION" \
  --owner-ids self \
  --query 'Snapshots[].[SnapshotId,VolumeId,VolumeSize,State,StartTime]' \
  --output table

# ---- 4) S3: first 10 objects --------------------------------------------
run "S3 objects in $BUCKET" aws s3api list-objects-v2 --region "$REGION" \
  --bucket "$BUCKET" --max-keys 10 --no-paginate \
  --query 'Contents[].[Key,Size,LastModified]' \
  --output table

# ---- 5) S3: metadata of one object (optional) ---------------------------
if [ -n "$KEY" ]; then
  run "S3 object $KEY" aws s3api head-object --region "$REGION" \
    --bucket "$BUCKET" --key "$KEY" --output table
fi

echo
if [ "$FAILED" -eq 0 ]; then
  echo "Done: all steps succeeded."
else
  echo "Done with errors: see warnings above." >&2
fi
exit "$FAILED"
