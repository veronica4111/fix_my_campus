# FixMyCampus

FixMyCampus is a Flask campus maintenance reporting app. Students submit issues and track them using a private tracking code; facilities staff use the admin pages to update status and review history. MySQL stores reports, categories, and status updates. Optional report photos use private S3 or Azure Blob storage.

## Architecture and stack

Flask/Jinja + Gunicorn, MySQL 8.4, Docker Compose, PyMySQL, boto3, Azure Blob SDK and Azure Identity. Compose runs app and DB on a private bridge network, publishes only the web service, and persists MySQL using `MYSQL_DATA_PATH`. See [Azure architecture](docs/azure/architecture.md) for the cloud diagram.

## Project structure

- `app/`: routes, repository, database and photo-storage adapters, templates/static assets.
- `database/init/`: initial MySQL schema and seed data.
- `azure/scripts/`: Azure provisioning, storage/RBAC, recovery and remote deployment scripts.
- `docs/`: API contract, ERD, Azure runbook and comparison.
- `tests/`: repository and storage tests.

## Configuration

Copy `.env.example` to `.env`; for Azure use `.env.azure.example`. Replace `CHANGE_ME` values and do not commit `.env`.

| Variable(s) | Purpose |
|---|---|
| `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD` | MySQL database and credentials. |
| `MYSQL_HOST`, `MYSQL_PORT` | Connection settings; Compose app host is `db`, port 3306. |
| `MYSQL_DATA_PATH` | Host persistence path (`./mysql_data` locally, `/data/mysql` on cloud VM). |
| `APP_ENV` | Runtime mode; production requires MySQL. |
| `ADMIN_PASSWORD`, `SECRET_KEY` | Admin login and Flask session signing. |
| `APP_PORT` | Published host port, typically 8080 locally or 80 on VM; app listens on 8000 in container. |
| `STORAGE_BACKEND` | `s3` (default) or `azure_blob`. |
| `S3_BUCKET`, `AWS_REGION` | S3 photo storage; on EC2 use instance role credentials, no static keys. |
| `AZURE_STORAGE_ACCOUNT_NAME`, `AZURE_STORAGE_CONTAINER` | Azure Blob account and container; default container is `report-images`. |
| `AZURE_STORAGE_CONNECTION_STRING` | Optional Azure connection-string credential; managed identity is used when unset. Avoid storing account secrets. |

When storage is unconfigured, photo uploads are unavailable. The app stores image object keys and creates temporary URLs when rendering report details.

## Run locally

```sh
cp .env.example .env
docker compose up -d --build
```

Set `APP_PORT=8080` in `.env`, then visit `http://localhost:8080/`. Stop with `docker compose down`; database files remain in the bind mount. Do not use `down -v` as routine cleanup.

Health probes: `/healthz` checks Flask liveness, `/healthz/db` checks MySQL connectivity, and `/healthz/storage` checks configured storage access.

## Deployment

The existing AWS setup uses EC2 with Docker, EBS-backed MySQL storage, an instance profile for AWS permissions, and private S3 object storage. Set `MYSQL_DATA_PATH=/data/mysql`, `APP_PORT=80`, `S3_BUCKET`, and `AWS_REGION` on the instance; do not configure static AWS keys. AWS infrastructure and deployment details are in project reports and are not provisioned by the app scripts.

For Azure provisioning and deployment follow the [Azure runbook](docs/azure/README-azure.md). It documents the actual scripts and manual VM steps.

## Tests and documentation

Run `python -m pytest -q`. API and data behavior: [API contract](docs/API_CONTRACT.md), [ERD](docs/ERD.md). Azure command reference: [CLI commands](docs/azure/CLI-COMMANDS.md); security notes: [SECURITY](docs/azure/SECURITY.md).

## Cleanup and costs

Cloud VMs, disks, snapshots, public IPs, and storage can incur charges. Deallocate the VM when idle, and delete the Azure resource group when finished using the confirmation-gated cleanup script. AWS resources require their corresponding AWS cleanup steps.
