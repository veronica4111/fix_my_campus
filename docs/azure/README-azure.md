# Fix My Campus on Azure

This runbook deploys the Flask application and MySQL with Docker Compose on an Ubuntu VM. MySQL data lives on an attached managed disk, and report images use a private Blob container. The AWS deployment remains the default when `STORAGE_BACKEND` is unset.

## Ordered deployment

1. Install Azure CLI and sign in with the student account: `az login`. Select the intended subscription with `az account set --subscription <name-or-id>`.
2. Choose a permitted region and globally unique lowercase storage account name. Export them before the scripts, for example `export LOCATION=<allowed-region>` and `export STORAGE_ACCOUNT=<unique-name>`.
3. Run `bash azure/scripts/00-vars.sh` to review names, then run `bash azure/scripts/01-network.sh`, `02-vm.sh`, and `03-disk.sh` in order. `01-network.sh` discovers your public IP for SSH access; rerun it if that IP changes.
4. Wait for cloud-init to install Docker. Clone/pull the `azure` branch on the VM, then run `sudo bash azure/scripts/remote/mount-disk.sh` from that checkout before running snapshot recovery.
5. Run `bash azure/scripts/04-snapshot-recovery.sh` through `bash azure/scripts/07-cli-demo.sh` in order from your workstation. The recovery script uses SSH to the VM.
6. On the VM, run `bash azure/scripts/remote/deploy.sh`. The first run creates `.env` from `.env.azure.example` and stops. Fill the MySQL and Flask `CHANGE_ME` values, keep `STORAGE_BACKEND=azure_blob`, set the storage account name from the deployment, and rerun.
7. Browse to the VM public IP on HTTP port 80 and verify `/healthz`, `/healthz/db`, and `/healthz/storage`.

The VM uses a system-assigned managed identity for Blob Storage. Do not put storage keys in `.env`. If the app container cannot get a managed-identity token, check that it can reach Azure IMDS at `169.254.169.254`; Docker network isolation can cause the same metadata-hop issue seen with AWS containers.

## Evidence to capture

| Grading item | Screenshot evidence |
| --- | --- |
| VM and Docker | Azure VM overview with Ubuntu/size and public IP, SSH terminal showing `docker ps`, and browser displaying the app on the public IP. |
| VNet, subnets, NSGs | VNet address space and both subnet ranges, plus public and private NSG inbound rules showing SSH limited to your IP, HTTP 80, and no 3306 rule. |
| Disk and recovery | VM disk attachment showing data disk at LUN 0, terminal showing `/data/mysql` mounted, snapshot resource, recovered disk attached at LUN 1, and marker visible under `/data/recovery`. |
| Blob and SAS | Private container and sample blob, successful SAS `curl`, denied request without SAS, and denied request after SAS expiry. Keep the generated SAS URL out of Git. |
| RBAC | Role assignment showing the VM identity has `Storage Blob Data Contributor` scoped to the storage account resource ID. |
| Azure CLI | Terminal output from `azure/scripts/07-cli-demo.sh` showing VM, NSG rules, disks, blobs, and scoped role assignment. |

## Costs and cleanup

Deallocate the VM when you stop working to reduce compute charges: `az vm deallocate --resource-group rg-fixmycampus-azure --name vm-fixmycampus`. Disks, snapshots, public IPs, and storage may still incur charges. When finished, run `bash azure/scripts/99-cleanup.sh` and confirm resource-group deletion.
