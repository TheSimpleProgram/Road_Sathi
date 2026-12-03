"""RoadSathi: a small Flask + SQLite road damage and repair workflow demo."""
from contextlib import closing
from datetime import date
from functools import wraps
from pathlib import Path
import os
import csv
import re
import sqlite3
from uuid import uuid4

from flask import Flask, flash, g, jsonify, redirect, render_template, request, session, url_for, send_from_directory, send_file
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "road_sathi.db"
UPLOAD_DIR = BASE_DIR / "uploads"
DATA_DIR = BASE_DIR / "data"
REPORTS_CSV = DATA_DIR / "road_reports_live.csv"
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
COMPLAINT_STATUSES = ("Submitted", "Assigned", "In Progress", "Awaiting Verification", "Verified")

app = Flask(__name__)
app.secret_key = os.environ.get("ROADSAATHI_SECRET_KEY", "local-road-sathi-demo-key")
app.config["UPLOAD_FOLDER"] = str(UPLOAD_DIR)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# These accounts are for the local college demonstration only. Change them before
# any deployment beyond localhost. Passwords are stored as Werkzeug hashes.
DEMO_ACCOUNTS = [
    ("Aditya", "aditya@roadsathi.local", "aditya", "aditya123", "Citizen"),
    ("Adi", "adi@roadsathi.local", "adi", "adi123", "Citizen"),
    ("Road Officer", "officer@roadsathi.local", "officer", "officer123", "Officer"),
    ("Road Admin", "admin@roadsathi.local", "admin", "admin123", "Admin"),
]


def get_db():
    """Open SQLite and explicitly enable foreign-key enforcement."""
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA busy_timeout = 3000")
    return db


def ensure_login_columns(db):
    """Add login fields to Users without adding a thirteenth table."""
    columns = {row[1] for row in db.execute("PRAGMA table_info(Users)").fetchall()}
    if "username" not in columns:
        db.execute("ALTER TABLE Users ADD COLUMN username TEXT")
    if "password_hash" not in columns:
        db.execute("ALTER TABLE Users ADD COLUMN password_hash TEXT")
    has_username_unique_index = False
    for index_row in db.execute("PRAGMA index_list('Users')").fetchall():
        if index_row["unique"]:
            index_name = index_row["name"].replace('"', '""')
            indexed_columns = [row[2] for row in db.execute(f'PRAGMA index_info("{index_name}")').fetchall()]
            if indexed_columns == ["username"]:
                has_username_unique_index = True
                break
    if not has_username_unique_index:
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username ON Users(username) WHERE username IS NOT NULL")

    # Existing accounts from an older local copy remain usable with a temporary
    # password. New installations have no old users, so this migration is a no-op.
    old_users = db.execute(
        "SELECT user_id, email, username, password_hash FROM Users WHERE username IS NULL OR password_hash IS NULL"
    ).fetchall()
    for row in old_users:
        if row["username"] is None:
            base_name = re.sub(r"[^a-z0-9_]", "", (row["email"].split("@")[0] or "user").lower()) or f"user{row['user_id']}"
            candidate = base_name
            suffix = 1
            while db.execute("SELECT 1 FROM Users WHERE username = ?", (candidate,)).fetchone():
                candidate = f"{base_name}{suffix}"
                suffix += 1
            db.execute("UPDATE Users SET username = ? WHERE user_id = ?", (candidate, row["user_id"]))
        if row["password_hash"] is None:
            db.execute(
                "UPDATE Users SET password_hash = ? WHERE user_id = ?",
                (generate_password_hash("ChangeMe123!"), row["user_id"]),
            )


def create_demo_accounts(db):
    """Create the four requested starter accounts once, without duplicating them."""
    for full_name, email, username, password, role in DEMO_ACCOUNTS:
        exists = db.execute("SELECT user_id FROM Users WHERE username = ?", (username,)).fetchone()
        if not exists:
            db.execute(
                """INSERT INTO Users (full_name, email, role, username, password_hash)
                   VALUES (?, ?, ?, ?, ?)""",
                (full_name, email, role, username, generate_password_hash(password)),
            )


