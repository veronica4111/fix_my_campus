#!/usr/bin/env bash
set -euo pipefail
# Select the Azure resource group for this deployment.
RG="${RG:-rg-fixmycampus-azure}"
# Choose a region allowed by the student subscription before running deployment scripts.
LOCATION="${LOCATION:-CHANGE_ME}"
# Name the virtual network and its subnets.
VNET="${VNET:-vnet-fixmycampus}"
SNET_PUBLIC="${SNET_PUBLIC:-snet-public}"
SNET_PRIVATE="${SNET_PRIVATE:-snet-private}"
# Name the public and private subnet security groups.
NSG_PUBLIC="${NSG_PUBLIC:-nsg-fixmycampus-public}"
NSG_PRIVATE="${NSG_PRIVATE:-nsg-fixmycampus-private}"
# Name the Linux VM and static public IP.
VM_NAME="${VM_NAME:-vm-fixmycampus}"
PUBLIC_IP="${PUBLIC_IP:-pip-fixmycampus}"
# Use a globally unique lowercase 3-24 character Storage account name.
STORAGE_ACCOUNT="${STORAGE_ACCOUNT:-fixmycampus$(printf '%04x' "$RANDOM")$(date +%s | tail -c 5)}"
# Name the private report image container.
CONTAINER="${CONTAINER:-report-images}"
# Discover the operator public IP used to restrict SSH.
MY_IP="${MY_IP:-$(curl -4fsS https://ifconfig.me)}"
