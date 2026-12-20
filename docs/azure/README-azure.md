# Azure deployment runbook

The deployment scripts use resource group `rg-fixmycampus-azure`, location `denmarkeast`, VNet `vnet-fixmycampus` (`10.0.0.0/16`), public/private subnets `snet-public` (`10.0.1.0/24`) and `snet-private` (`10.0.2.0/24`), VM `vm-fixmycampus`, public IP `pip-fixmycampus`, and storage account `fixmycampusazure2026`. The private subnet and NSG demonstrate segmentation; no workload runs there.

## Run order

Run provisioning scripts from the repository root on your workstation after installing Azure CLI and signing in (`az login`, then `az account set --subscription <name-or-id>`). The configured region and VM SKU availability are [TODO: verify on the live deployment].

1. `bash azure/scripts/00-vars.sh` displays nothing; it defines shared values, discovers the current public IPv4 through `ifconfig.me`, and requires `curl`.
2. Run `bash azure/scripts/01-network.sh`, then `02-vm.sh`, then `03-disk.sh`. These create the resource group/network/rules, VM and public IP, then attach the 16 GiB data disk at LUN 0. Disk creation first requests Premium_LRS, then attempts StandardSSD_LRS on any failure.
3. Wait for cloud-init, which installs Git and Docker Engine/Compose. SSH from the workstation using `ssh azureuser@<VM-public-IP>`; key-based auth uses the local generated SSH key. Clone the `azure` branch on the VM (or use the existing checkout). Ensure the latest intended branch changes have been pushed before cloning; this runbook does not push.
4. On the VM, run `sudo bash azure/scripts/remote/mount-disk.sh` from that checkout. It expects an existing filesystem on LUN 0, adds its UUID to `/etc/fstab` if absent, and mounts it at `/data/mysql`. It does not format a blank disk. Verify with `findmnt /data/mysql`.
5. From the workstation, run `bash azure/scripts/04-snapshot-recovery.sh`. It SSHes to the VM, writes then removes a marker on `/data/mysql`, snapshots `${VM_NAME}-data`, creates and attaches `${VM_NAME}-recovery` at LUN 1, and mounts it read-only at `/data/recovery` to demonstrate marker recovery. It assumes the SSH key and mount are working.
6. From the workstation, run `bash azure/scripts/05-storage.sh`, `06-rbac.sh`, and `07-cli-demo.sh` in order. The storage script creates StorageV2/Standard_LRS with TLS 1.2 minimum and public blob access disabled, a private `report-images` container, uploads/downloads a sample, generates a one-minute read-only user delegation SAS, tests SAS/anonymous/expired access, and writes the SAS URL to ignored `azure/.generated/`. Do not copy that URL into Git or screenshots. RBAC assigns `Storage Blob Data Contributor` to the VM identity at the storage account resource scope. Propagation is [TODO: verify on the live deployment].
7. On the VM, edit `/opt/fixmycampus/.env` (created from `.env.azure.example` by the first deployment run) and replace every `CHANGE_ME` value. Set `AZURE_STORAGE_ACCOUNT_NAME=fixmycampusazure2026`; preserve `STORAGE_BACKEND=azure_blob`. Do not add storage keys. The container's managed identity/IMDS access is [TODO: verify on the live deployment].
8. Still on the VM, run `bash azure/scripts/remote/deploy.sh`. It pulls `origin azure`, requires `/data/mysql` mounted, builds and starts Compose, then checks `/healthz`, `/healthz/db`, `/healthz/storage` locally.
9. Browse to `http://<VM-public-IP>/`; capture the evidence below.

If your public IP changes, rerun `01-network.sh` only after considering that its create operations are not generally safe to repeat; update the SSH rule through Azure CLI/portal as appropriate. This script discovers the IP at execution time. Script rerun/idempotency behavior is a known limitation; see [Security notes](SECURITY.md).

## Evidence to capture

| Grading item | Screenshot evidence |
|---|---|
| VM and Docker | VM overview with Ubuntu 22.04, Standard_B2s and public IP; SSH terminal with `docker ps`; browser showing app on public IP. |
| VNet, subnets, NSGs | VNet CIDR and both subnet CIDRs; both NSGs and rules showing SSH source restriction, HTTP 80, no 3306. |
| Disk and recovery | VM disk listing with LUN 0; `findmnt /data/mysql`; snapshot; recovery disk LUN 1 and read-only `/data/recovery` marker. |
| Blob and SAS | Private container/sample blob; successful SAS read, anonymous denial, expired SAS denial. Redact SAS URL/token. |
| RBAC | VM identity role assignment showing Storage Blob Data Contributor at storage account scope. |
| Azure CLI | Output of `07-cli-demo.sh` showing VM, public NSG rules, disks, blobs, and scoped role assignment. |

## Troubleshooting and cost

- SSH timeout after an IP change: current SSH rule permits only the IPv4 `/32` discovered when network provisioning ran; update it for your current IP.
- Blob authorization immediately after `06-rbac.sh`: allow for RBAC propagation, then retry; live timing is [TODO: verify on the live deployment].
- `/healthz/storage` fails while DB is healthy: check VM identity assignment, account name/container, RBAC propagation, and whether the app container can reach Azure IMDS at `169.254.169.254`; IMDS reachability is [TODO: verify on the live deployment].
- To reduce compute charges, deallocate the VM with `az vm deallocate --resource-group rg-fixmycampus-azure --name vm-fixmycampus`. Disks, snapshots, public IP and storage can continue to incur charges. `99-cleanup.sh` asks for `yes` before deleting the resource group and all resources.
