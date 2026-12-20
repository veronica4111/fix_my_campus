# Azure architecture

```mermaid
flowchart LR
  Browser[Browser] -->|HTTP TCP 80| PIP[Static Standard public IP pip-fixmycampus]
  subgraph RG[Resource group rg-fixmycampus-azure, location denmarkeast]
    subgraph VN[ vnet-fixmycampus 10.0.0.0/16 ]
      subgraph PUB[snet-public 10.0.1.0/24; nsg-fixmycampus-public attached to subnet and VM NIC]
        VM[vm-fixmycampus Ubuntu2204 Standard_B2s; azureuser SSH keys only; system identity]
        subgraph Docker[Docker Compose]
          Flask[Flask + Gunicorn TCP 8000]
          DB[(MySQL 8.4 TCP 3306 internal only)]
        end
        Disk[16 GiB Premium_LRS or StandardSSD_LRS fallback; LUN 0; /data/mysql]
        Recovery[recovery disk StandardSSD_LRS; LUN 1; read-only /data/recovery]
      end
      subgraph PRIV[snet-private 10.0.2.0/24; nsg-fixmycampus-private]
        Empty[No workload deployed; segmentation demonstration]
      end
    end
    Identity[System-assigned VM identity] -->|Storage Blob Data Contributor, scope storage account| Account[StorageV2 Standard_LRS; TLS 1.2 minimum; public blob access disabled]
    Account --> Container[Private report-images container]
  end
  PIP --> VM
  VM --> Docker
  Flask --> DB
  DB --> Disk
  Disk -. snapshot .-> Recovery
  Flask -->|DefaultAzureCredential upload / delegation key| Identity
  Flask -->|time-limited user delegation SAS| Container
```

Public NSG inbound rules: TCP 22 from the deployment operator's IPv4 `/32` and TCP 80 from `Internet`; no 3306 rule. Private NSG allows all protocols/ports from `10.0.1.0/24`, denies Internet, then denies all other inbound sources. No workload runs in the private subnet. The data disk is 16 GiB; Premium_LRS creation falls back to StandardSSD_LRS if that command fails. The recovery disk is attached at LUN 1 from a snapshot and mounted read-only for recovery demonstration.
