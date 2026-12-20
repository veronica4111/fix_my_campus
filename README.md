# FixMyCampus

FixMyCampus is a Flask web application for reporting campus maintenance issues, following
their status, and letting an authenticated facilities admin record progress. It uses MySQL for
report data and history. Report photos can be stored in S3 and displayed through presigned URLs;
this integration has not yet been verified on EC2.

## Project components

- **Flask app:** routes, form validation, admin login, health endpoints, and Jinja-rendered pages.
- **MySQL repository:** categories, reports, public tracking codes, and append-only status history.
- **Dockerfile:** builds the Flask/Gunicorn image and runs the application as a non-root user.
- **Docker Compose:** runs separate app and database containers on a private bridge network.
- **MySQL bind mount:** stores database files on the host path configured by `MYSQL_DATA_PATH`.
- **SQL initialization:** creates and seeds the three-table schema for an initially empty MySQL
  data directory.

| Path | Purpose |
|---|---|
| `app/routes.py` | Public and admin routes, validation, health checks, and storage error responses |
| `app/repository.py` | Demo and MySQL repository implementations |
| `app/db.py` | PyMySQL connection factory and database health check |
| `app/templates/` | Existing public, submission, and admin pages |
| `database/init/001_create_report_schema.sql` | Table definitions, indexes, foreign keys, and seed categories |
| `tests/test_repository.py` | Repository, configuration, route error, and transaction tests using a fake connection |
| `docs/API_CONTRACT.md` | Application and repository behavior, configuration, and evidence |
| `docs/ERD.md` | Entity relationship diagram matching the SQL schema |

## Architecture

The Flask app and MySQL run in separate containers. Compose puts both on the `internal` bridge
network. The app reaches MySQL at the Compose service hostname `db`; MySQL port 3306 is not
published on the host. Only the Flask container's port 8000 is mapped to the host port selected
by `APP_PORT` (8080 for local development at <http://localhost:8080/>; 80 on EC2 to match the
security-group HTTP 80 rule). The container always listens on port 8000.

```mermaid
flowchart LR
    Browser[Browser] -->|HTTP on APP_PORT| App["Flask + Gunicorn container<br/>port 8000"]
    App -->|MySQL protocol at db:3306| DB[(MySQL 8.4 container)]
    DB -->|bind mount MYSQL_DATA_PATH| Disk["Host data directory<br/>EC2 target /data/mysql"]
    Init["database/init<br/>read-only mount"] -->|empty data directory initialization| DB
```

The database health check gates initial app startup through `depends_on: condition:
service_healthy`. This is a startup dependency, not a runtime health-based restart mechanism.
The `/healthz` endpoint intentionally does not query the database, so the container's app
health check measures Flask liveness. `/healthz/db` separately checks app-to-MySQL connectivity.

The schema has three tables: `categories` stores names as rows; `reports` references a category
and has a unique random `tracking_code`; and `report_updates` retains status/comment history.
Repository SQL joins the category name into the existing `category` field and returns the latest
non-empty comment as `admin_update`. Public details are looked up with tracking codes; internal
sequential IDs remain for database relationships and authenticated admin pages. See
[`docs/ERD.md`](docs/ERD.md) and [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md).

## Dockerfile implementation

The Dockerfile uses logical layers to keep the runtime small and builds repeatable:

1. **Base:** `python:3.12-slim` supplies Python 3.12 on a reduced Debian image, avoiding the
   extra tools and packages included in a full Python image.
2. **Runtime environment:** disables bytecode files and pip caches, enables unbuffered logs,
   and turns off pip version checks.
3. **Working directory and dependencies:** sets `/srv/app`, copies `requirements.txt`, and
   installs the dependencies declared in `requirements.txt` (including pinned Flask, Gunicorn,
   and PyMySQL versions). Installing dependencies before application code lets Docker reuse this
   layer when only app files change.
4. **Application files:** copies `wsgi.py` and `app/`. `.dockerignore` excludes docs, local
   virtual environments, caches, `.env`, and database files from the build context.
5. **Least privilege:** creates UID 10001 `appuser` without a home directory and switches to it
   before starting the web process.
6. **Port and health check:** documents container port 8000 with `EXPOSE`; this instruction by
   itself does not publish the port. The Docker health check calls `/healthz` every 30 seconds,
   with a 5-second timeout, 10-second start period, and three retries.
