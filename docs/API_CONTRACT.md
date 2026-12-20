# FixMyCampus data and API contract

This document describes the current Flask pages and the three-table MySQL repository. The
existing server-rendered frontend remains the application interface; this work does not add a
separate JSON API. For deployment workflow and container details, see [`README.md`](../README.md).
The table relationships are shown in [`ERD.md`](ERD.md).

## Data model

The only SQL initialization script is `database/init/001_create_report_schema.sql`. Compose
mounts `./database/init` read-only at `/docker-entrypoint-initdb.d`. MySQL executes init files
only when it initializes an empty data directory. Mounting this script does not alter or
migrate an existing database.

### `categories`

- `id INT AUTO_INCREMENT PRIMARY KEY`
- `name VARCHAR(60) NOT NULL UNIQUE`
- Initialization seeds Electricity, Furniture, Air Conditioning, Cleaning, and Other using
  `INSERT IGNORE`.
- Categories are stored as rows, so additions do not require altering an ENUM. The report form
  loads current names using `get_categories()`.

### `reports`

- Internal `id INT AUTO_INCREMENT PRIMARY KEY`; used for database relationships and admin-only
  review routes.
- `tracking_code VARCHAR(32) NOT NULL UNIQUE`; generated with `secrets.token_urlsafe(18)`.
  Public report lookup uses this random code, never the sequential internal ID.
- `title`, `description`, `building`, and `room` keep the existing report data and length limits.
- `category_id` references `categories.id`; report queries join `categories.name AS category`
  so the existing template/API field remains `category`.
- `status` is ENUM Pending, In Progress, or Resolved, defaulting to Pending.
- `image_key` is nullable and stores the object key for an uploaded S3 or Azure Blob report photo.
- `created_at` and `updated_at` use MySQL timestamp defaults and update behavior.
- `resolved_at` is set when a report becomes Resolved and cleared when it changes to another
  status. Repeated Resolved updates preserve the first resolution timestamp until reopened.
- Indexes support `category_id`, default newest-first `(created_at, id)` ordering, and
  status/newest filtering.

### `report_updates`

- Each row references `reports.id` and records a status, nullable `admin_comment`, and
  `created_at` timestamp.
- `(report_id, created_at, id)` is indexed for ordered history reads.
- A new report gets a Pending history entry. Every status change appends another row, including
  updates with no comment. Earlier comments are retained.
- The repository returns the latest non-empty comment as `admin_update`, preserving the field
  used by the current public and admin templates.
- The admin review page displays the stored status history.

## Repository methods and response shape

| Method | Contract |
|---|---|
| `get_categories()` | List category rows (`id`, `name`) ordered by name. |
| `list_reports()` | Return report dictionaries newest first. |
| `get_report(id)` | Internal-ID lookup for admin pages; return `None` if absent. |
| `get_report_by_tracking_code(code)` | Public lookup; return `None` if absent. |
| `create_report(data, image=None)` | When the selected storage backend is configured, upload an optional image and store its key with the Pending report and initial history in one database transaction; clean up the object if the database write fails. If upload fails, save the report without its photo. |
| `update_status(id, status, admin_update)` | Update current status and resolution timestamp, append history atomically, and return the refreshed report or `None` if missing. |
| `list_status_updates(id)` | Return history newest first, or `None` for a missing report. |

Report dictionaries retain the fields used by existing pages: `id`, `title`, `description`,
`category`, `building`, `room`, `status`, `admin_update`, `image_url`, `created_at`, and
`updated_at`. They also include repository/schema details such as `tracking_code`, `category_id`,
`image_key`, and `resolved_at`. Repository reads leave `image_url` empty; report detail routes
generate a 300-second presigned URL or user-delegation SAS at render time only when an image key exists and the selected backend is configured. List views do not include temporary URLs. MySQL datetime values remain Python
`datetime` values for Jinja formatting.

All user-provided SQL values are bound parameters. The repository uses PyMySQL dictionary rows,
closes connections/cursors with context managers, explicitly rolls back failed write
transactions, and commits report/history pairs together. Driver exceptions are converted to
sanitized `RepositoryError` messages; credentials are not returned to routes or users.

## Flask routes and error behavior

| Route | Behavior |
|---|---|
| `GET /` | Lists reports, status counts, and filters using the existing page. |
| `GET, POST /reports/new` | Loads categories, validates existing form fields, creates a Pending report, then redirects to its tracking-code URL. If an image was supplied but could not be stored, a notice explains this. |
| `GET /reports/<tracking_code>` | Public tracking-code lookup; missing reports receive the existing 404 page. A stored image is displayed with a short-lived presigned URL. Sequential IDs are not a public lookup mechanism. |
| `GET /admin/login`, `POST /admin/login` | Existing `ADMIN_PASSWORD` session login. |
| `GET /admin` | Authenticated report dashboard. |
| `GET, POST /admin/reports/<report_id>` | Authenticated internal-ID review and status change; displays append-only status history. |
| `GET /healthz` | Liveness only; does not access MySQL. |
| `GET /healthz/db` | Runs `SELECT 1`; returns 200 when connected and 503 otherwise. |
| `GET /healthz/storage` | Reports selected backend and configuration; performs an authenticated storage check when configured, returning 503 on missing configuration or failure. |

