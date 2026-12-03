# RoadSathi login guide

Run `python app.py`, then open `http://127.0.0.1:5000`.

## Starter accounts

| Role | Username | Password | Email |
|---|---|---|---|
| Citizen A | `aditya` | `aditya123` | `aditya@roadsathi.local` |
| Citizen B | `adi` | `adi123` | `adi@roadsathi.local` |
| Officer | `officer` | `officer123` | `officer@roadsathi.local` |
| Admin | `admin` | `admin123` | `admin@roadsathi.local` |

These are classroom demo identities. Their email addresses are local placeholders and do not receive mail. Passwords are stored as one-way hashes.

## Role actions

- **Citizen:** submit a pothole report with a before-photo and location; verify or reject another citizen's repair. A citizen cannot verify their own report.
- **Officer:** start work and submit an after-repair photo only for complaints assigned to that Officer account.
- **Admin:** create additional accounts, add departments, and assign a complaint to a department and a specific Officer.

Use **Sign out** in the dashboard header to switch roles during the demonstration. A recommended demonstration is `aditya` → `admin` → `officer` → `adi`.

The login feature is intended for a local educational demonstration, not production deployment. Change the default passwords and set `ROADSAATHI_SECRET_KEY` before any use beyond localhost.