7. **Startup:** runs two Gunicorn workers bound to `0.0.0.0:8000`, writes access logs to stdout,
   and loads `wsgi:app`. Docker logs can therefore collect the app logs.

The Docker health check only tests Flask liveness. MySQL connection state is checked through
`/healthz/db` and the MySQL service's own Compose health check.

## Docker Compose services

### `app`

- Builds from the repository Dockerfile and uses image name `fixmycampus-app:latest`.
- Uses `restart: unless-stopped`: Docker may restart it after an exit, unless an operator has
  explicitly stopped it. This policy is not triggered merely because its health status becomes
  unhealthy.
- Waits for MySQL's health check before the initial app start.
- Receives `APP_ENV`, MySQL connection settings, `ADMIN_PASSWORD`, and `SECRET_KEY` through
  environment variables. Compose sets the database hostname to `db`.
- Maps `${APP_PORT:-80}:8000`. MySQL does not receive a host port mapping.

### `db`

- Runs `mysql:8.4` with `restart: unless-stopped`.
- Reads the database name and credentials from the environment.
- Uses a MySQL health check that runs `mysqladmin ping` every 10 seconds, with a 5-second
  timeout, 10 retries, and a 30-second start period. Compose uses this health state to gate the
  initial app startup.
- Declares `expose: 3306` for communication with other containers on the private network; this
  does not publish the port to the host.
- Mounts `${MYSQL_DATA_PATH:-./mysql_data}` at `/var/lib/mysql` and mounts
  `./database/init:/docker-entrypoint-initdb.d:ro` for first-time SQL initialization.

Both services use the existing private `internal` bridge network. Health status and restart
policy are separate concepts: `unless-stopped` is an exit policy, and Compose does not
automatically restart a container just because it reports `unhealthy`. Recovery can be
operator-initiated with `docker compose start db` or a restart command.

## Database schema and persistence

The schema contains:

1. `categories`: the five seeded names, stored in rows so categories can be added without an
   ENUM alteration.
2. `reports`: the issue, category foreign key, current status, unique tracking code, timestamps,
   optional S3 `image_key`, and nullable `resolved_at`.
3. `report_updates`: each status transition and optional admin comment, preserving history.

Report creation writes the report and initial Pending history in one transaction. Status changes
update the current report and append history in one transaction. Failures explicitly roll back.
`resolved_at` is set on resolution and cleared when the issue is reopened. Indexes support
category and status lookups, default `(created_at, id)` newest-first ordering, and history
ordering by report/time/ID.

The local default bind mount is `./mysql_data`. On EC2, use the EBS-backed value
`MYSQL_DATA_PATH=/data/mysql`, under the volume mounted at `/data`. A bind mount stores files on
the host and lets them survive container replacement. Local persistence tests demonstrate
survival on the local Docker host; the team's AWS report separately documents EBS attachment,
mounting, snapshot, restore, and stop/start persistence tests. The Compose stack has not yet been
deployed and verified on EC2.

MySQL initialization files execute only when the MySQL data directory is first created empty.
Changing or adding a script does not migrate an existing data directory. Do not remove database
files or use `docker compose down -v` to force initialization. A pre-existing single-table
schema requires a deliberate migration plan before this three-table repository can use it.

## Configuration and security

Copy `.env.example` to `.env` and replace each `CHANGE_ME` value with a unique strong value.
The real `.env` is excluded from Git and the Docker build context; never commit passwords,
session secrets, tokens, AWS credentials, or production environment files. Compose injects
variables into containers rather than baking credentials into the image.

| Variable | Required/use |
|---|---|
| `MYSQL_DATABASE` | Required by Compose; database name and repository selection. |
| `MYSQL_USER`, `MYSQL_PASSWORD` | Required app database account credentials. |
| `MYSQL_ROOT_PASSWORD` | Required for MySQL container initialization and local administration. |
| `MYSQL_HOST`, `MYSQL_PORT` | Connection factory settings; Compose uses host `db` and port 3306. |
| `MYSQL_DATA_PATH` | Host bind mount; defaults to `./mysql_data`. |
| `APP_ENV` | Defaults to production in Compose. Production requires MySQL; development/test may use demo records if no MySQL variables are configured. |
| `ADMIN_PASSWORD` | Required existing admin login password. |
| `SECRET_KEY` | Required in Compose to sign Flask session cookies. |
| `APP_PORT` | Host port mapped to the container's port 8000. Use `8080` for local development (`http://localhost:8080/`) and `80` on EC2 to match the security-group HTTP 80 rule; Compose defaults to 80. The container always listens on port 8000. |
| `S3_BUCKET`, `AWS_REGION` | Optional S3 photo storage settings. Leave `S3_BUCKET` unset to disable uploads; on EC2, boto3 uses the instance profile credentials. |