def initialise_database():
    """Create the 12-table schema, source data and starter demo accounts."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with closing(get_db()) as db:
        db.executescript((BASE_DIR / "schema.sql").read_text(encoding="utf-8"))
        category_count = db.execute("SELECT COUNT(*) FROM Categories").fetchone()[0]
        if category_count == 0:
            db.executescript((BASE_DIR / "seed.sql").read_text(encoding="utf-8"))
        ensure_login_columns(db)
        create_demo_accounts(db)
        db.commit()
    sync_reports_csv()


def login_required(view):
    """Require a valid signed-in user for application pages and data actions."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if getattr(g, "current_user", None) is None:
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def roles_required(*allowed_roles):
    """Restrict an action to one or more account roles."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = getattr(g, "current_user", None)
            if user is None:
                flash("Please sign in to continue.", "error")
                return redirect(url_for("login"))
            if user["role"] not in allowed_roles:
                flash("Your account does not have permission to perform that action.", "error")
                return redirect(url_for("index"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


@app.before_request
def load_logged_in_user():
    """Load the signed-in account for this request from the Users table."""
    g.current_user = None
    user_id = session.get("user_id")
    if user_id is not None:
        with closing(get_db()) as db:
            row = db.execute(
                "SELECT user_id, full_name, email, role, username FROM Users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if row:
            g.current_user = row
        else:
            session.clear()


def calculate_risk_score(severity, traffic_density, near_sensitive_place, previous_accident):
    """Apply the fixed project formula. This is not AI or a predictive model."""
    values = (severity, traffic_density, near_sensitive_place, previous_accident)
    if any(value is None for value in values):
        raise ValueError("Risk inputs are incomplete. Please assess the road segment first.")
    score = (int(severity) * 12) + (int(traffic_density) * 5)
    score += 10 if int(near_sensitive_place) == 1 else 0
    score += 15 if int(previous_accident) == 1 else 0
    return min(100, score)


def get_priority(score):
    """Convert a risk score into the specified priority band."""
    if score >= 75:
        return "High"
    if score >= 50:
        return "Medium"
    return "Low"


def add_status_history(db, complaint_id, changed_by, old_status, new_status, remarks):
    """Record a complaint status transition in the history table."""
    db.execute(
        """INSERT INTO Status_History
           (complaint_id, changed_by, old_status, new_status, remarks)
           VALUES (?, ?, ?, ?, ?)""",
        (complaint_id, changed_by, old_status, new_status, remarks),
    )


def get_repeat_repair(db, segment_id, category_id, new_report_date):
    """Find a previously verified repair dated within 180 days before this report."""
    if segment_id is None:
        return None
    return db.execute(
        """SELECT rp.repair_id, oldc.complaint_id, rp.repair_date,
                  oldc.date_reported, rv.verification_date
           FROM Complaints AS oldc
           JOIN Repairs AS rp ON rp.complaint_id = oldc.complaint_id
           JOIN Repair_Verification AS rv ON rv.repair_id = rp.repair_id
           WHERE oldc.is_historical = 0
             AND oldc.segment_id = ?
             AND oldc.category_id = ?
             AND oldc.status = 'Verified'
             AND rv.verification_status = 'Verified'
             AND date(oldc.date_reported) < date(?)
             AND date(rp.repair_date) >= date(?, '-180 days')
             AND date(rp.repair_date) < date(?)
             AND date(rv.verification_date) < date(?)
           ORDER BY date(rp.repair_date) DESC, rp.repair_id DESC
           LIMIT 1""",
        (segment_id, category_id, new_report_date, new_report_date,
         new_report_date, new_report_date),
    ).fetchone()


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_photo(file_obj, label):
    """Save a real submitted photo with a generated safe name."""
    if not file_obj or not file_obj.filename:
        raise ValueError("Please attach the required photograph.")
    if not allowed_file(file_obj.filename):
        raise ValueError("Use a JPG, JPEG, PNG or WEBP photograph.")
    clean_name = secure_filename(file_obj.filename)
    extension = clean_name.rsplit(".", 1)[1].lower()
    file_name = f"{label}_{uuid4().hex}.{extension}"
    file_obj.save(UPLOAD_DIR / file_name)
    return f"uploads/{file_name}"


def remove_saved_file(relative_path):
    """Remove an upload if the database transaction that referenced it failed."""
    if not relative_path:
        return
    path = (BASE_DIR / relative_path).resolve()
    if path.parent == UPLOAD_DIR.resolve() and path.exists():
        path.unlink(missing_ok=True)


def sync_reports_csv():
    """Refresh a separate CSV snapshot of genuine RoadSathi reports from SQLite.

    This file is an export, not a second database: SQLite remains the source of truth.
    It is regenerated after report, assignment, repair and verification changes.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    columns = [
        "complaint_id", "date_reported", "reporter", "category", "description",
        "road_name", "segment_name", "city", "district", "state",
        "latitude", "longitude", "risk_score", "priority", "status",
        "before_photo", "latest_repair_id", "repair_date", "after_photo",
        "repair_notes", "verification_status", "verification_date", "is_repeat_damage",
        "previous_repair_id", "last_status_change"
    ]
    with closing(get_db()) as db:
        rows = db.execute(
            """SELECT c.complaint_id, c.date_reported, u.full_name AS reporter,
                      cat.category_name AS category, c.description,
                      r.road_name, s.segment_name, r.city, r.district, r.state,
                      COALESCE(c.map_latitude, s.map_latitude) AS latitude,
                      COALESCE(c.map_longitude, s.map_longitude) AS longitude,
                      c.risk_score, c.priority, c.status, c.before_photo,
                      rp.repair_id AS latest_repair_id, rp.repair_date, rp.after_photo,
                      rp.repair_notes, rv.verification_status, rv.verification_date,
                      CASE WHEN rt.repeat_id IS NULL THEN 'No' ELSE 'Yes' END AS is_repeat_damage,
                      rt.previous_repair_id,
                      (SELECT MAX(h.changed_at) FROM Status_History h
                       WHERE h.complaint_id = c.complaint_id) AS last_status_change
               FROM Complaints c
               LEFT JOIN Users u ON u.user_id = c.user_id
               JOIN Categories cat ON cat.category_id = c.category_id
               LEFT JOIN Road_Segments s ON s.segment_id = c.segment_id
               LEFT JOIN Roads r ON r.road_id = s.road_id
               LEFT JOIN Repairs rp ON rp.repair_id = (
                   SELECT MAX(r2.repair_id) FROM Repairs r2 WHERE r2.complaint_id = c.complaint_id
               )
               LEFT JOIN Repair_Verification rv ON rv.verification_id = (
                   SELECT MAX(v2.verification_id) FROM Repair_Verification v2
                   WHERE v2.repair_id = rp.repair_id
               )
               LEFT JOIN Repeat_Damage_Tracking rt ON rt.new_complaint_id = c.complaint_id
               WHERE c.is_historical = 0
               ORDER BY c.complaint_id"""
        ).fetchall()

    # Atomic replacement prevents readers from seeing a half-written export.
    temp_path = REPORTS_CSV.with_suffix(".csv.tmp")
    with temp_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row[key] for key in columns})
    os.replace(temp_path, REPORTS_CSV)
    return len(rows)


def parse_choice(form, name, label, allowed=None):
    raw = (form.get(name) or "").strip()
    if not raw:
        raise ValueError(f"Please choose {label}.")
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"Please choose a valid {label}.") from exc
    if allowed is not None and value not in allowed:
        raise ValueError(f"Please choose a valid {label}.")
    return value


