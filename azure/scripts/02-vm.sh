#!/usr/bin/env bash
set -euo pipefail
# Load the shared deployment names.
source "$(dirname "$0")/00-vars.sh"
# Create a static public IP for browser access and SSH.
az network public-ip create -g "$RG" -n "$PUBLIC_IP" --sku Standard --allocation-method Static -o none
# Create the VM NIC in the public subnet and attach its NSG and public IP.
az network nic create -g "$RG" -n "${VM_NAME}-nic" --vnet-name "$VNET" --subnet "$SNET_PUBLIC" --network-security-group "$NSG_PUBLIC" --public-ip-address "$PUBLIC_IP" -o none
# Create Ubuntu 22.04 with SSH keys only and a system identity. Standard_B2s has 2 vCPU/4 GiB burstable capacity, enough for Flask and MySQL 8.4 at low cost.
az vm create -g "$RG" -n "$VM_NAME" --nics "${VM_NAME}-nic" --image Ubuntu2204 --size Standard_B2s --admin-username azureuser --authentication-type ssh --generate-ssh-keys --assign-identity --custom-data "$(dirname "$0")/../cloud-init.yaml" -o table
