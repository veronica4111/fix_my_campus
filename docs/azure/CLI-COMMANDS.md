# Azure CLI commands

Commands are grouped by the Azure service they manage. Names and values come from `azure/scripts/`.

## Resource groups
- `az group create`: create `rg-fixmycampus-azure` in `denmarkeast`.
- `az group delete`: delete the resource group after explicit confirmation in cleanup.

## Networking
- `az network vnet create`: create `vnet-fixmycampus` with `10.0.0.0/16`.
- `az network vnet subnet create`: create public `10.0.1.0/24` and private `10.0.2.0/24` subnets.
- `az network nsg create`: create public and private NSGs.
- `az network nsg rule create`: add SSH `/32`, Internet HTTP 80, public-subnet allow and private inbound deny rules.
- `az network vnet subnet update`: associate each NSG with its subnet.
- `az network public-ip create`: create Standard static public IP.
- `az network nic create`: create the VM NIC in the public subnet with the public NSG and IP.
- `az network nsg rule list`: display public NSG rules.

## Compute and disks
- `az vm create`: create Ubuntu2204 Standard_B2s VM with SSH key authentication and system identity.
- `az vm show`: read VM public IP and identity principal ID.
- `az vm disk attach`: attach data disk at LUN 0 and recovery disk at LUN 1.
- `az vm deallocate`: stop compute billing while retaining resources.
- `az vm list`: display VM state and addresses.
- `az disk create`: create the 16 GiB data disk or snapshot-derived recovery disk.
- `az disk list`: display managed disks.
- `az snapshot create`: snapshot the data disk.
- `az snapshot` is otherwise not queried by the scripts.

## Storage
- `az storage account create`: create StorageV2 Standard_LRS account with TLS1_2 minimum and public blob access disabled.
- `az storage container create`: create the private `report-images` container using signed-in identity.
- `az storage blob upload`: upload the sample blob.
- `az storage blob download`: download the sample blob for verification.
- `az storage blob generate-sas`: generate a one-minute, read-only user delegation SAS.
- `az storage blob list`: display blobs using login authentication.
- `az storage account show`: resolve the storage account resource ID.

## Identity and access
- `az role assignment create`: assign Storage Blob Data Contributor to the VM identity at the storage account scope.
- `az role assignment list`: list assignments at that storage account scope.