def road_health_rows(db):
    """Calculate the project road-health formula for segments with live complaints."""
    return db.execute(
        """WITH complaint_counts AS (
               SELECT segment_id,
                      SUM(CASE WHEN status IN
                          ('Submitted','Assigned','In Progress','Awaiting Verification') THEN 1 ELSE 0 END) AS unresolved,
                      SUM(CASE WHEN status IN
                          ('Submitted','Assigned','In Progress','Awaiting Verification') AND severity >= 4 THEN 1 ELSE 0 END) AS serious
               FROM Complaints
               WHERE is_historical = 0 AND segment_id IS NOT NULL
               GROUP BY segment_id
           ), repeat_counts AS (
               SELECT c.segment_id, COUNT(DISTINCT rt.new_complaint_id) AS repeats
               FROM Repeat_Damage_Tracking rt
               JOIN Complaints c ON c.complaint_id = rt.new_complaint_id
               WHERE c.is_historical = 0 AND c.segment_id IS NOT NULL
               GROUP BY c.segment_id
           ), verified_times AS (
               SELECT c.segment_id,
                      AVG(julianday(rp.repair_date) - julianday(c.date_reported)) AS average_days,
                      COUNT(*) AS verified_repair_count
               FROM Complaints c
               JOIN Repairs rp ON rp.complaint_id = c.complaint_id
               JOIN Repair_Verification rv ON rv.repair_id = rp.repair_id
               WHERE c.is_historical = 0 AND c.segment_id IS NOT NULL
                 AND rv.verification_status = 'Verified'
               GROUP BY c.segment_id
           )
           SELECT s.segment_id, s.segment_name, r.road_name,
                  COALESCE(cc.unresolved, 0) AS unresolved,
                  COALESCE(cc.serious, 0) AS serious,
                  COALESCE(rc.repeats, 0) AS repeat_count,
                  vt.average_days,
                  COALESCE(vt.verified_repair_count, 0) AS verified_repair_count,
                  MAX(0, MIN(100, ROUND(100
                      - 6 * COALESCE(cc.unresolved, 0)
                      - 5 * COALESCE(cc.serious, 0)
                      - 10 * COALESCE(rc.repeats, 0)
                      - 1.5 * COALESCE(vt.average_days, 0)))) AS health_score
           FROM Road_Segments s
           JOIN Roads r ON r.road_id = s.road_id
           JOIN complaint_counts cc ON cc.segment_id = s.segment_id
           LEFT JOIN repeat_counts rc ON rc.segment_id = s.segment_id
           LEFT JOIN verified_times vt ON vt.segment_id = s.segment_id
           WHERE COALESCE(cc.unresolved, 0) > 0 OR COALESCE(rc.repeats, 0) > 0
              OR COALESCE(vt.verified_repair_count, 0) > 0
           ORDER BY health_score ASC, r.road_name
           LIMIT 100"""
    ).fetchall()


def department_performance_rows(db):
    """Compute department measures from actual active assignments."""
    return db.execute(
        """SELECT d.department_id, d.department_name,
              (SELECT COUNT(DISTINCT c.complaint_id)
               FROM Assignments a JOIN Complaints c ON c.complaint_id = a.complaint_id
               WHERE a.department_id = d.department_id AND a.is_active = 1
                 AND c.is_historical = 0
                 AND c.status IN ('Submitted','Assigned','In Progress','Awaiting Verification')) AS pending_count,
              (SELECT COUNT(DISTINCT c.complaint_id)
               FROM Assignments a JOIN Complaints c ON c.complaint_id = a.complaint_id
               WHERE a.department_id = d.department_id AND a.is_active = 1
                 AND c.is_historical = 0 AND c.status = 'Verified') AS verified_count,
              (SELECT COUNT(DISTINCT rt.new_complaint_id)
               FROM Assignments a JOIN Repeat_Damage_Tracking rt ON rt.new_complaint_id = a.complaint_id
               JOIN Complaints c ON c.complaint_id = a.complaint_id
               WHERE a.department_id = d.department_id AND a.is_active = 1
                 AND c.is_historical = 0) AS recurring_count,
              (SELECT COUNT(DISTINCT c.complaint_id)
               FROM Assignments a JOIN Complaints c ON c.complaint_id = a.complaint_id
               WHERE a.department_id = d.department_id AND a.is_active = 1
                 AND c.is_historical = 0) AS total_assigned,
              (SELECT AVG(julianday(rp.repair_date) - julianday(c.date_reported))
               FROM Assignments a JOIN Complaints c ON c.complaint_id = a.complaint_id
               JOIN Repairs rp ON rp.complaint_id = c.complaint_id
               JOIN Repair_Verification rv ON rv.repair_id = rp.repair_id
               WHERE a.department_id = d.department_id AND a.is_active = 1
                 AND c.is_historical = 0 AND rv.verification_status = 'Verified') AS average_repair_days
           FROM Departments d
           ORDER BY d.department_name"""
    ).fetchall()


