# RoadSathi

**Road damage reporting, repair verification and maintenance management : DBMS mini-project**

RoadSathi uses a relational SQLite database to keep road reports, department assignments, repair attempts, independent citizen verifications and complaint status history. Its special feature is a simple SQL check for pothole damage that returns after a previously verified repair.

## 1. Problem statement and objectives

Road damage may be reported and repaired more than once at the same location. A record of the original report alone does not show whether the repair was successful or whether the damage returned. RoadSathi keeps these events as related database records so the history can be checked.

The project demonstrates:

- Primary keys, foreign keys, one-to-many relationships and normalization.
- SQL `CREATE`, `INSERT`, `SELECT`, `UPDATE`, `DELETE`, `JOIN`, `LEFT JOIN`, `GROUP BY`, `COUNT`, `AVG`, `CASE` and subqueries.
- A fixed rule-based risk score and a separate road-health indicator.
- Citizen pothole reporting with a photo taken on a phone or selected from a device.
- Location capture using phone GPS or a map pin, with road and area details.
- Officer repair updates with an after-photo and independent citizen verification.
- A separate CSV export that refreshes whenever a report or its workflow status changes.
- Dashboard calculations for average risk, priority, verified share, repair time and report breakdowns.
- Repeat-damage detection from an earlier verified repair within 180 days.

## 2. Technologies

| Part | Technology |
|---|---|
| Backend | Python, Flask |
| Database | SQLite using Python `sqlite3` |
| Frontend | HTML, CSS, vanilla JavaScript |
| Map | Leaflet and OpenStreetMap tiles |

There is no ORM, JavaScript framework, separate database server, AI API or machine-learning model. SQLite is the main system of record.

## 3. Run the application

Requirements: Python 3.9 or later and internet access for installing Flask. The map tiles also need internet access; the local schematic fallback works without them.

```bash
# 1. Open a terminal in the RoadSathi folder
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

# 2. Install the one application dependency
pip install -r requirements.txt

# 3. Start RoadSathi
python app.py
```

Open `http://127.0.0.1:5000` in a browser. The application creates the upload folder, creates the 12 tables, loads source-backed reference rows when needed, adds the login columns to `Users`, creates the four starter demo accounts once, and creates `data/road_reports_live.csv`. A prepared `road_sathi.db` is also included. Run `python verify_database.py` after this first startup to check the table structure and starter accounts.

### Starter demo logins

Use these accounts after the first run. Their email addresses are local placeholders and do not send email.

| Role | Username | Password | Email |
|---|---|---|---|
| Citizen A | `aditya` | `aditya123` | `aditya@roadsathi.local` |
| Citizen B | `adi` | `adi123` | `adi@roadsathi.local` |
| Officer | `officer` | `officer123` | `officer@roadsathi.local` |
| Admin | `admin` | `admin123` | `admin@roadsathi.local` |

Passwords are stored as one-way hashes in `Users.password_hash`. The `Users` table gains `username` and `password_hash`; no additional table is created. On an older database, the startup migration adds these fields. If the database contains older user rows without login fields, startup gives those legacy rows a username based on their email and a temporary password of `ChangeMe123!`; use a newly created Admin-managed account for new demonstrations. The four starter accounts above are created only if their usernames do not already exist.

### What each role can do

- **Citizen:** submit a pothole report with a before-photo and location, see complaint progress, and verify or reject another citizen's repair. A citizen cannot verify their own report.
- **Officer:** view complaints and start work or submit an after-repair photo only for complaints assigned to that officer's account.
- **Admin:** create additional user accounts, add departments, and assign submitted complaints to a department and a specific Officer.

Use **Sign out** in the header to switch accounts during the demonstration. The dashboard and complaint register remain database-backed; actions are enabled based on the signed-in account.

For phone GPS access, open the app on the phone using a secure connection (HTTPS) or use `localhost` on the same device. The browser will ask permission before sharing location. The small location map can also be clicked to place a pin; latitude and longitude can be entered manually if map tiles or GPS are unavailable.

To rebuild the database from scratch, stop the application, delete `road_sathi.db`, and run `python app.py` again. `schema.sql` and `seed.sql` recreate it.

## 4. Data included — and data deliberately not invented

