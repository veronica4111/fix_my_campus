```mermaid
erDiagram
    categories ||--o{ reports : "classifies"
    reports ||--o{ report_updates : "has history"

    categories {
        TINYINT_UNSIGNED id PK
        VARCHAR_40 name UK "Electricity, Furniture, ..."
        TINYINT_UNSIGNED sort_order
    }

    reports {
        INT_UNSIGNED id PK
        VARCHAR_120 title
        TEXT description
        TINYINT_UNSIGNED category_id FK
        VARCHAR_60 building
        VARCHAR_60 room
        ENUM status "Pending | In Progress | Resolved"
        VARCHAR_255 image_key "S3 object key, nullable"
        DATETIME created_at
        DATETIME updated_at
        DATETIME resolved_at "nullable"
    }

    report_updates {
        INT_UNSIGNED id PK
        INT_UNSIGNED report_id FK
        ENUM status "Pending | In Progress | Resolved"
        VARCHAR_300 comment "nullable"
        DATETIME created_at
    }
```