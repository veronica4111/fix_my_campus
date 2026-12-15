# FixMyCampus entity relationship diagram

This diagram matches the schema in [`001_create_report_schema.sql`](../database/init/001_create_report_schema.sql).
The internal report ID is used for database relationships and authenticated admin review. Public
detail links use the separate unique, randomly generated `tracking_code`.

```mermaid
erDiagram
    categories ||--o{ reports : classifies
    reports ||--o{ report_updates : records

    categories {
        INT id PK
        VARCHAR name UK "60 characters"
    }

    reports {
        INT id PK
        VARCHAR tracking_code UK "32 characters"
        VARCHAR title "120 characters"
        TEXT description
        INT category_id FK
        VARCHAR building "60 characters"
        VARCHAR room "60 characters"
        ENUM status "Pending | In Progress | Resolved"
        VARCHAR image_key "255 characters, nullable"
        DATETIME created_at
        DATETIME updated_at
        DATETIME resolved_at "nullable"
    }

    report_updates {
        INT id PK
        INT report_id FK
        ENUM status
        VARCHAR admin_comment "300 characters, nullable"
        DATETIME created_at
    }
```

## Relationship and behavior notes

- A category can classify zero or more reports; every report references one category.
- A report can have zero or more history rows. Creation inserts an initial Pending history row.
- Every admin status change appends a history row with the new status and optional comment; it
  does not replace earlier history.
- Current report status is held in `reports.status`. `reports.updated_at` is automatically
  refreshed on update. `resolved_at` is set on resolution and cleared when reopened.
- The report category foreign key and report-history foreign key are indexed. Supporting indexes
  also cover category lookups, default `(created_at, id)` newest-first ordering, status ordering,
  and `(report_id, created_at, id)` history ordering.
- The five initial category rows are Electricity, Furniture, Air Conditioning, Cleaning, and
  Other. Categories are rows rather than an ENUM so more can be added without a schema change.
- No users table is present; the existing admin password/session mechanism remains outside this
  data model.