The database includes historical BBMP Fix My Street pothole references, relevant actual BBMP road-centreline segments and official MoRTH 2024 accident statistics. The supplied ward CSV is retained as an audit source because it is an aggregate of the same 2022 collection as the KML, not a second set of reports.

The imported BBMP points are historical 2022 references, not active complaints. Only records tagged as potholes or whose otherwise untyped description clearly identifies a pothole are imported. Road-cutting and other unclassified records are excluded. A road segment is linked only if its actual centreline is within 20 metres of the source point; unmatched points keep their exact coordinates and have no segment link.

`Users` begins with four clearly labelled local demonstration accounts requested for the project. `Departments`, `Assignments`, `Repairs`, `Repair_Verification`, `Repeat_Damage_Tracking` and `Status_History` contain no fabricated operational history. Departments must be entered from verified information. Historical source status is preserved separately and does not become a current RoadSathi status. Historical severity, traffic, sensitive-place proximity, previous-accident inputs, risk score and priority remain NULL when the source did not supply them. No historic report is presented as a citizen-verified repair.

See [`DATA_SOURCES.md`](DATA_SOURCES.md) for source URLs, reporting periods, imported fields and limitations.

## 5. Main feature: report a pothole and update it after repair

1. Sign in as a Citizen (for example, `aditya` or `adi`). The complaint reporter is taken from the signed-in account; the form does not let a user select somebody else's identity.
2. Open **Report road damage** and choose a damage category.
3. On a phone, the photo field can open the rear camera; on desktop, choose a JPG, PNG or WEBP image. The page shows a preview before submission.
4. Choose a mapped road segment, or choose **Enter a new road location**. Use **Use my current location** or click the small map to set the pin. Enter the road/landmark, city, district and state so the report has a readable place name.
5. Complete the safety fields. The page previews the risk score, and the Flask backend calculates it again before saving.
6. Submit the report. The before-photo is stored in `uploads/`, the coordinates and complaint details are written to SQLite, the map and complaint list show the new record, and `data/road_reports_live.csv` is refreshed.
7. Sign out and sign in as `admin`. The Admin adds a verified department (if one is not already present) and assigns the report to that department and an Officer account.
8. Sign out and sign in as the assigned Officer (`officer`). The Officer starts work, uploads an after-repair photo and selects **Update as fixed**.
9. Sign out and sign in as the other Citizen. That Citizen checks the repair. **Looks repaired** changes the complaint to `Verified`; **Needs more work** returns it to `In Progress`, where the assigned Officer can add another repair photo.

The CSV export is also available from **Download updated live reports CSV** on the dashboard. It contains only real reports entered through this application—not the historical BBMP reference points. It includes the current status, report and repair photo paths, coordinates, risk and repeat-damage flag. The CSV is regenerated after report submission, assignment, start-work, repair and verification actions. SQLite remains the system of record; the CSV is a convenient separate file for opening in Excel or sharing as a report.

The dashboard also calculates average risk score, high-priority count, verified share, average verified repair time, live reports by status/category/priority, and historical BBMP reports by ward. These values are queried from SQLite when the page loads; they are not hardcoded.

## 6. Database tables — exactly 12

| Table | Purpose |
|---|---|
| `Users` | Four local demo logins plus any additional accounts created by the Admin; passwords are stored as hashes |
| `Roads` | Actual imported or user-entered road names |
| `Road_Segments` | Road sections, map coordinates and assessed factors |
| `Accident_Stats` | Official state/UT and national accident statistics |
| `Categories` | Pothole, waterlogging, broken road edge and open manhole |
| `Departments` | Department names and jurisdiction entered by the user |
| `Complaints` | Historical BBMP reference reports and new citizen complaints |
| `Assignments` | Department and officer assignment history |
| `Repairs` | Each repair attempt and its after-photo |
| `Repair_Verification` | Independent citizen decision for a repair attempt |
| `Repeat_Damage_Tracking` | New complaint linked to a previous verified repair |
| `Status_History` | Each important complaint status transition |

### Primary keys and foreign keys

A **primary key (PK)** uniquely identifies a row. For example, `Complaints.complaint_id` identifies one complaint.

A **foreign key (FK)** points to a row in another table. For example, `Complaints.user_id` refers to `Users.user_id`. SQLite foreign-key enforcement is enabled on every application connection.

### Normalization

