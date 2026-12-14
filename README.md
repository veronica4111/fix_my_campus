# FixMyCampus

FixMyCampus is a Flask application for reporting campus maintenance issues, tracking their
progress, and letting an authenticated facilities admin update report status. Its current
persistence layer uses MySQL with three related tables. Image upload to S3 remains pending.

## Stack and layout

- Flask, Jinja templates, and the existing CSS/JavaScript frontend.
- PyMySQL connecting to MySQL 8.4; no ORM is used.
- Docker Compose runs Flask and MySQL as separate services on a private bridge network.
- The Flask port is published; MySQL port 3306 is exposed only to other Compose services.
- MySQL data uses the `MYSQL_DATA_PATH` bind mount, suitable for the EC2 EBS path.
- `database/init/001_create_report_schema.sql` creates the schema and seeds categories on
  first initialization of an empty MySQL data directory.

Important paths:

| Path | Purpose |
|---|---|
| `app/routes.py` | Existing pages, form validation, admin login, health routes, and error handling |
| `app/repository.py` | Demo and MySQL implementations of the report repository |
| `app/db.py` | PyMySQL connection factory and `/healthz/db` check |
| `app/templates/` | Existing public and admin pages, including the status history display |
| `database/init/` | The single read-only Compose initialization directory |
| `tests/test_repository.py` | Mock-backed repository, configuration, and transaction tests |
| `docs/API_CONTRACT.md` | Detailed data model, repository, route, environment, and verification contract |

## Data model and public tracking

The schema contains:

1. `categories`: unique category names seeded with Electricity, Furniture, Air Conditioning,
   Cleaning, and Other. Additional categories can be added as rows.
2. `reports`: issue details, internal auto-increment ID, category foreign key, status ENUM,
   optional `image_key`, timestamps, `resolved_at`, and a unique random `tracking_code`.
3. `report_updates`: append-only status and optional admin comment history linked to reports.

The report list and details preserve the existing template fields. Repository queries join the
category name into `category` and populate `admin_update` with the latest non-empty history
comment. Each new report gets a Pending history entry. Admin status changes and their history
entries are written atomically. `resolved_at` is set when resolved and cleared if reopened.

Public report detail pages use `/reports/<tracking_code>`; they do not look up reports by
sequential database ID. Admin review still uses internal IDs behind the existing
`ADMIN_PASSWORD` session login. No users table or new authentication mechanism was added.

## Runtime configuration and demo mode

The app selects its repository when the Flask app is created:

- With `MYSQL_DATABASE` set, it selects MySQL. A connection or query failure does not switch to
  demo records.
- With `APP_ENV=production` and no `MYSQL_DATABASE`, startup fails with a configuration error.
- Partial `MYSQL_*` configuration without `MYSQL_DATABASE` also fails instead of masking a
  broken database setup with demo data.
- With no MySQL settings, `APP_ENV=development` or `APP_ENV=test` selects read-only demo data.
  `DEMO_MODE=true` is also supported for non-production environments outside those names.
- `APP_ENV=production` always requires MySQL, even if `DEMO_MODE=true` is set.

`compose.yaml` defaults `APP_ENV` to `production`. `.env.example` also sets production. Set
`APP_ENV=development` explicitly when running a local preview without MySQL. The Compose
deployment requires its MySQL and admin/session secrets regardless of demo mode.

## Run locally

### Demo preview with Flask (Windows PowerShell)

Run from the project directory. These commands enable preview data without configuring MySQL:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:APP_ENV = 'development'
'MYSQL_HOST','MYSQL_PORT','MYSQL_DATABASE','MYSQL_USER','MYSQL_PASSWORD' | ForEach-Object {
  Remove-Item "Env:$_" -ErrorAction SilentlyContinue
}
python -m flask --app wsgi:app run --debug
```

Open <http://127.0.0.1:5000/>. Demo mode is read-only. `/healthz` is live; `/healthz/db` reports
an unavailable database unless MySQL is separately configured.

### Persistent local deployment with Docker Compose

Copy `.env.example` to `.env`, replace every `CHANGE_ME` value, and set `APP_PORT=8080` for a
local host port. Keep `APP_ENV=production` when using Compose. Then run:

```powershell
Copy-Item .env.example .env
# Edit .env before starting; use unique local passwords and a strong SECRET_KEY.
docker compose config
docker compose build
docker compose up -d
docker compose ps
```

Open <http://localhost:8080/>. Admin login is at <http://localhost:8080/admin/login>.
Check <http://localhost:8080/healthz> and <http://localhost:8080/healthz/db>.

The SQL initialization script runs only when MySQL creates a new, empty data directory. It does
not migrate an already initialized database. Adding or changing the initialization script does
not alter existing MySQL data. Do not delete the data directory or use `docker compose down -v`
to force initialization. An existing database schema needs a deliberate, separately reviewed
migration before the new repository can use it.

## Health, network, and persistence checks

- `/healthz` is a liveness route and does not touch MySQL.
- `/healthz/db` runs `SELECT 1` using the configured database connection and returns HTTP 503
  when unavailable. Connection detail strings do not include credentials.
- The database health check gates Flask startup in Compose.
- Confirm `docker compose ps` shows no host `3306` mapping for `db`. `expose: 3306` allows
  service-to-service access on the private network only.
- Reports and status history persist in the host directory configured by `MYSQL_DATA_PATH`.
- Use `docker compose stop` / `start` or `down` / `up -d` to restart while retaining the bind
  mounted data. Avoid `down -v`; never delete production database files as a reset procedure.

## EC2 and EBS configuration

The repository does not create or modify AWS resources. On the EC2 host, configure the existing
EBS bind mount in `.env`:

```dotenv
APP_ENV=production
MYSQL_DATA_PATH=/data/mysql
APP_PORT=80
```

The directory must be prepared for the MySQL container's UID 999 as required by the deployment
environment. Keep port 3306 closed to the host and in the security group. The database remains
on the Compose network. The EC2 instance profile is reserved for future S3 integration; this
application currently makes no S3 calls and needs no AWS keys in `.env`.

## Image storage

S3 uploads are not implemented. A submitted image is not written to local storage, MySQL, or a
placeholder URL. The report itself may be saved, and the submit flow tells the reporter that
the image was not stored. `image_key` and the existing image response field remain available
for later S3 work.

## Verification status

The following checks were executed for the current implementation:

- 11 unit tests using a SQL-aware fake connection: category retrieval; report creation and
  tracking code; status history and latest comment; missing reports; parameterized values;
  production configuration; no fallback after a database connection failure; category page
  failure response; rollback on report-history insert failure; rollback on status-history insert
  failure; and `resolved_at` set/clear behavior.
- Python compilation for `app` and `tests`.
- Flask test-client smoke checks for `/healthz`, `/healthz/db` without MySQL, public tracking
  code lookup, sequential-ID lookup returning 404, and admin login redirection.
- `docker compose config` with placeholder settings, including the production environment,
  private MySQL service, retained data bind mount, and read-only init mount.
- `git diff --check`.

These checks do not verify MySQL SQL execution or persistence against a live database. Docker
build/start, container health checks, initialization of MySQL, `/healthz/db` returning 200,
and persistence across container restarts have not been run because the Docker engine and a
live MySQL server were unavailable in the development environment.

## Secrets

`.env` is ignored by Git and Docker build context. Never commit `.env`, passwords, session
secrets, or AWS credentials. Use strong, separate values for `MYSQL_PASSWORD`,
`MYSQL_ROOT_PASSWORD`, `ADMIN_PASSWORD`, and `SECRET_KEY`.
