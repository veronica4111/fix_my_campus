# Azure security notes

## Exposure and access

The VM has a Standard static public IP. The public NSG allows TCP 80 from Internet for the site and TCP 22 only from the operator IPv4 address discovered by `00-vars.sh`; it has no MySQL 3306 rule. Docker publishes Flask host port 80 to container port 8000. MySQL 3306 is only exposed to the Compose network. The private subnet has a separate NSG allowing inbound from the public subnet and denying Internet/other inbound; it is provisioned to demonstrate segmentation and has no workload in this deployment.

The Blob account disables public blob access and enforces TLS 1.2 minimum. The app uses the VM system identity through `DefaultAzureCredential`; `Storage Blob Data Contributor` is assigned at the storage account resource scope. Image display uses a short-lived user delegation SAS. `05-storage.sh` creates a one-minute read SAS for its sample and stores the generated URL under ignored `azure/.generated/`; never commit or publish SAS URLs.

## Known limitations / notes

- `00-vars.sh` hardcodes `denmarkeast` and `fixmycampusazure2026`; subscription region/SKU support and global storage-name availability are [TODO: verify on the live deployment].
- SSH source IP is discovered at script time; if it changes, the existing NSG rule can block SSH until updated.
- Most Azure create commands are not guarded for safe reruns. The disk script falls back from Premium_LRS to StandardSSD_LRS after any first-command failure, not only a SKU-related failure.
- `mount-disk.sh` refuses to format a disk with no detected filesystem, so a newly created blank data disk needs preparation before mount.
- Snapshot recovery writes and removes a marker over SSH and mounts the recovery disk with `ro`; it does not request `noload` and assumes filesystem/VM state is suitable.
- RBAC propagation and managed-identity IMDS access from the app container are [TODO: verify on the live deployment].
- The private subnet is not used by an application workload in this deployment.