Related facts are stored in separate tables. A road name is stored in `Roads`, and a complaint refers to its segment through `segment_id`. Department contact data is stored once in `Departments`, and `Assignments` stores its department ID. Repairs and verifications are separate rows, so a rejected attempt is not overwritten by a later repair. This reduces repeated values and update errors.

The complete Mermaid ER diagram is in [`ER_DIAGRAM.md`](ER_DIAGRAM.md).

## 7. Complaint risk score

RoadSathi calculates the score when a live complaint is saved:

\[
R = (S \times 12) + (T \times 5) + P + A
\]

- `S`: damage severity from 1 to 5.
- `T`: assessed traffic density from 1 to 5.
- `P`: 10 when near a school or hospital; otherwise 0.
- `A`: 15 when a previous accident is reported; otherwise 0.
- Maximum score: 100.

| Score | Priority |
|---:|---|
| 0–49 | Low |
| 50–74 | Medium |
| 75–100 | High |

The Python function is `calculate_risk_score()` in `app.py`. Query 12 in `queries.sql` shows the same calculation in SQL. If a required factor is unknown, the application asks for an assessment rather than filling a made-up value. The previous-accident answer is a user-provided report, not a segment-level figure from MoRTH.

## 8. Repair and verification workflow

1. A citizen submits a complaint with a required before-repair photo.
2. An administrator can assign it to a department and officer. If no department is selected at submission, the complaint remains `Submitted` until assigned.
3. The assigned officer moves the complaint from `Assigned` to `In Progress`.
4. The assigned Officer records a repair with a required after-repair photo. Status becomes `Awaiting Verification`.
5. A different registered citizen chooses **Looks repaired** or **Needs more work**.
6. If accepted, the verification is `Verified` and the complaint status becomes `Verified`.
7. If rejected, the verification result is `Rejected` and the complaint status returns to `In Progress`. A new repair attempt can then be recorded; the previous repair and verification remain stored.

The Flask backend derives the actor from the signed-in session, checks the actor's role and rejects self-verification. The frontend is not the only protection. Citizens can submit and verify other citizens' repairs; Officers can only start and repair complaints assigned to their own account; Admins can create accounts, add departments and assign complaints. All dashboard actions are restricted by the backend, not merely hidden in the page.

## 9. Repeat-damage detection

When a new complaint is submitted, RoadSathi searches for a previous repair with all of these conditions:

- Same `segment_id` and `category_id`.
- Previous repair has a `Verified` record in `Repair_Verification`.
- Original complaint status is `Verified`.
- Previous repair date is within the 180 days before the new report date.
- Previous repair and verification both predate the new report.

The comparison uses the **actual `Repairs.repair_date`**, not the older complaint's date. If a match exists, one row is inserted into `Repeat_Damage_Tracking`. A unique constraint on `new_complaint_id` prevents duplicate repeat links.

Historical BBMP points do not qualify because they have no RoadSathi verified-repair records.

## 10. Road health score

For each segment with live complaint records:

\[
H = 100 - 6U - 5S - 10R - 1.5D
\]

- `U`: unresolved live complaints.
- `S`: serious unresolved complaints (severity 4 or 5).
- `R`: repeat-damage reports linked to that segment.
- `D`: average days from complaint submission to its successfully verified repair, using the repair date.

The result is capped between 0 and 100. Verified complaints are resolved; `Awaiting Verification` is unresolved. If there is no verified repair time, `D = 0` and the page explicitly says no verified repair time is available. This is a project-defined indicator, not an engineering standard.

## 11. Map

The map reads report coordinates from SQLite and automatically zooms to the locations returned by the current filters. The supplied historical points are in Bengaluru, so the first view opens around Bengaluru rather than showing the whole country with the reports reduced to a tiny cluster. A new complaint can use a mapped BBMP segment or a user-entered road name, location and coordinates elsewhere in India. Clicking a point displays its category, risk, priority, status, road-health score and repeat-damage flag. The filters select priority and workflow status.

Live reports use red (High), orange (Medium) and green (Low) markers. Historical or unscored source reports use grey because their risk score is unknown. Clicking a mapped point can preselect its segment in the report form.

Leaflet uses OpenStreetMap's public tile service with attribution. The project does not bulk-download tiles. If Leaflet or the map tiles are unavailable, a local schematic plots the stored report coordinates; it is not presented as a street map.