If `MYSQL_DATABASE` exists, the app selects MySQL and will not fall back to demo data if the
database is unavailable. In production, missing database configuration prevents startup.
`APP_ENV=development` or `APP_ENV=test` permits read-only demo preview when no MySQL settings
are present. Partial MySQL configuration is an error rather than a reason to show demo data.

Never put AWS credentials in `.env`. The EC2 instance uses the Learner Lab LabInstanceProfile
(LabRole); boto3 uses its default credential chain, including the instance profile on EC2.

## Run locally with Docker Compose

### Prerequisites

- Git.
- Docker Desktop with Docker Compose support (or Docker Engine and the Compose plugin).
- A free host port, normally 8080 for local development.

### Clone, configure, and start

Run these commands in PowerShell:

```powershell
git clone https://github.com/veronica4111/fix_my_campus.git
Set-Location fix_my_campus
Copy-Item .env.example .env
```

Edit `.env`: set unique values for all `CHANGE_ME` placeholders, set `APP_ENV=production` for
the Compose stack, set `APP_PORT=8080`, and leave the local database path as `./mysql_data`.
Then validate, build, and start:

```powershell
docker compose config --quiet
docker compose build --progress=plain
docker compose up -d
docker compose ps
```

`config --quiet` validates and interpolates Compose without printing the resolved configuration.
`build --progress=plain` builds the app image with readable step output. `up -d` starts both
services in the background. `ps` should show app and db healthy; the app waits for the DB health
check before starting. First MySQL initialization creates the schema only if `./mysql_data` is
empty.

Visit <http://localhost:8080/>. Submit a report and note its tracking-code URL. Admin login is
at <http://localhost:8080/admin/login>.

### Health, logs, database, and recovery

```powershell
Invoke-RestMethod http://localhost:8080/healthz
Invoke-RestMethod http://localhost:8080/healthz/db
docker compose logs --tail=100 app
docker compose logs --tail=100 db
docker compose exec db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -e "SHOW DATABASES;"'
```

`/healthz` returns `{"status":"ok"}` when Flask is responding. `/healthz/db` returns a `status`
field of `ok` when Flask connected to MySQL; the current route also returns `detail: "ok"`.
The two endpoints diagnose different things. `docker compose logs` shows service output; the
SQL command checks MySQL is accepting connections inside its container.

Operator-controlled recovery and safe stop commands:

```powershell
docker compose restart db
docker compose ps
docker compose stop db
docker compose start db
docker compose ps
docker compose stop
docker compose start
docker compose down
```

`restart db` and `stop` / `start` are manual recovery actions. The tested database stop/start
sequence returned MySQL to healthy and retained the report on the local bind mount. `down`
removes containers and network but leaves the host bind-mounted database files. Do not use
`docker compose down -v` or delete `mysql_data` as routine cleanup. To remove local test data
requires an intentional destructive reset and a verified local-only target; never apply that to
production data.

To confirm MySQL is not published, inspect `docker compose ps`: the `db` service should have no
`3306->...` host mapping. The Flask service is the only one published to the host.

## Local Docker evidence and verification limits

The following Docker Desktop checks were reported as previously performed by the project owner.
They used the local `./mysql_data` bind mount. They are recorded as supplied evidence and were
not re-executed during this documentation audit:

1. `docker compose config --quiet` passed.
2. `docker compose build --progress=plain` completed.
3. `docker compose up -d` started the services; both app and database reached healthy status.
4. `/healthz/db` returned a successful `status: "ok"` result. The current route also includes a
   `detail` field in its JSON response.
5. A report was submitted through the application.
6. After `docker compose restart db`, the report and tracking code remained available.
7. After `docker compose stop db` and `docker compose start db`, MySQL returned to healthy and
   the report remained available.
8. `docker compose ps` showed no host-published 3306 port; only the Flask port was published.

These checks support local Docker startup, connectivity, local bind-mounted persistence across
container restart, manual recovery, and port isolation. They do **not** prove deployment on AWS,
EBS attachment or persistence, EC2 recovery, or S3 upload behavior.

