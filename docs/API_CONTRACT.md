# Backend contract (not implemented yet)

The frontend reads and writes reports only through `app/repository.py`. Today it
ships a read-only `DemoRepository` (synthetic data). The backend owner replaces it
with a MySQL-backed class exposing the same four methods and returns it from
`get_repository()`. Nothing below exists as a working backend yet.

## Repository methods

| Method | Used by | Status |
|---|---|---|
| `list_reports() -> list[dict]` | `/`, `/admin` | Demo data only |
| `get_report(id) -> dict or None` | `/reports/<id>`, `/admin/reports/<id>` | Demo data only |
| `create_report(data, image) -> dict` | `POST /reports/new` | **Not implemented** (raises `RepositoryNotImplemented`) |
| `update_status(id, status, admin_update) -> dict` | `POST /admin/reports/<id>` | **Not implemented** (raises `RepositoryNotImplemented`) |

Report dict fields the templates expect:

```
id (int), title, description, category, building, room,
status ("Pending" | "In Progress" | "Resolved"),
admin_update (str or None), image_url (str or None, presigned S3 URL),
created_at (datetime), updated_at (datetime)
```

Allowed categories: Electricity, Furniture, Air Conditioning, Cleaning, Other.

## Suggested MySQL table

```sql
CREATE TABLE reports (
  id INT AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(120) NOT NULL,
  description TEXT NOT NULL,
  category ENUM('Electricity','Furniture','Air Conditioning','Cleaning','Other') NOT NULL,
  building VARCHAR(60) NOT NULL,
  room VARCHAR(60) NOT NULL,
  status ENUM('Pending','In Progress','Resolved') NOT NULL DEFAULT 'Pending',
  admin_update VARCHAR(300) NULL,
  image_key VARCHAR(255) NULL,          -- S3 object key, not a URL
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);
```

## S3 integration (backend work, not done here)

- Bucket is private and versioned (prepared by the storage team). Do not create another.
- `create_report`: if an image is supplied, upload it with `boto3` using the EC2 instance
  profile (no access keys), store only the object key, and keep `image_key` in MySQL.
- `get_report` / `list_reports`: turn `image_key` into a short-lived presigned GET URL and
  return it as `image_url`.
- Needs `boto3` in `requirements.txt` and `S3_BUCKET` / `AWS_REGION` in `.env` (placeholders
  are commented in `.env.example`).
- Server-side image validation (type, size) is still required; the 5 MB cap and
  JPG/PNG/WebP check in `routes.py` are a starting point.

## Already working in Flask (small, flagged for approval)

- `GET /healthz`: liveness (used by the Docker health check).
- `GET /healthz/db`: runs `SELECT 1` against MySQL using the Compose environment.
- `POST /admin/login`: compares the password with `ADMIN_PASSWORD` (constant-time) and sets a
  signed session cookie. No hashing or user accounts, per the proposal.
- Admin routes redirect to login unless that session flag is set, so only the admin can reach the
  status form. Once `update_status` is implemented, that is the only code path that changes status.

## Optional JSON API (not required by the current UI)

If the team prefers a JSON API for later, suggested shapes:

- `GET /api/reports` -> `200 [ {report} ]`
- `GET /api/reports/<id>` -> `200 {report}` or `404`
- `POST /api/reports` (multipart: title, description, category, building, room, image?) -> `201 {report}` or `400 {error}`
- `PATCH /api/reports/<id>/status` (admin only; JSON `{status, admin_update}`) -> `200 {report}`, `400`, `401`
