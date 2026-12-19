#!/usr/bin/env bash
set -euo pipefail
# Load the shared deployment names.
source "$(dirname "$0")/00-vars.sh"
# Create the project resource group in the selected region.
az group create --name "$RG" --location "$LOCATION" -o table
# Create the VNet address space.
az network vnet create -g "$RG" -n "$VNET" --address-prefixes 10.0.0.0/16 -o none
# Create the public subnet.
az network vnet subnet create -g "$RG" --vnet-name "$VNET" -n "$SNET_PUBLIC" --address-prefixes 10.0.1.0/24 -o none
# Create the private subnet.
az network vnet subnet create -g "$RG" --vnet-name "$VNET" -n "$SNET_PRIVATE" --address-prefixes 10.0.2.0/24 -o none
# Create the public subnet NSG.
az network nsg create -g "$RG" -n "$NSG_PUBLIC" -o none
# Allow SSH only from the operator's current public IPv4 address.
az network nsg rule create -g "$RG" --nsg-name "$NSG_PUBLIC" -n Allow-SSH-My-IP --priority 100 --direction Inbound --access Allow --protocol Tcp --source-address-prefixes "$MY_IP/32" --destination-port-ranges 22 -o none
# Allow HTTP from the Internet for the web application.
az network nsg rule create -g "$RG" --nsg-name "$NSG_PUBLIC" -n Allow-HTTP-Internet --priority 110 --direction Inbound --access Allow --protocol Tcp --source-address-prefixes Internet --destination-port-ranges 80 -o none
# Create the private subnet NSG.
az network nsg create -g "$RG" -n "$NSG_PRIVATE" -o none
# Allow inbound traffic from the public subnet to private subnet workloads.
az network nsg rule create -g "$RG" --nsg-name "$NSG_PRIVATE" -n Allow-Public-Subnet --priority 100 --direction Inbound --access Allow --protocol '*' --source-address-prefixes 10.0.1.0/24 --destination-port-ranges '*' -o none
# Deny Internet inbound traffic to the private subnet.
az network nsg rule create -g "$RG" --nsg-name "$NSG_PRIVATE" -n Deny-Internet --priority 200 --direction Inbound --access Deny --protocol '*' --source-address-prefixes Internet --destination-port-ranges '*' -o none
# Deny all remaining inbound sources, overriding the default broad VNet allowance.
az network nsg rule create -g "$RG" --nsg-name "$NSG_PRIVATE" -n Deny-Other-Inbound --priority 210 --direction Inbound --access Deny --protocol '*' --source-address-prefixes '*' --destination-port-ranges '*' -o none
# Associate the public NSG with its subnet.
az network vnet subnet update -g "$RG" --vnet-name "$VNET" -n "$SNET_PUBLIC" --network-security-group "$NSG_PUBLIC" -o none
# Associate the private NSG with its subnet.
az network vnet subnet update -g "$RG" --vnet-name "$VNET" -n "$SNET_PRIVATE" --network-security-group "$NSG_PRIVATE" -o none