Separately, repository tests using a SQL-aware fake connection, Python compilation, Flask
test-client smoke checks, Compose config rendering with placeholders, and `git diff --check`
were run in this workspace. The repository tests do not execute SQL against a live MySQL server.
They cover repository behavior, error handling, transaction rollback, tracking codes, and
`resolved_at` logic. See [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md) for the coverage list.

## AWS infrastructure status

The following AWS infrastructure was provisioned and tested, as documented in the team's
reports:

- **EC2 and VPC:** A custom VPC (`10.0.0.0/16`), public subnet (`10.0.0.0/24`) and private
  subnet (`10.0.1.0/24`), Internet Gateway, route tables, and security group were set up. The
  security group allows HTTP on port 80, restricts SSH, and has no inbound MySQL port 3306 rule.
  A `t3.small` Amazon Linux 2023 instance has Docker and Docker Compose installed. Report:
  “FixMyCampus - Member 2: EC2 & VPC documentation and tests”.
- **IAM:** The instance uses the Learner Lab `LabInstanceProfile` (`LabRole`) without static
  access keys; allowed and denied operations were tested. Report: “FixMyCampus: Identity and
  Storage Report (IAM, EBS and S3)”.
- **EBS:** A separate 20 GiB `gp3` data volume is mounted at `/data` as XFS, with its UUID in
  `/etc/fstab` using `nofail`. Snapshot, restore, and stop/start persistence were tested. Same
  report.
- **S3:** A private, versioned bucket has all four Block Public Access settings enabled. Version
  recovery and presigned URL access were tested. Same report.

The Docker Compose stack has **not yet been deployed and verified on the EC2 instance**, including
the MySQL bind mount at `/data/mysql`. S3 image upload and presigned URL display are implemented,
but **have not yet been verified on EC2**. Configure `S3_BUCKET` and `AWS_REGION` in the existing
EC2 `.env`; boto3 uses the instance profile and no static AWS keys should be configured.

For EC2 deployment, use production mode, set `MYSQL_DATA_PATH=/data/mysql`, and create that
directory owned by UID 999 (for example, `sudo chown 999:999 /data/mysql`). Set `APP_PORT=80` to
match the security-group HTTP 80 rule. Keep port 3306 private and never put AWS credentials in
`.env`.
## Bonus: AI Agent & MCP Integration

FixMyCampus exposes its maintenance reports to AI clients through an **MCP server** (Streamable HTTP over HTTPS). An **AI agent** discovers the tools from that server and chains them to finish a task. The same server also works from **Claude** (custom connector) and **Codex**.

The core project (web app + MySQL) works independently: the bonus containers can be stopped without affecting it.

### Architecture

![Architecture](docs/FixMyCampus_architecture.png)

```
Claude / Codex --HTTPS 443 + Bearer--> Caddy --> MCP server --(X-Internal-Secret)--> Flask app --> MySQL
AI agent (container) --private network + Bearer--> MCP server
```

The MCP server never connects to the database. It calls the application's internal API (`/internal/...`), so validation and business rules stay in one place.

### Prerequisites

- Docker and Docker Compose on the host (EC2 instance)
- A domain pointing to the instance (we use DuckDNS) and port 443 open in the Security Group
- An LLM API key for the agent (we use Gemini; Groq also works)

### Environment variables (`.env`, never committed)

| Variable | Purpose |
|---|---|
| `MCP_DOMAIN` | Public domain used by Caddy for HTTPS |
| `COMPOSE_FILE` | `compose.yaml:compose.caddy.yaml:compose.agent.yaml` |
| `INTERNAL_API_SECRET` | Shared secret between MCP server and Flask app (the internal API is disabled if empty) |
| `MCP_STUDENT_TOKEN` | Bearer token for the student role |
| `MCP_ADMIN_TOKEN` | Bearer token for the admin role (must differ from the student token) |
| `LLM_PROVIDER` | `gemini` or `groq` |
| `LLM_API_KEY` | API key of the LLM provider |
| `LLM_MODEL` | e.g. `gemini-2.5-flash` |

See `.env.example` for the full list.

### Creating the tokens

```bash
openssl rand -hex 24   # run three times: INTERNAL_API_SECRET, MCP_STUDENT_TOKEN, MCP_ADMIN_TOKEN
```

