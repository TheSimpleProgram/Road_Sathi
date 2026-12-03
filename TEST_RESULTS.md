# RoadSathi — implementation and test notes

**Test preparation date:** 2 December 2026

## Checks completed

- Python syntax compilation passed for `app.py`.
- JavaScript syntax validation passed for `static/script.js` using `node --check`.
- Jinja2 template compilation and rendering passed with the database-backed dashboard context.
- All 17 statements in `queries.sql` were executed against the seeded SQLite database with test parameter values.
- A fresh SQLite database was created from `schema.sql` and `seed.sql` during the workflow test.
- The database contains exactly 12 main tables; `PRAGMA integrity_check` returned `ok`; `PRAGMA foreign_key_check` returned no rows.
- Earlier photo/GPS workflow checks covered complaint creation, risk score and priority, department assignment, officer start-work transition, repair attempts, self-verification rejection, rejected verification, second repair attempt, accepted verification, status history, and repeat-damage insertion.
- The repeat-damage edge case was tested by making the earlier complaint date older than 180 days while keeping its verified repair date recent. The repeat was correctly found using the repair date.
- Map-data API logic and priority/status filters were exercised, and the dashboard template rendered against SQLite query results.

## Important environment limitation

Flask was not installed in the supplied execution environment, and package installation could not reach the package index because network access was unavailable. Therefore a live Flask HTTP server and real browser form submissions were **not** run in this environment. The actual application route functions and database operations were tested with a small temporary Flask/Werkzeug compatibility shim; that shim is not included in the project. Install the listed dependency with `pip install -r requirements.txt`, then run `python app.py` to perform the live browser demonstration on your computer.

Workflow-test participants and image-byte fixtures were used only in temporary test databases. The distributed database has no test complaints, repair records, or test photos. The four requested starter demo login accounts are intentionally added at first application startup and are documented separately.

## Map and interface follow-up

- Corrected the initial map extent: it now fits the returned SQLite report coordinates rather than remaining zoomed out to India.
- Historical BBMP reports are concentrated in Bengaluru; the first map view therefore opens around their actual geographic bounds.
- Map filters re-fit the view to the records they return. A clear message appears when no locations match the selected filters.
- If Leaflet or OpenStreetMap tiles cannot load, the local coordinate schematic remains available.
- Simplified the dashboard wording and adjusted typography for a more approachable, readable interface.



## Photo, location and CSV export enhancements (2 December 2026)

- Added mobile camera capture hints (`capture="environment"`) for before and after photos, with image-type and 5 MB client-side checks and local photo previews. Server-side format and size checks remain authoritative.
- Added browser geolocation and click-to-pin location selection for new road reports. The selected coordinates are saved to the user-created road segment and complaint. The user still supplies readable road/landmark and city/district/state labels; the application does not invent reverse-geocoded addresses.
- Added a live risk-score preview on the form. Flask recalculates the same formula on submission.
- Added an automatically refreshed `data/road_reports_live.csv` export and download route. It is rebuilt from live SQLite complaint, road, repair, verification and repeat-damage rows after report submission, assignment, start-work, repair and verification. It is a snapshot for convenience; SQLite remains authoritative.
- Added dashboard calculations for average risk, high-priority count, verified share, average verified repair time and SQL-derived breakdowns by status, category, priority and historical ward.
- Ran a direct route-function workflow test using a temporary Flask/Werkzeug compatibility shim because Flask is not installed in this build environment. The test created a report with a photo and GPS coordinates, checked risk score and CSV creation, assigned it, started work, recorded a repair, rejected verification, saved a second repair, accepted verification, and confirmed that the CSV reflected the latest `Verified` status and after-photo path. All assertions passed.
- `python -m py_compile app.py verify_database.py`, `node --check static/script.js`, Jinja2 template parsing, dashboard SQL queries, CSV export SQL, SQLite `PRAGMA integrity_check`, foreign-key check and exactly-12-table check passed.

## Remaining environment limitation

A live browser test of the GPS permission prompt, phone-camera chooser, Leaflet pin-map rendering and real Flask HTTP server could not be performed here. Flask installation was blocked because package-index networking was unavailable. The app's route functions and database writes were exercised directly with test-only shims; those shims are not included in the project. Verify these browser interactions on the target device after `pip install -r requirements.txt` and `python app.py`. GPS access generally requires HTTPS or localhost and explicit browser permission.


## Role-based login feature (2 December 2026)

Implemented in the latest login-enabled package:

- Added `username` and `password_hash` columns to the existing `Users` table. The database still has exactly 12 main tables.
- Added an idempotent first-run migration and creation of four requested classroom demo accounts: `aditya` (Citizen), `adi` (Citizen), `officer` (Officer) and `admin` (Admin). Passwords are stored as Werkzeug one-way hashes, not plaintext.
- Added a login page, signed Flask session, sign-out action and request-level current-user loading.
- Restricted complaint submission to signed-in Citizens; the complaint creator is taken from the session rather than a selectable user dropdown.
- Restricted assignment and department/account management to Admin; assignment requires a specific Officer.
- Restricted start-work and after-photo repair updates to the Officer assigned to that complaint.
- Restricted verification to a signed-in Citizen, with the existing backend self-verification check retained.
- Updated the dashboard so each role sees the actions relevant to that role.
- Updated the README and ER diagram with credentials, permissions and the database change.

Static validation completed for Python syntax and both Jinja templates. A live Flask sign-in/browser test could not be completed in this build environment because Flask and Werkzeug are not installed and package installation has no network access. Before submission, install dependencies and test all four login accounts on the local machine using the steps in README.md.

The demo accounts are intentional starter identities requested for classroom role demonstrations. No sample complaint, repair, verification or department records are fabricated. The demo passwords are intentionally simple and must not be reused for real services.


### Role-based workflow execution details

A temporary test copy of the project database was used to run the full route-function flow through a minimal Flask/Werkzeug compatibility shim (the actual packages are not installed in this build environment). The test covered Aditya login, Citizen complaint submission with a before-photo, Admin department creation and assignment, Officer start-work and after-photo upload, rejection of self-verification by Aditya, and successful verification by Adi. The resulting CSV contained the final `Verified` status. The test also rendered the login and dashboard templates with Jinja2 for all four roles, checked that each role sees the appropriate dashboard controls, and confirmed exactly 12 tables, `integrity_check = ok`, and zero foreign-key violations. Temporary test data was not copied into the distributed database.

A second run removed the prepared database before application initialization, forcing the `schema.sql` + `seed.sql` first-run path. It also created the four starter accounts automatically and passed the same complete role-based workflow and SQLite integrity assertions. This checks both upgrading the supplied database and initializing a fresh database.
