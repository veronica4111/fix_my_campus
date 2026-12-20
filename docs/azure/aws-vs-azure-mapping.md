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

## My observations

### Compute
- TODO

### Networking
- TODO

### Storage
- TODO

### IAM
- TODO

### Pricing
- TODO

### Ease of use
- TODO
