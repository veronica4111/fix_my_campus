# FixMyCampus

Campus maintenance reporting and tracking: students and staff submit reports and follow their
status; one maintenance admin reviews and updates them.

Stack: Flask (Jinja2 templates, vanilla JS/CSS), MySQL 8.4, Docker Compose. Deployed on one EC2
instance; MySQL data on EBS (`/data/mysql`); report images in S3 (backend integration pending).

## Status

| Area | State |
|---|---|
| Pages: reports list, submit form, report details, admin login, admin dashboard, admin review | Done (frontend) |
| Report data | Read-only synthetic demo data |
| Saving a report, changing a status, image upload to S3 | **Not implemented**; the UI shows an explicit "not saved" message. See `docs/API_CONTRACT.md` |
| Admin login (`ADMIN_PASSWORD`) | Works |
| Docker image, Compose stack, MySQL persistence | Written; see "Verified so far" below |

## Layout

```
app/            Flask app (routes.py, repository.py, db.py, demo_data.py, templates/, static/)
wsgi.py         gunicorn entry point
Dockerfile      python:3.12-slim, non-root user, gunicorn, health check
compose.yaml    app + db on a private network; only the web port is published
.env.example    variable placeholders (copy to .env)
docs/API_CONTRACT.md   what the backend must implement
```

## Run locally with Flask (Windows PowerShell)

Run these commands from the project directory. This starts Flask through the existing WSGI entry
point; do not open files under `app/templates/` directly in a browser.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m flask --app wsgi:app run --debug
```

Open http://127.0.0.1:5000/. The local app uses the included demo reports; report submissions and
status updates are not persisted. The database health check returns an error unless MySQL is
configured and reachable.

## Run locally with Docker Compose

```powershell
Copy-Item .env.example .env   # then edit every CHANGE_ME value
docker compose build
docker compose up -d
docker compose ps             # both services should become "healthy"
```

Open http://localhost:8080 (the `APP_PORT` value). Admin: http://localhost:8080/admin/login.

## Inspect, logs, connectivity

```bash
docker compose ps
docker compose logs -f app
docker compose logs -f db
curl -s localhost:8080/healthz        # {"status":"ok"}        app is up
curl -s localhost:8080/healthz/db     # {"status":"ok",...}    Flask reached MySQL over the Compose network
docker compose exec db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -e "SHOW DATABASES;"'
```

Confirm MySQL is not published to the host: `docker compose ps` must show no `3306->` mapping for
`db`, and `nc -zv localhost 3306` must fail.

## Stop, restart, persistence

```bash
docker compose stop && docker compose start     # restart, same containers
docker compose down                             # remove containers; data stays in MYSQL_DATA_PATH
docker compose up -d                            # recreate containers
```

Persistence check (once the backend can write): create a table or report, run
`docker compose down && docker compose up -d`, confirm it is still there, and confirm
`ls $MYSQL_DATA_PATH` contains the MySQL files. Do not use `down -v` expecting a wipe: data
lives in the bind-mounted directory, so delete that directory to reset.

## EC2 / EBS notes

The EBS volume is already mounted at `/data` by the storage team; this repo does not touch it.
On the instance, set in `.env`:

```
MYSQL_DATA_PATH=/data/mysql
APP_PORT=80
```

`/data/mysql` must exist and be owned by the MySQL container user (UID 999):
`sudo chown 999:999 /data/mysql` (run once; check with `ls -ldn /data/mysql`). Do not open port
3306 in the security group.

## Verified so far

Checked in a sandbox without a Docker daemon (2026-12-12):

- Flask routes exercised with the Flask test client: pages render, 404s, form validation errors,
  "not saved" messages for submit/status update, admin pages redirect to login when logged out,
  wrong/correct password, `/healthz` 200, `/healthz/db` 503 with no MySQL present.
- `gunicorn wsgi:app` starts and serves `/`, `/healthz` and static CSS.
- `docker compose config` validates and shows no published port on `db`.

**Not run:** `docker compose build`, `up`, the container health checks, Flask-to-MySQL
connectivity (`/healthz/db` returning 200), and MySQL persistence. These need a Docker daemon;
run them with the commands above and record the results.

## Secrets

`.env` is in `.gitignore` and `.dockerignore`. Never commit it. No AWS keys anywhere: the EC2
instance profile provides S3 credentials.
