# Azure architecture

```mermaid
flowchart LR
    Browser -->|HTTP :80| PublicIP[Public IP]
    subgraph RG[Resource Group]
      subgraph VNet[Virtual Network 10.0.0.0/16]
        subgraph PublicSubnet[snet-public 10.0.1.0/24 with public NSG]
          VM[Ubuntu VM]
          subgraph Docker[Docker Compose]
            Flask[Flask app]
            MySQL[MySQL 8.4]
          end
          Disk[Managed Disk mounted at /data/mysql]
        end
        subgraph PrivateSubnet[snet-private 10.0.2.0/24 with private NSG]
          PrivateWorkloads[Private subnet]
        end
      end
      Identity[VM system-assigned managed identity] --> RBAC[Storage Blob Data Contributor RBAC]
      RBAC --> Account[Storage Account]
      Account --> Container[Private report-images Blob container]
    end
    PublicIP --> VM
    VM --> Docker
    MySQL --> Disk
    VM --> Identity
```