@app.route("/login", methods=["GET", "POST"])
def login():
    """Sign in with a username and password."""
    if getattr(g, "current_user", None) is not None:
        return redirect(url_for("index"))
    if request.method == "POST":
        username = (request.form.get("username") or "").strip().lower()
        password = request.form.get("password") or ""
        with closing(get_db()) as db:
            user = db.execute(
                "SELECT user_id, password_hash FROM Users WHERE username = ?",
                (username,),
            ).fetchone()
        if user and user["password_hash"] and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["user_id"]
            flash("Signed in successfully.", "success")
            return redirect(url_for("index"))
        flash("Username or password is incorrect. Please try again.", "error")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    with closing(get_db()) as db:
        metrics = db.execute(
            """SELECT
                 (SELECT COUNT(*) FROM Complaints WHERE is_historical = 0) AS live_complaints,
                 (SELECT COUNT(*) FROM Complaints WHERE is_historical = 1) AS historical_reports,
                 (SELECT COUNT(*) FROM Complaints WHERE is_historical = 0
                   AND status IN ('Submitted','Assigned','In Progress','Awaiting Verification')) AS pending_complaints,
                 (SELECT COUNT(*) FROM Repeat_Damage_Tracking) AS repeat_reports,
                 (SELECT COUNT(*) FROM Repair_Verification WHERE verification_status = 'Verified') AS verified_repairs,
                 (SELECT COUNT(*) FROM Complaints WHERE is_historical = 0 AND priority = 'High') AS high_priority,
                 (SELECT ROUND(AVG(risk_score), 1) FROM Complaints WHERE is_historical = 0 AND risk_score IS NOT NULL) AS average_risk,
                 (SELECT ROUND(100.0 * COUNT(*) / NULLIF((SELECT COUNT(*) FROM Complaints WHERE is_historical = 0), 0), 1)
                  FROM Complaints WHERE is_historical = 0 AND status = 'Verified') AS verified_percentage,
                 (SELECT ROUND(AVG(julianday(rp.repair_date) - julianday(c.date_reported)), 1)
                  FROM Complaints c JOIN Repairs rp ON rp.complaint_id = c.complaint_id
                  JOIN Repair_Verification rv ON rv.repair_id = rp.repair_id
                  WHERE c.is_historical = 0 AND rv.verification_status = 'Verified') AS average_repair_days"""
        ).fetchone()

        status_rows = db.execute(
            """SELECT status, COUNT(*) AS report_count FROM Complaints
               WHERE is_historical = 0 GROUP BY status
               ORDER BY CASE status WHEN 'Submitted' THEN 1 WHEN 'Assigned' THEN 2
                 WHEN 'In Progress' THEN 3 WHEN 'Awaiting Verification' THEN 4 ELSE 5 END"""
        ).fetchall()
        category_rows = db.execute(
            """SELECT cat.category_name, COUNT(c.complaint_id) AS report_count
               FROM Categories cat LEFT JOIN Complaints c
                 ON c.category_id = cat.category_id AND c.is_historical = 0
               GROUP BY cat.category_id, cat.category_name
               ORDER BY report_count DESC, cat.category_name"""
        ).fetchall()
        priority_rows = db.execute(
            """SELECT priority, COUNT(*) AS report_count FROM Complaints
               WHERE is_historical = 0 AND priority IS NOT NULL
               GROUP BY priority
               ORDER BY CASE priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END"""
        ).fetchall()

        complaints = db.execute(
            """SELECT c.*, cat.category_name, s.segment_name, r.road_name,
                      d.department_name, active_a.assigned_to_user_id,
                      assigner.full_name AS assigned_officer,
                      rp.repair_id AS latest_repair_id, rp.after_photo,
                      rv.verification_status AS latest_verification,
                      rt.previous_repair_id
               FROM Complaints c
               JOIN Categories cat ON cat.category_id = c.category_id
               LEFT JOIN Road_Segments s ON s.segment_id = c.segment_id
               LEFT JOIN Roads r ON r.road_id = s.road_id
               LEFT JOIN (
                   SELECT a.* FROM Assignments a
                   WHERE a.is_active = 1
               ) active_a ON active_a.complaint_id = c.complaint_id
               LEFT JOIN Departments d ON d.department_id = active_a.department_id
               LEFT JOIN Users assigner ON assigner.user_id = active_a.assigned_to_user_id
               LEFT JOIN Repairs rp ON rp.repair_id = (
                   SELECT MAX(r2.repair_id) FROM Repairs r2 WHERE r2.complaint_id = c.complaint_id
               )
               LEFT JOIN Repair_Verification rv ON rv.verification_id = (
                   SELECT MAX(v2.verification_id) FROM Repair_Verification v2 WHERE v2.repair_id = rp.repair_id
               )
               LEFT JOIN Repeat_Damage_Tracking rt ON rt.new_complaint_id = c.complaint_id
               WHERE c.is_historical = 0
               ORDER BY CASE c.priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 WHEN 'Low' THEN 3 ELSE 4 END,
                        date(c.date_reported) DESC, c.complaint_id DESC
               LIMIT 100"""
        ).fetchall()

        segments = db.execute(
            """SELECT s.segment_id, s.road_id, s.segment_name, s.traffic_density,
                      s.near_school_hospital, r.road_name, r.city, r.district, r.state,
                      s.map_latitude, s.map_longitude
               FROM Road_Segments s JOIN Roads r ON r.road_id = s.road_id
               ORDER BY r.road_name, s.segment_name"""
        ).fetchall()
        roads = db.execute(
            """SELECT DISTINCT r.road_id, r.road_name
               FROM Roads r JOIN Road_Segments s ON s.road_id = r.road_id
               ORDER BY r.road_name"""
        ).fetchall()
        categories = db.execute("SELECT * FROM Categories ORDER BY category_name").fetchall()
        users = db.execute("SELECT user_id, full_name, role, username FROM Users ORDER BY full_name").fetchall()
        citizens = [u for u in users if u["role"] == "Citizen"]
        officers = [u for u in users if u["role"] == "Officer"]
        admins = [u for u in users if u["role"] == "Admin"]
        departments = db.execute("SELECT * FROM Departments ORDER BY department_name").fetchall()
        accident_stats = db.execute(
            "SELECT * FROM Accident_Stats WHERE state_ut = 'India' AND report_year = 2024 LIMIT 1"
        ).fetchone()
        accident_states = db.execute(
            "SELECT * FROM Accident_Stats WHERE state_ut <> 'India' AND report_year = 2024 ORDER BY state_ut"
        ).fetchall()
        health_rows = road_health_rows(db)
        department_rows = department_performance_rows(db)
        recent_history = db.execute(
            """SELECT h.*, u.full_name, h.complaint_id
               FROM Status_History h JOIN Users u ON u.user_id = h.changed_by
               ORDER BY h.changed_at DESC, h.history_id DESC LIMIT 10"""
        ).fetchall()
        ward_rows = db.execute(
            """SELECT source_ward, COUNT(*) AS report_count
               FROM Complaints WHERE is_historical = 1 AND source_ward IS NOT NULL
               GROUP BY source_ward ORDER BY report_count DESC LIMIT 10"""
        ).fetchall()

    return render_template(
        "index.html", metrics=metrics, complaints=complaints, segments=segments,
        categories=categories, users=users, citizens=citizens, officers=officers,
        admins=admins, departments=departments, accident_stats=accident_stats,
        accident_states=accident_states, health_rows=health_rows,
        department_rows=department_rows, recent_history=recent_history,
        ward_rows=ward_rows, status_rows=status_rows, category_rows=category_rows,
        priority_rows=priority_rows, today=date.today().isoformat(),
        reports_csv_path="data/road_reports_live.csv",
        current_user=g.current_user,
    )