## 12. Department performance

The department table calculates pending, verified and recurring assigned complaints, average verified repair time, and verified percentage:

\[
\text{Verified Percentage} =
\frac{\text{Verified Assigned Complaints}}{\text{Total Assigned Complaints}} \times 100
\]

`COUNT(DISTINCT complaint_id)` is used where joins could otherwise count the same complaint more than once. Values come from SQLite; no department performance data is hardcoded.

## 13. Project files

| File | Purpose |
|---|---|
| `app.py` | Flask routes, login/session handling, role checks, database connection, risk and repeat-damage logic |
| `road_sathi.db` | Prepared SQLite database |
| `schema.sql` | Creates exactly 12 relational tables and indexes |
| `seed.sql` | Source-backed BBMP, road and MoRTH reference data; no fake operational records |
| `queries.sql` | 17 commented, explainable SQL queries |
| `verify_database.py` | Standard-library database integrity checker |
| `TEST_RESULTS.md` | What was tested and the execution-environment limitation |
| `templates/index.html` | Role-aware dashboard and forms |
| `templates/login.html` | Login page and local demo credentials |
| `LOGIN_GUIDE.md` | Starter logins and role-by-role demonstration guide |
| `static/style.css` | Responsive styling |
| `static/script.js` | Map, GPS pin, photo preview, risk preview and filters |
| `uploads/` | Actual submitted before/after photos |
| `data/road_reports_live.csv` | Automatically refreshed export of live application reports |
| `data/` | Compressed source KMLs, ward summary CSV and import audit |
| `ER_DIAGRAM.md` | 12-table ER diagram and beginner explanation |
| `DATA_SOURCES.md` | Source names, reporting periods, URLs and data limitations |
| `requirements.txt` | Flask dependency |

## 14. SQL practice file

Open `queries.sql` in DB Browser for SQLite. It contains 17 numbered examples covering complaint details, unresolved complaints, status/category counts, repeat repair joins, road health, department performance, repair-time averages, verification percentages, status history, high-priority reports, risk-score recalculation, MoRTH statistics, unmatched map points, assignments, the 180-day repeat check and a guarded `DELETE` example.

The two queries with named parameters use `:complaint_id` and `:new_complaint_id`; set these to a real ID before running those statements. The delete example requires `:department_id` and deletes only a department with no assignment rows.

## 15. Demonstration checklist

- [ ] Run `python app.py` and sign in as Citizen A (`aditya`).
- [ ] Submit a live pothole report with a genuine before-photo and location.
- [ ] Sign out; sign in as Admin (`admin`). Add a verified department and assign the complaint to Officer (`officer`).
- [ ] Sign out; sign in as Officer (`officer`). Start work and upload a genuine after-repair photo.
- [ ] Sign out; sign in as Citizen B (`adi`). Verify or reject the repair. Confirm Citizen A cannot verify their own complaint.
- [ ] If rejected, sign back in as Officer, add another repair attempt, then sign in as Citizen B to verify it.
- [ ] Confirm the final `Verified` status, `Repair_Verification` and `Status_History` rows, and updated `data/road_reports_live.csv`.
- [ ] Submit same-category damage for the same segment within 180 days of the verified repair; confirm the repeat link.
- [ ] Run `python verify_database.py` or run `PRAGMA integrity_check;` and `PRAGMA foreign_key_check;` in SQLite.

The included database has historical/reference records and the four starter login accounts. Assignments, repairs, verifications, repeat-damage links and status history start empty. Use the demo accounts for role testing and actual photographs for your demonstration.

## 16. Limitations

This is a local educational prototype, not a production grievance portal. It uses simple Flask sessions and role-based access for a classroom demonstration; it does not include password reset, email verification, account lockout, CSRF protection or a production deployment setup. The four starter passwords are intentionally simple and must be changed before any deployment beyond localhost. Set a strong `ROADSAATHI_SECRET_KEY` environment variable outside the classroom demo. Imported BBMP data is from 2022 and may no longer reflect current road conditions. The supplied sources do not contain reliable traffic-density, school/hospital proximity, live citizen, repair or independent verification records. Project Sadak data is not imported because no export file was supplied. See [`DATA_SOURCES.md`](DATA_SOURCES.md).