`RepositoryError` from read operations is rendered as a clear HTTP 503 page. Write errors are
shown in the corresponding form and do not produce success messages. A genuinely absent report
continues to produce HTTP 404. The database error detail returned by `/healthz/db` is limited
to an exception class name and does not reveal credentials.

The existing input rules remain: title at least five characters, description at least ten,
category selected from the database list, building and room required, supported optional image
MIME types, 5 MB request cap, and admin comments up to 300 characters. No new authentication
system or users table has been added.

## Environment and repository selection

- When `MYSQL_DATABASE` is set, the app selects `MySQLRepository`. A connection/query failure
  never triggers a fallback to demo records.
- In `APP_ENV=production`, missing `MYSQL_DATABASE` prevents app startup with a clear
  configuration error. Production never permits demo fallback, even if `DEMO_MODE=true`.
- Partial `MYSQL_*` configuration without `MYSQL_DATABASE` also fails clearly.
- With no MySQL variables, `APP_ENV=development` or `APP_ENV=test` selects read-only demo
  records. `DEMO_MODE=true` can explicitly enable preview in a non-production environment with
  another `APP_ENV` value.
- Compose defaults the Flask service to `APP_ENV=production`; `.env.example` also sets
  production. MySQL settings and passwords remain environment-driven.

The connection factory uses `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, and
`MYSQL_PASSWORD`; connection, read, and write timeouts are applied. It uses PyMySQL only and
introduces no ORM.

## Compose, initialization, and data safety

- Flask and MySQL remain separate services on the existing private Compose network.
- Compose publishes only the Flask port. MySQL has no host `ports` mapping; `expose: 3306` is
  private service-to-service access.
- The existing `${MYSQL_DATA_PATH:-./mysql_data}:/var/lib/mysql` bind mount is preserved for
  local development or EC2 EBS.
- The sole initialization mount is `./database/init:/docker-entrypoint-initdb.d:ro`.
- Init SQL runs only for a new empty MySQL data directory. There is no migration of an existing
  single-table or other schema in this implementation. Existing data must not be deleted or
  reset to force initialization; schema migration needs a separately planned procedure.

## Image and AWS scope

S3 upload/presigned URL and Azure Blob upload/user-delegation SAS generation are supported. Azure uses `DefaultAzureCredential` when no connection string is configured. Backend selection is controlled by `STORAGE_BACKEND` (`s3` by default). No cloud infrastructure is created by the application.

## Verification record and evidence limits

### Previously performed Docker Desktop checks (owner-reported)

The project owner supplied evidence that these tests were previously performed locally with
Docker Desktop and the `./mysql_data` bind mount. They were not executed by the documentation
auditor:

1. `docker compose config --quiet` passed.
2. `docker compose build --progress=plain` completed.
3. `docker compose up -d` started both services, and both reached healthy status.
4. `/healthz/db` returned `{"status":"ok"}`.
5. A report was created through the application.
6. After `docker compose restart db`, the report and tracking code remained available.
7. After `docker compose stop db` followed by `docker compose start db`, MySQL returned to
   healthy status and the report remained available.
8. `docker compose ps` showed no host-published port 3306; only Flask was published.

These observations support the local Compose build/start, initial schema use, MySQL health,
creation and retrieval of a report, bind-mounted persistence across database restart, manual
database recovery, and host-port isolation. The persistence and recovery observations apply to
the local bind mount only; they do not verify EBS or AWS.

### Checks run in the code workspace

The repository test suite ran 11 tests with a SQL-aware fake connection. Coverage includes
category retrieval; report insert and generated tracking code; tracking-code lookup and missing
reports; status history and latest comment; SQL parameter binding; production configuration
failure; no demo fallback after connection failure; category retrieval failure returning 503;
rollback on report/history insert failures; and `resolved_at` set/clear behavior. Python
compilation, Flask test-client smoke checks, Compose config rendering with placeholder
environment values, and `git diff --check` also passed.

The fake-connection tests do not prove MySQL transaction behavior. The owner's Docker evidence
does not report an end-to-end admin status update/history test. AWS deployment, EC2 recovery,
EBS attachment and persistence, and S3 functionality have not been verified. S3 upload and
presigned URL generation are implemented but have not yet been verified on EC2.
