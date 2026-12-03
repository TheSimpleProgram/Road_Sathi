"""Run basic integrity checks against RoadSathi's SQLite database.

Usage: python verify_database.py
This script uses only Python's standard library.
"""
from pathlib import Path
import sqlite3

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "road_sathi.db"
EXPECTED_TABLES = {
    "Users", "Roads", "Road_Segments", "Accident_Stats", "Categories",
    "Departments", "Complaints", "Assignments", "Repairs",
    "Repair_Verification", "Repeat_Damage_Tracking", "Status_History",
}


def main():
    if not DB_PATH.exists():
        raise SystemExit("Database not found. Run `python app.py` once to initialise it.")

    with sqlite3.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")

        actual_tables = {
            row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        missing = EXPECTED_TABLES - actual_tables
        extra = actual_tables - EXPECTED_TABLES
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_key_issues = db.execute("PRAGMA foreign_key_check").fetchall()
        duplicates = db.execute(
            """SELECT COUNT(*) FROM (
                   SELECT source_name, source_record_id
                   FROM Complaints
                   WHERE source_name IS NOT NULL AND source_record_id IS NOT NULL
                   GROUP BY source_name, source_record_id HAVING COUNT(*) > 1
               )"""
        ).fetchone()[0]
        historic_scored = db.execute(
            """SELECT COUNT(*) FROM Complaints WHERE is_historical = 1
               AND (risk_score IS NOT NULL OR priority IS NOT NULL OR severity IS NOT NULL
                    OR traffic_density IS NOT NULL OR near_sensitive_place IS NOT NULL
                    OR previous_accident IS NOT NULL OR status IS NOT NULL OR before_photo IS NOT NULL)"""
        ).fetchone()[0]
        user_columns = {row[1] for row in db.execute("PRAGMA table_info(Users)")}
        required_auth_columns = {"username", "password_hash"}
        missing_auth_columns = required_auth_columns - user_columns
        demo_usernames = {row[0] for row in db.execute(
            "SELECT username FROM Users WHERE username IN ('aditya','adi','officer','admin')"
        )}
        demo_password_hashes_missing = db.execute(
            "SELECT COUNT(*) FROM Users WHERE username IN ('aditya','adi','officer','admin') AND (password_hash IS NULL OR password_hash = '')"
        ).fetchone()[0] if not missing_auth_columns else 4

        counts = {}
        for table in sorted(EXPECTED_TABLES):
            if table in actual_tables:
                counts[table] = db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]

    print("RoadSathi SQLite verification")
    print("-----------------------------")
    print(f"Main tables: {len(actual_tables)} (expected 12)")
    print(f"SQLite integrity: {integrity}")
    print(f"Foreign-key violations: {len(foreign_key_issues)}")
    print(f"Duplicate imported source IDs: {duplicates}")
    print(f"Historical records with invented operational fields: {historic_scored}")
    print(f"Login columns present: {not missing_auth_columns}")
    print(f"Starter demo accounts present: {len(demo_usernames)}/4")
    print("Row counts:")
    for table, count in counts.items():
        print(f"  {table}: {count:,}")

    failed = []
    if missing:
        failed.append(f"Missing tables: {sorted(missing)}")
    if extra:
        failed.append(f"Unexpected tables: {sorted(extra)}")
    if integrity != "ok":
        failed.append(f"SQLite integrity_check returned: {integrity}")
    if foreign_key_issues:
        failed.append(f"Foreign-key violations: {len(foreign_key_issues)}")
    if duplicates:
        failed.append(f"Duplicate imported source IDs: {duplicates}")
    if historic_scored:
        failed.append(f"Historical records with operational values: {historic_scored}")
    if missing_auth_columns:
        failed.append(f"Missing Users login columns: {sorted(missing_auth_columns)}")
    if demo_usernames != {"aditya", "adi", "officer", "admin"}:
        failed.append("One or more starter demo login accounts are missing.")
    if demo_password_hashes_missing:
        failed.append("One or more demo accounts do not have a stored password hash.")
    if failed:
        raise SystemExit("\n".join(failed))

    print("\nPASS: database structure and integrity checks are clean.")


if __name__ == "__main__":
    main()