@app.route("/api/map-data")
@login_required
def map_data():
    """Expose map points from database rows; historical points stay visibly unscored."""
    priority = request.args.get("priority", "all")
    status = request.args.get("status", "all")
    where = ["((c.map_latitude IS NOT NULL AND c.map_longitude IS NOT NULL) OR (s.map_latitude IS NOT NULL AND s.map_longitude IS NOT NULL))"]
    params = []
    if priority == "historical":
        where.append("c.is_historical = 1")
    elif priority in ("high", "medium", "low"):
        where.append("lower(c.priority) = ?")
        params.append(priority)
    if status == "historical":
        where.append("c.is_historical = 1")
    elif status in COMPLAINT_STATUSES:
        where.append("c.status = ?")
        params.append(status)
    elif status == "operational":
        where.append("c.is_historical = 0")

    with closing(get_db()) as db:
        health = {}
        for row in db.execute(
            """SELECT c.segment_id,
                      SUM(CASE WHEN c.status IN ('Submitted','Assigned','In Progress','Awaiting Verification') THEN 1 ELSE 0 END) AS unresolved,
                      SUM(CASE WHEN c.status IN ('Submitted','Assigned','In Progress','Awaiting Verification') AND c.severity >= 4 THEN 1 ELSE 0 END) AS serious,
                      COUNT(DISTINCT rt.new_complaint_id) AS repeats
               FROM Complaints c LEFT JOIN Repeat_Damage_Tracking rt ON rt.new_complaint_id = c.complaint_id
               WHERE c.is_historical = 0 AND c.segment_id IS NOT NULL
               GROUP BY c.segment_id"""
        ).fetchall():
            health[row["segment_id"]] = {
                "unresolved": row["unresolved"] or 0,
                "serious": row["serious"] or 0,
                "repeats": row["repeats"] or 0,
                "days": 0.0,
                "has_verified_time": False,
            }
        for row in db.execute(
            """SELECT c.segment_id,
                      AVG(julianday(rp.repair_date) - julianday(c.date_reported)) AS avg_days
               FROM Complaints c JOIN Repairs rp ON rp.complaint_id = c.complaint_id
               JOIN Repair_Verification rv ON rv.repair_id = rp.repair_id
               WHERE c.is_historical = 0 AND c.segment_id IS NOT NULL
                 AND rv.verification_status = 'Verified'
               GROUP BY c.segment_id"""
        ).fetchall():
            if row["segment_id"] in health and row["avg_days"] is not None:
                health[row["segment_id"]]["days"] = row["avg_days"]
                health[row["segment_id"]]["has_verified_time"] = True

        records = db.execute(
            f"""SELECT c.complaint_id, c.is_historical, c.risk_score, c.priority,
                       c.status, c.description, c.date_reported,
                       COALESCE(c.map_latitude, s.map_latitude) AS map_latitude,
                       COALESCE(c.map_longitude, s.map_longitude) AS map_longitude,
                       c.segment_id, s.road_id, c.match_distance_m, c.source_record_id, c.source_status,
                       cat.category_name, s.segment_name, r.road_name,
                       rt.previous_repair_id
                FROM Complaints c
                LEFT JOIN Categories cat ON cat.category_id = c.category_id
                LEFT JOIN Road_Segments s ON s.segment_id = c.segment_id
                LEFT JOIN Roads r ON r.road_id = s.road_id
                LEFT JOIN Repeat_Damage_Tracking rt ON rt.new_complaint_id = c.complaint_id
                WHERE {' AND '.join(where)}
                ORDER BY c.is_historical DESC, c.complaint_id DESC""",
            params,
        ).fetchall()

    points = []
    for row in records:
        lat = row["map_latitude"]
        lon = row["map_longitude"]
        if lat is None or lon is None:
            # Use the centreline midpoint only for records without their own report point.
            continue
        seg_health = health.get(row["segment_id"], {})
        u = seg_health.get("unresolved", 0)
        serious = seg_health.get("serious", 0)
        repeats = seg_health.get("repeats", 0)
        days = seg_health.get("days", 0.0)
        hscore = (round(max(0, min(100, 100 - 6*u - 5*serious - 10*repeats - 1.5*days)))
                  if row["segment_id"] in health else None)
        points.append({
            "complaint_id": row["complaint_id"], "lat": lat, "lon": lon,
            "historical": bool(row["is_historical"]), "risk_score": row["risk_score"],
            "priority": row["priority"], "status": row["status"],
            "description": row["description"], "date_reported": row["date_reported"],
            "category": row["category_name"] or "Unclassified",
            "road_name": row["road_name"] or "Road name not recorded",
            "segment_name": row["segment_name"] or "No reliable centreline match",
            "segment_id": row["segment_id"], "road_id": row["road_id"],
            "match_distance_m": row["match_distance_m"],
            "previous_repair_id": row["previous_repair_id"],
            "repeat_damage": row["previous_repair_id"] is not None,
            "health_score": hscore, "source_id": row["source_record_id"],
            "source_status": row["source_status"],
        })
    return jsonify({"count": len(points), "points": points})


