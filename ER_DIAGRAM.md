# RoadSathi — ER diagram and relationships

The database contains exactly **12 main relational tables**. The diagram below shows the primary keys (PK), foreign keys (FK), and one-to-many relationships. `Accident_Stats` is an independent official reference table; it is not joined to individual road segments. The `Users` table also stores a unique username and a one-way password hash for simple role-based login; no extra authentication table is created.

```mermaid
erDiagram
    Users ||--o{ Complaints : submits
    Roads ||--o{ Road_Segments : contains
    Road_Segments ||--o{ Complaints : locates
    Categories ||--o{ Complaints : classifies
    Departments ||--o{ Assignments : receives
    Complaints ||--o{ Assignments : assigned_through
    Users ||--o{ Assignments : assigned_to
    Complaints ||--o{ Repairs : has_attempts
    Users ||--o{ Repairs : records
    Repairs ||--o{ Repair_Verification : checked_by_citizens
    Users ||--o{ Repair_Verification : verifies
    Complaints ||--o| Repeat_Damage_Tracking : new_repeat_report
    Repairs ||--o{ Repeat_Damage_Tracking : previous_repair
    Complaints ||--o{ Status_History : records_changes
    Users ||--o{ Status_History : changes_status

    Users {
        INTEGER user_id PK
        TEXT full_name
        TEXT email
        TEXT phone
        TEXT role
        TEXT username UK
        TEXT password_hash
    }
    Roads {
        INTEGER road_id PK
        TEXT road_name
        TEXT road_type
        TEXT city
        TEXT district
        TEXT state
    }
    Road_Segments {
        INTEGER segment_id PK
        INTEGER road_id FK
        TEXT segment_name
        INTEGER traffic_density
        INTEGER near_school_hospital
        REAL map_latitude
        REAL map_longitude
    }
    Accident_Stats {
        INTEGER stat_id PK
        TEXT state_ut
        INTEGER report_year
        INTEGER number_of_accidents
        INTEGER number_of_people_injured
        INTEGER number_of_people_killed
        TEXT source_url
    }
    Categories {
        INTEGER category_id PK
        TEXT category_name
        INTEGER default_severity
    }
    Departments {
        INTEGER department_id PK
        TEXT department_name
        TEXT jurisdiction
        TEXT contact_email
    }
    Complaints {
        INTEGER complaint_id PK
        INTEGER user_id FK
        INTEGER segment_id FK
        INTEGER category_id FK
        INTEGER risk_score
        TEXT priority
        TEXT status
        INTEGER is_historical
    }
    Assignments {
        INTEGER assignment_id PK
        INTEGER complaint_id FK
        INTEGER department_id FK
        INTEGER assigned_to_user_id FK
        INTEGER is_active
    }
    Repairs {
        INTEGER repair_id PK
        INTEGER complaint_id FK
        TEXT repair_date
        TEXT after_photo
        INTEGER created_by FK
    }
    Repair_Verification {
        INTEGER verification_id PK
        INTEGER repair_id FK
        INTEGER verified_by FK
        TEXT verification_date
        TEXT verification_status
    }
    Repeat_Damage_Tracking {
        INTEGER repeat_id PK
        INTEGER new_complaint_id FK
        INTEGER previous_repair_id FK
        TEXT detected_on
    }
    Status_History {
        INTEGER history_id PK
        INTEGER complaint_id FK
        INTEGER changed_by FK
        TEXT old_status
        TEXT new_status
        TEXT changed_at
    }
```

## Relationship notes

- One citizen can submit many complaints. Historical BBMP records have no known RoadSathi user, so their `user_id` is `NULL`.
- One road contains many segments; each segment belongs to one road.
- A segment and category can each be linked to many complaints.
- A complaint can have multiple department assignment records and multiple repair attempts.
- Every repair can have verification records. A rejected verification applies to that repair attempt; a later repair is a new row in `Repairs`.
- A repeat record points from a new complaint to one earlier verified repair. `new_complaint_id` is unique, so a new complaint cannot create duplicate repeat links.
- `Status_History` preserves transitions; it does not replace the current status in `Complaints`.
- `Accident_Stats` stores state/UT and India-wide statistics only. It has no road-segment foreign key by design.

## Normalization in simple words

1. **Primary key:** a column that uniquely identifies one row, such as `user_id` in `Users`.
2. **Foreign key:** a column that points to a row in another table, such as `Complaints.user_id` pointing to `Users.user_id`.
3. **Separate tables:** road names, people, categories, repairs and departments are different facts, so they are stored separately instead of repeating the same text on every complaint.
4. **Less repetition:** a department name is stored once in `Departments`; an assignment stores its `department_id`. If the contact details change, one department row is updated.
5. **Operational history:** repairs, verifications, assignments and status changes each have their own rows, so earlier attempts are not overwritten.

This is a beginner-friendly relational design. The project uses primary keys, foreign keys, `NOT NULL`, `UNIQUE`, `CHECK` constraints and indexes; it does not use an ORM.

## Login and role permissions

- **Citizen:** creates complaints and verifies repairs reported by another citizen. The original complainant cannot verify their own repair.
- **Officer:** starts work and records after-repair photos only for complaints assigned to that Officer's account.
- **Admin:** creates user accounts, adds departments and assigns complaints to departments and Officers.

The four local demonstration accounts are `aditya` / `aditya123`, `adi` / `adi123`, `officer` / `officer123`, and `admin` / `admin123`. Passwords are stored as hashes. These are classroom demonstration credentials and should be changed before deployment beyond localhost.
