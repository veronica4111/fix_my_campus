# AWS to Azure mapping

| AWS | Azure | Notes |
| --- | --- | --- |
| EC2 | Virtual Machine | Ubuntu VM hosts Docker Compose. |
| VPC | Virtual Network (VNet) | This deployment creates public and private subnets; the private subnet is for segmentation demonstration and has no workload. |
| Security Group | Network Security Group (NSG) | NSGs attach to a subnet or NIC, use priorities, have explicit deny rules, and are stateful. |
| EBS | Managed Disk | Persistent block storage attached to the VM. |
| EBS snapshot | Disk snapshot | Point-in-time managed disk copy used to create a recovery disk. |
| S3 | Blob Storage | Private container stores report images. |
| Presigned URL | SAS, using user delegation | The app creates a time-limited read SAS for an individual blob using a user delegation key. |
| Instance profile / LabRole | Managed Identity + RBAC | The VM identity receives Storage Blob Data Contributor scoped to the storage account. |
| AWS CLI | Azure CLI (`az`) | Used for provisioning, inspection, and cleanup. |

## My observations: AWS vs Azure

Observations from deploying FixMyCampus (Flask + MySQL in Docker Compose) on both platforms. 

| Topic | AWS (our implementation) | Azure (our implementation) | Technical observation |
|---|---|---|---|
| **Compute** | `t3.small` (2 vCPU, 2 GiB), Amazon Linux 2023, key pair, `dnf` bootstrap script, LabInstanceProfile attached. | `Standard_B2s` (2 vCPU, 4 GiB), Ubuntu 22.04 LTS, SSH key only, provisioned with `cloud-init`. | Azure gave twice the RAM in a similar burstable class, which suited Flask plus MySQL 8.4. On AWS we ran a bootstrap script after boot; on Azure `--custom-data` installed Docker at first boot. Both needed a re-login for the docker group to take effect. |
| **Compute: public IP** | No Elastic IP, so the public IP changed after every stop/start (three different addresses were recorded). | Static Standard public IP created by the scripts. | The static IP kept the demo URL stable. It is a billable resource and must be deleted at cleanup. |
| **Networking** | VPC 10.0.0.0/16, public 10.0.0.0/24, private 10.0.1.0/24, explicit Internet Gateway and two route tables (the private one has no internet route). | VNet 10.0.0.0/16, `snet-public` 10.0.1.0/24, `snet-private` 10.0.2.0/24. No gateway or route table was created by us. | AWS needs explicit routing to make a subnet public. In Azure, internet reachability comes from the public IP plus the NSG, and default system routes already exist in the VNet. In both, the private subnet is a segmentation demo with no workload. |
| **Security** | Security Group `FixMyCampus-EC2-SG`: port 80 open, SSH restricted, no rule for 3306. Allow-only rules, attached to the instance. | `nsg-fixmycampus-public` on the subnet and the VM NIC: 22 from our `/32`, 80 from Internet, no 3306. Private NSG allows only 10.0.1.0/24 and denies Internet. | NSGs use priorities and support explicit deny, so the private subnet could be locked down with a deny rule, which a Security Group cannot express. An NSG on both subnet and NIC means traffic must pass both. Standard public IPs are closed by default until an NSG allows traffic. |
| **Storage: block** | 20 GiB gp3 EBS, XFS, appeared as `nvme1n1`, mounted at `/data` (MySQL files in `/data/mysql`). | 16 GiB managed disk (Premium SSD, StandardSSD fallback in the script), ext4, LUN 0, mounted at `/data/mysql`. | AWS device names changed with NVMe (`/dev/sdb` appeared as `nvme1n1`). Azure exposes a stable path `/dev/disk/azure/scsi1/lun0` for the LUN, which is easier to script. Both required formatting the empty disk and giving UID 999 ownership for MySQL. |
| **Storage: snapshot** | EBS snapshot, restored into a new volume. | Disk snapshot is its own resource; a new disk is created from it, attached as LUN 1, and mounted read-only at `/data/recovery`. | The recovery flow is equivalent. In Azure the snapshot is an explicit resource in the resource group, and attaching a second disk to the same VM let us compare data without touching the original. |
| **Storage: object** | S3 bucket `fixmycampus-images-...`: private, versioned, Block Public Access on. Presigned URL (300 s) returned HTTP 200; the unsigned URL returned 403. | Storage account (Standard_LRS, TLS 1.2 minimum, public blob access disabled) with private container `report-images`. User delegation SAS (300 s). | Same outcome: signed access works, unsigned is denied. Azure adds one layer, the storage account, above the container. AWS versioning was used for object recovery; we did not rely on blob versioning on Azure. |
| **IAM** | Learner Lab does not allow creating roles, so we used the pre-made `LabInstanceProfile` / `LabRole`. Permissions were mapped through allowed/denied tests. | System-assigned managed identity (one flag on the VM) plus `Storage Blob Data Contributor` scoped to the storage account only. | On Azure we could design least privilege ourselves (role plus narrow scope). On AWS the role was fixed by the lab, so we could only test it. A user delegation SAS needs the identity to request a delegation key, which is why a data-plane role with that action is required rather than a plain reader role. |
| **CLI** | `aws` CLI used for the bucket and snapshots. | `az` CLI used for every resource, plus inspection commands. | `az` commands follow `az <service> <resource> <verb>`, and a single script can create everything from shared variables. `-o table` made Azure output easier to read in the demo. |
| **Pricing / resource management** | `t3.small` about $0.0208/hour (from our cost estimate); resources cleaned up one by one (volumes, snapshots, bucket). | Everything lives in resource group `rg-fixmycampus-azure`; one `az group delete` removes it. | The resource group made cleanup simpler and safer. AWS has no equivalent container, so leftover snapshots or volumes can keep costing.  |
| **Ease of deployment and administration** | Mostly console-driven setup, in a lab that restricts regions and role creation. | Script-driven setup; region limited by the student subscription (`denmarkeast` is configured). | Azure was quicker to reproduce from scripts, while AWS was mostly manual console work with screenshots.. |