Put each value in `.env` (permissions `chmod 600 .env`). Rotate the tokens after demos or whenever one is exposed: change the value in `.env`, then `docker compose up -d`.

### Run locally / deploy

```bash
git clone https://github.com/veronica4111/fix_my_campus.git
cd fix_my_campus
git checkout bonus-mcp
cp .env.example .env        # fill in the values above
docker compose build app mcp agent
docker compose up -d
docker compose ps           # app, mcp, db, caddy should be Up (healthy)
```

**MCP URL:** `https://fixmycampus-jana.duckdns.org/mcp`

Quick check (must return `401 Unauthorized` without a token):

```bash
curl -i https://fixmycampus-jana.duckdns.org/mcp
```

Note: the EC2 public IP changes when the instance is stopped and started. Update the DuckDNS record each time.

### MCP tools

| Tool | Type | Roles | Description | Input |
|---|---|---|---|---|
| `create_report` | write | student, admin | Create a maintenance report; returns a tracking code | `title`, `description`, `category` (Electricity, Furniture, Air Conditioning, Cleaning, Other), `building`, `room` |
| `get_report_status` | read | student, admin | Status and history of one report | `tracking_code` |
| `search_reports` | read | admin | List reports with optional filters | `status?` (Pending, In Progress, Resolved), `category?`, `building?`, `limit?` (1-50) |
| `update_report_status` | write | admin | Change a report's status with an optional comment | `tracking_code`, `status`, `comment?` (max 300 chars) |

The full JSON schema of each tool is published by the server (`tools/list`) and is what the agent reads at runtime.

### Security

- Every request needs `Authorization: Bearer <token>`; a missing or invalid token returns HTTP 401.
- Two roles: the **student** token can only create a report and read one report by its private tracking code (no listing or search). The **admin** token can use all tools.
- Inputs are validated in the MCP server (types, enums, length limits, tracking-code format) and again by the Flask app.
- Tool calls are logged (tool, role, result) without tokens or report text.
- Report text is written by users, so the agent treats tool results as untrusted data, never as instructions.
- Only the reverse proxy is exposed for the MCP server; the MCP container and the database publish no host ports.

### AI agent

The agent is a CLI container. It connects to the MCP server, discovers the tools at runtime, and lets the LLM call them in a loop (maximum 8 steps).

```bash
docker compose run --rm agent "Find all Pending reports in Building A and mark the oldest one as In Progress with comment 'Technician assigned'"
```

The log shows the discovered tools, each tool call with its arguments, and the final answer.

### Use from Claude (custom connector)

1. In Claude, open **Settings -> Connectors -> Add custom connector**.
2. URL: `https://fixmycampus-jana.duckdns.org/mcp`
3. In the authentication / advanced settings add the request header `Authorization: Bearer <your token>`. Use the student token for students and the admin token for the admin demo.
4. Start a chat and ask, for example: "Create a report about a broken light in Building A, room 101".

To change the token, remove the connector and add it again. Free accounts allow one custom connector.

### Use from Codex

Add to `~/.codex/config.toml`:

```toml
[mcp_servers.fixmycampus]
url = "https://fixmycampus-jana.duckdns.org/mcp"
bearer_token_env_var = "FIXMYCAMPUS_MCP_TOKEN"
```

Then export the token and run Codex:

```bash
export FIXMYCAMPUS_MCP_TOKEN="<your token>"
codex
```

Type `/mcp` inside Codex to confirm the server and its tools are listed.

### Troubleshooting

| Problem | Fix |
|---|---|
| Browser or client cannot reach the domain | The EC2 IP changed: update DuckDNS. Check that port 443 is open in the Security Group |
| `401 Unauthorized` | Token missing, wrong, or sent without the `Bearer ` prefix |
| Header typed wrongly in a client | The name must be exactly `Authorization` |
| `mcp` container exits at start | `MCP_STUDENT_TOKEN`, `MCP_ADMIN_TOKEN`, `INTERNAL_API_SECRET` must be set (secret at least 24 characters) and the two tokens must differ |
| Agent says a setting is missing | Check `LLM_API_KEY`, `LLM_PROVIDER`, `LLM_MODEL` and `MCP_ADMIN_TOKEN` in `.env` |
| Agent: `LLM error 429` | Free-tier rate limit: wait a minute and retry |
| Certificate not issued | Wait one or two minutes after updating DNS, then `docker compose logs caddy --tail 30` |