@app.route("/download/reports.csv")
@login_required
def download_reports_csv():
    """Download the latest generated CSV of real user-submitted reports."""
    sync_reports_csv()
    return send_file(REPORTS_CSV, mimetype="text/csv", as_attachment=True,
                     download_name="road_sathi_live_reports.csv")


@app.route("/users", methods=["POST"])
@login_required
@roles_required("Admin")
def add_user():
    name = (request.form.get("full_name") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    username = (request.form.get("username") or "").strip().lower()
    password = request.form.get("password") or ""
    phone = (request.form.get("phone") or "").strip() or None
    role = request.form.get("role", "")
    if (not name or not email or not re.fullmatch(r"[a-z0-9_.-]{3,30}", username)
            or len(password) < 8 or role not in ("Citizen", "Officer", "Admin")):
        flash("Enter a name, email, username (3–30 letters/numbers/._-), valid role and password of at least 8 characters.", "error")
        return redirect(url_for("index") + "#setup")
    try:
        with closing(get_db()) as db:
            db.execute(
                """INSERT INTO Users (full_name, email, phone, role, username, password_hash)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (name, email, phone, role, username, generate_password_hash(password)),
            )
            db.commit()
        flash(f"Created {role} login for {name}. Share the username and initial password directly with that person.", "success")
    except sqlite3.IntegrityError:
        flash("That email address or username is already registered.", "error")
    return redirect(url_for("index") + "#setup")


@app.route("/departments", methods=["POST"])
@login_required
@roles_required("Admin")
def add_department():
    name = (request.form.get("department_name") or "").strip()
    jurisdiction = (request.form.get("jurisdiction") or "").strip()
    email = (request.form.get("contact_email") or "").strip() or None
    if not name or not jurisdiction:
        flash("Enter the department name and its jurisdiction.", "error")
        return redirect(url_for("index") + "#setup")
    with closing(get_db()) as db:
        db.execute("INSERT INTO Departments (department_name, jurisdiction, contact_email) VALUES (?, ?, ?)",
                   (name, jurisdiction, email))
        db.commit()
    flash(f"Department added: {name}.", "success")
    return redirect(url_for("index") + "#setup")


@app.route("/complaints", methods=["POST"])
@login_required
@roles_required("Citizen")
def create_complaint():
    saved_photo = None
    try:
        user_id = g.current_user["user_id"]
        category_id = parse_choice(request.form, "category_id", "damage category")
        severity = parse_choice(request.form, "severity", "severity", set(range(1, 6)))
        previous_accident = parse_choice(request.form, "previous_accident", "previous-accident answer", {0, 1})
        traffic_answer = parse_choice(request.form, "traffic_density", "traffic density", set(range(1, 6)))
        sensitive_answer = parse_choice(request.form, "near_sensitive_place", "school/hospital answer", {0, 1})
        description = (request.form.get("description") or "").strip()
        if not description:
            raise ValueError("Enter a short description of the road damage.")

        saved_photo = save_photo(request.files.get("before_photo"), "before")
        location_mode = request.form.get("location_mode", "existing")
        report_date = date.today().isoformat()

        with closing(get_db()) as db:
            category = db.execute("SELECT category_id FROM Categories WHERE category_id = ?", (category_id,)).fetchone()
            if not category:
                raise ValueError("Choose a valid damage category.")

            if location_mode == "existing":
                segment_id = parse_choice(request.form, "segment_id", "mapped road segment")
                segment = db.execute(
                    """SELECT s.*, r.road_name FROM Road_Segments s
                       JOIN Roads r ON r.road_id = s.road_id WHERE s.segment_id = ?""",
                    (segment_id,),
                ).fetchone()
                if not segment:
                    raise ValueError("Choose a valid mapped road segment.")
                # The source KML has no traffic/school/hospital assessments. A citizen
                # may supply these only where they are still unknown.
                traffic_density = segment["traffic_density"] if segment["traffic_density"] is not None else traffic_answer
                near_sensitive = segment["near_school_hospital"] if segment["near_school_hospital"] is not None else sensitive_answer
                db.execute(
                    "UPDATE Road_Segments SET traffic_density = ?, near_school_hospital = ? WHERE segment_id = ?",
                    (traffic_density, near_sensitive, segment_id),
                )
            elif location_mode == "new":
                road_name = (request.form.get("road_name") or "").strip()
                segment_name = (request.form.get("segment_name") or "").strip()
                city = (request.form.get("city") or "").strip()
                district = (request.form.get("district") or "").strip()
                state = (request.form.get("state") or "").strip()
                road_type = (request.form.get("road_type") or "User-reported road").strip()
                try:
                    lat = float(request.form.get("latitude", ""))
                    lon = float(request.form.get("longitude", ""))
                except ValueError as exc:
                    raise ValueError("Enter valid latitude and longitude for the new road location.") from exc
                if not all((road_name, segment_name, city, district, state)):
                    raise ValueError("For a new location, enter the road, segment/landmark, city, district and state.")
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError("Latitude or longitude is outside the valid range.")
                road_cursor = db.execute(
                    "INSERT INTO Roads (road_name, road_type, city, district, state, source_dataset) VALUES (?, ?, ?, ?, ?, 'User-submitted')",
                    (road_name, road_type, city, district, state),
                )
                road_id = road_cursor.lastrowid
                seg_cursor = db.execute(
                    """INSERT INTO Road_Segments
                       (road_id, segment_name, traffic_density, near_school_hospital,
                        map_latitude, map_longitude, source_dataset)
                       VALUES (?, ?, ?, ?, ?, ?, 'User-submitted')""",
                    (road_id, segment_name, traffic_answer, sensitive_answer, lat, lon),
                )
                segment_id = seg_cursor.lastrowid
                traffic_density = traffic_answer
                near_sensitive = sensitive_answer
            else:
                raise ValueError("Choose an existing mapped segment or enter a new road location.")

            risk_score = calculate_risk_score(severity, traffic_density, near_sensitive, previous_accident)
            priority = get_priority(risk_score)
            cursor = db.execute(
                """INSERT INTO Complaints
                   (user_id, segment_id, category_id, description, severity, traffic_density,
                    near_sensitive_place, previous_accident, risk_score, priority, date_reported,
                    status, before_photo, is_historical, map_latitude, map_longitude)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Submitted', ?, 0,
                           (SELECT map_latitude FROM Road_Segments WHERE segment_id = ?),
                           (SELECT map_longitude FROM Road_Segments WHERE segment_id = ?))""",
                (user_id, segment_id, category_id, description, severity, traffic_density,
                 near_sensitive, previous_accident, risk_score, priority, report_date,
                 saved_photo, segment_id, segment_id),
            )
            complaint_id = cursor.lastrowid
            add_status_history(db, complaint_id, user_id, None, "Submitted", "Citizen submitted a new complaint.")

            # Department assignment is performed later by an Admin account.

            previous = get_repeat_repair(db, segment_id, category_id, report_date)
            if previous:
                reason = ("Same road segment and damage category; the previous repair was citizen-verified "
                          "and its repair date falls within the 180 days before this report.")
                db.execute(
                    "INSERT INTO Repeat_Damage_Tracking (new_complaint_id, previous_repair_id, match_reason) VALUES (?, ?, ?)",
                    (complaint_id, previous["repair_id"], reason),
                )
            db.commit()

        sync_reports_csv()
        if previous:
            flash(f"Complaint #{complaint_id} saved. Repeat damage detected and linked to verified repair #{previous['repair_id']}.", "success")
        else:
            flash(f"Complaint #{complaint_id} saved. Risk score: {risk_score}/100 — {priority} priority.", "success")
    except (ValueError, KeyError, TypeError) as error:
        if saved_photo:
            remove_saved_file(saved_photo)
        flash(str(error), "error")
    except sqlite3.IntegrityError as error:
        if saved_photo:
            remove_saved_file(saved_photo)
        flash(f"The complaint could not be saved: {error}", "error")
    return redirect(url_for("index") + "#report")


@app.route("/complaints/<int:complaint_id>/assign", methods=["POST"])
@login_required
@roles_required("Admin")
def assign_complaint(complaint_id):
    try:
        admin_id = g.current_user["user_id"]
        department_id = parse_choice(request.form, "department_id", "department")
        officer_raw = (request.form.get("assigned_to_user_id") or "").strip()
        if not officer_raw:
            raise ValueError("Choose the officer responsible for this complaint.")
        with closing(get_db()) as db:
            admin = db.execute("SELECT role FROM Users WHERE user_id = ?", (admin_id,)).fetchone()
            complaint = db.execute("SELECT status, is_historical FROM Complaints WHERE complaint_id = ?", (complaint_id,)).fetchone()
            dept = db.execute("SELECT department_id FROM Departments WHERE department_id = ?", (department_id,)).fetchone()
            if not admin or admin["role"] != "Admin":
                raise ValueError("Only a registered administrator can assign a department in this demo.")
            if not complaint or complaint["is_historical"]:
                raise ValueError("Live complaint not found.")
            if complaint["status"] not in ("Submitted", "Assigned"):
                raise ValueError("Department assignment is available before work starts.")
            if not dept:
                raise ValueError("Choose a valid department.")
            officer_id = None
            if officer_raw:
                officer_id = int(officer_raw)
                officer = db.execute("SELECT role FROM Users WHERE user_id = ?", (officer_id,)).fetchone()
                if not officer or officer["role"] != "Officer":
                    raise ValueError("Choose a registered Officer account.")
            db.execute("UPDATE Assignments SET is_active = 0 WHERE complaint_id = ? AND is_active = 1", (complaint_id,))
            db.execute(
                "INSERT INTO Assignments (complaint_id, department_id, assigned_to_user_id) VALUES (?, ?, ?)",
                (complaint_id, department_id, officer_id),
            )
            if complaint["status"] == "Submitted":
                db.execute("UPDATE Complaints SET status = 'Assigned' WHERE complaint_id = ?", (complaint_id,))
                add_status_history(db, complaint_id, admin_id, "Submitted", "Assigned", "Administrator assigned a maintenance department.")
            db.commit()
        sync_reports_csv()
        flash(f"Complaint #{complaint_id} assigned.", "success")
    except (ValueError, TypeError) as error:
        flash(str(error), "error")
    except sqlite3.IntegrityError:
        flash("Assignment could not be saved. Check the selected department and officer.", "error")
    return redirect(url_for("index") + "#complaints")


@app.route("/complaints/<int:complaint_id>/start", methods=["POST"])
@login_required
@roles_required("Officer")
def start_work(complaint_id):
    """Move an assigned complaint into the In Progress state."""
    try:
        officer_id = g.current_user["user_id"]
        with closing(get_db()) as db:
            officer = db.execute("SELECT role FROM Users WHERE user_id = ?", (officer_id,)).fetchone()
            complaint = db.execute(
                "SELECT status, is_historical FROM Complaints WHERE complaint_id = ?", (complaint_id,)
            ).fetchone()
            assignment = db.execute(
                "SELECT assigned_to_user_id FROM Assignments WHERE complaint_id = ? AND is_active = 1 ORDER BY assignment_id DESC LIMIT 1",
                (complaint_id,),
            ).fetchone()
            if not officer or officer["role"] != "Officer":
                raise ValueError("Only an Officer account can start work.")
            if not complaint or complaint["is_historical"]:
                raise ValueError("Live complaint not found.")
            if complaint["status"] != "Assigned":
                raise ValueError("Only an assigned complaint can be moved to In Progress.")
            if not assignment:
                raise ValueError("Assign the complaint to a department before work starts.")
            if assignment["assigned_to_user_id"] != officer_id:
                raise ValueError("Only the officer assigned to this complaint can start work.")
            db.execute("UPDATE Complaints SET status = 'In Progress' WHERE complaint_id = ?", (complaint_id,))
            add_status_history(db, complaint_id, officer_id, "Assigned", "In Progress", "Department officer started work.")
            db.commit()
        sync_reports_csv()
        flash(f"Complaint #{complaint_id} is now In Progress.", "success")
    except (ValueError, TypeError) as error:
        flash(str(error), "error")
    return redirect(url_for("index") + "#complaints")


@app.route("/complaints/<int:complaint_id>/repair", methods=["POST"])
@login_required
@roles_required("Officer")
def add_repair(complaint_id):
    saved_photo = None
    try:
        creator_id = g.current_user["user_id"]
        notes = (request.form.get("repair_notes") or "").strip()
        saved_photo = save_photo(request.files.get("after_photo"), "after")
        with closing(get_db()) as db:
            creator = db.execute("SELECT role FROM Users WHERE user_id = ?", (creator_id,)).fetchone()
            complaint = db.execute(
                "SELECT status, is_historical, before_photo FROM Complaints WHERE complaint_id = ?",
                (complaint_id,),
            ).fetchone()
            assignment = db.execute(
                "SELECT assigned_to_user_id FROM Assignments WHERE complaint_id = ? AND is_active = 1 ORDER BY assignment_id DESC LIMIT 1",
                (complaint_id,),
            ).fetchone()
            if not creator or creator["role"] != "Officer":
                raise ValueError("Only an Officer account can submit a repair.")
            if not complaint or complaint["is_historical"]:
                raise ValueError("Live complaint not found. Historical source records cannot receive repair entries.")
            if complaint["status"] != "In Progress":
                raise ValueError("Move the assigned complaint to In Progress before adding a repair. A rejected repair returns to In Progress.")
            if not assignment:
                raise ValueError("An active department assignment is required before a repair can be recorded.")
            if assignment["assigned_to_user_id"] != creator_id:
                raise ValueError("Only the officer assigned to this complaint can submit its repair.")
            cursor = db.execute(
                "INSERT INTO Repairs (complaint_id, repair_date, after_photo, repair_notes, created_by) VALUES (?, ?, ?, ?, ?)",
                (complaint_id, date.today().isoformat(), saved_photo, notes, creator_id),
            )
            old_status = complaint["status"]
            db.execute("UPDATE Complaints SET status = 'Awaiting Verification' WHERE complaint_id = ?", (complaint_id,))
            add_status_history(db, complaint_id, creator_id, old_status, "Awaiting Verification", "Repair record added; independent citizen verification is pending.")
            db.commit()
        sync_reports_csv()
        flash(f"Repair #{cursor.lastrowid} saved for complaint #{complaint_id}. Awaiting citizen verification.", "success")
    except (ValueError, TypeError) as error:
        if saved_photo:
            remove_saved_file(saved_photo)
        flash(str(error), "error")
    except sqlite3.IntegrityError:
        if saved_photo:
            remove_saved_file(saved_photo)
        flash("Repair could not be saved. Check that the selected officer exists.", "error")
    return redirect(url_for("index") + "#complaints")


@app.route("/complaints/<int:complaint_id>/verify", methods=["POST"])
@login_required
@roles_required("Citizen")
def verify_repair(complaint_id):
    try:
        verifier_id = g.current_user["user_id"]
        result = request.form.get("verification_status", "")
        remarks = (request.form.get("remarks") or "").strip()
        if result not in ("Verified", "Rejected"):
            raise ValueError("Choose Looks repaired or Needs more work.")
        with closing(get_db()) as db:
            complaint = db.execute(
                "SELECT user_id, status, is_historical FROM Complaints WHERE complaint_id = ?",
                (complaint_id,),
            ).fetchone()
            verifier = db.execute("SELECT role FROM Users WHERE user_id = ?", (verifier_id,)).fetchone()
            if not complaint or complaint["is_historical"]:
                raise ValueError("Live complaint not found.")
            if complaint["status"] != "Awaiting Verification":
                raise ValueError("This complaint is not waiting for citizen verification.")
            if not verifier or verifier["role"] != "Citizen" or verifier_id == complaint["user_id"]:
                raise ValueError("The verifier must be a different registered citizen from the original complainant.")
            repair = db.execute(
                "SELECT repair_id FROM Repairs WHERE complaint_id = ? ORDER BY repair_id DESC LIMIT 1",
                (complaint_id,),
            ).fetchone()
            if not repair:
                raise ValueError("No repair record exists for this complaint.")
            db.execute(
                "INSERT INTO Repair_Verification (repair_id, verified_by, verification_status, remarks) VALUES (?, ?, ?, ?)",
                (repair["repair_id"], verifier_id, result, remarks),
            )
            new_status = "Verified" if result == "Verified" else "In Progress"
            db.execute("UPDATE Complaints SET status = ? WHERE complaint_id = ?", (new_status, complaint_id))
            add_status_history(db, complaint_id, verifier_id, "Awaiting Verification", new_status,
                               remarks or f"Citizen verification result: {result}.")
            db.commit()
        sync_reports_csv()
        if result == "Verified":
            flash(f"Repair for complaint #{complaint_id} was verified by another citizen.", "success")
        else:
            flash(f"Repair for complaint #{complaint_id} needs more work. Status returned to In Progress.", "success")
    except (ValueError, TypeError) as error:
        flash(str(error), "error")
    except sqlite3.IntegrityError:
        flash("Verification could not be saved. Check the selected citizen.", "error")
    return redirect(url_for("index") + "#complaints")


@app.route("/uploads/<path:filename>")
@login_required
def uploaded_file(filename):
    """Serve only files from the project's upload directory."""
    return send_from_directory(UPLOAD_DIR, filename)


@app.errorhandler(413)
def file_too_large(_error):
    flash("The uploaded file exceeds the 5 MB limit.", "error")
    return redirect(url_for("index") + "#report")


if __name__ == "__main__":
    initialise_database()
    app.run(host="127.0.0.1", port=5000, debug=False)
