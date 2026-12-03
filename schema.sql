PRAGMA foreign_keys = ON;

-- 1. Citizens, officers and administrators. Login fields are stored in this same table.
CREATE TABLE IF NOT EXISTS Users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT,
    role TEXT NOT NULL CHECK (role IN ('Citizen', 'Officer', 'Admin')),
    username TEXT UNIQUE,
    password_hash TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. Road names / named road groups. Source codes are retained, not decoded.
CREATE TABLE IF NOT EXISTS Roads (
    road_id INTEGER PRIMARY KEY AUTOINCREMENT,
    road_name TEXT NOT NULL,
    road_type TEXT NOT NULL,
    city TEXT NOT NULL,
    district TEXT NOT NULL,
    state TEXT NOT NULL,
    source_dataset TEXT
);

-- 3. A mapped road segment. Unknown traffic / sensitive-place values stay NULL.
CREATE TABLE IF NOT EXISTS Road_Segments (
    segment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    road_id INTEGER NOT NULL,
    segment_name TEXT NOT NULL,
    start_landmark TEXT,
    end_landmark TEXT,
    traffic_density INTEGER CHECK (traffic_density IS NULL OR traffic_density BETWEEN 1 AND 5),
    near_school_hospital INTEGER CHECK (near_school_hospital IS NULL OR near_school_hospital IN (0, 1)),
    map_latitude REAL,
    map_longitude REAL,
    source_dataset TEXT,
    source_segment_id TEXT,
    road_type_code TEXT,
    road_surface_code TEXT,
    road_class_code TEXT,
    source_ward_id TEXT,
    FOREIGN KEY (road_id) REFERENCES Roads(road_id)
);

-- 4. Official geographic-level accident statistics; never segment-specific.
CREATE TABLE IF NOT EXISTS Accident_Stats (
    stat_id INTEGER PRIMARY KEY AUTOINCREMENT,
    state_ut TEXT NOT NULL,
    report_year INTEGER NOT NULL,
    number_of_accidents INTEGER NOT NULL CHECK (number_of_accidents >= 0),
    number_of_people_injured INTEGER NOT NULL CHECK (number_of_people_injured >= 0),
    number_of_people_killed INTEGER NOT NULL CHECK (number_of_people_killed >= 0),
    source_title TEXT NOT NULL,
    source_url TEXT NOT NULL,
    source_retrieved_on TEXT,
    UNIQUE (state_ut, report_year)
);

-- 5. Project damage categories. Severity is a starter suggestion, not imported evidence.
CREATE TABLE IF NOT EXISTS Categories (
    category_id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_name TEXT NOT NULL UNIQUE,
    default_severity INTEGER NOT NULL CHECK (default_severity BETWEEN 1 AND 5)
);

-- 6. Verified department names and contact details are entered by the user.
CREATE TABLE IF NOT EXISTS Departments (
    department_id INTEGER PRIMARY KEY AUTOINCREMENT,
    department_name TEXT NOT NULL,
    jurisdiction TEXT NOT NULL,
    contact_email TEXT
);

-- 7. Historical source reports may have no user, risk inputs, or operational status.
-- Live reports must supply the corresponding values through the Flask form.
CREATE TABLE IF NOT EXISTS Complaints (
    complaint_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    segment_id INTEGER,
    category_id INTEGER NOT NULL,
    description TEXT NOT NULL,
    severity INTEGER CHECK (severity IS NULL OR severity BETWEEN 1 AND 5),
    traffic_density INTEGER CHECK (traffic_density IS NULL OR traffic_density BETWEEN 1 AND 5),
    near_sensitive_place INTEGER CHECK (near_sensitive_place IS NULL OR near_sensitive_place IN (0, 1)),
    previous_accident INTEGER CHECK (previous_accident IS NULL OR previous_accident IN (0, 1)),
    risk_score INTEGER CHECK (risk_score IS NULL OR risk_score BETWEEN 0 AND 100),
    priority TEXT CHECK (priority IS NULL OR priority IN ('Low', 'Medium', 'High')),
    date_reported TEXT NOT NULL,
    status TEXT CHECK (status IS NULL OR status IN ('Submitted', 'Assigned', 'In Progress', 'Awaiting Verification', 'Verified')),
    before_photo TEXT,
    is_historical INTEGER NOT NULL DEFAULT 0 CHECK (is_historical IN (0, 1)),
    source_name TEXT,
    source_record_id TEXT,
    source_request_id TEXT,
    source_status TEXT,
    original_problem_type TEXT,
    source_ward TEXT,
    source_zone TEXT,
    source_location TEXT,
    map_latitude REAL,
    map_longitude REAL,
    source_photo_url TEXT,
    match_distance_m REAL,
    FOREIGN KEY (user_id) REFERENCES Users(user_id),
    FOREIGN KEY (segment_id) REFERENCES Road_Segments(segment_id),
    FOREIGN KEY (category_id) REFERENCES Categories(category_id),
    UNIQUE (source_name, source_record_id)
);

-- 8. Assignment history. is_active identifies the current department assignment.
CREATE TABLE IF NOT EXISTS Assignments (
    assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_id INTEGER NOT NULL,
    department_id INTEGER NOT NULL,
    assigned_to_user_id INTEGER,
    assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    FOREIGN KEY (complaint_id) REFERENCES Complaints(complaint_id),
    FOREIGN KEY (department_id) REFERENCES Departments(department_id),
    FOREIGN KEY (assigned_to_user_id) REFERENCES Users(user_id)
);

-- 9. Every repair attempt is retained; an after-photo is mandatory.
CREATE TABLE IF NOT EXISTS Repairs (
    repair_id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_id INTEGER NOT NULL,
    repair_date TEXT NOT NULL,
    after_photo TEXT NOT NULL,
    repair_notes TEXT,
    created_by INTEGER NOT NULL,
    FOREIGN KEY (complaint_id) REFERENCES Complaints(complaint_id),
    FOREIGN KEY (created_by) REFERENCES Users(user_id)
);

-- 10. A different citizen must verify a repair; rejected is a result, not a complaint status.
CREATE TABLE IF NOT EXISTS Repair_Verification (
    verification_id INTEGER PRIMARY KEY AUTOINCREMENT,
    repair_id INTEGER NOT NULL,
    verified_by INTEGER NOT NULL,
    verification_date TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    verification_status TEXT NOT NULL CHECK (verification_status IN ('Verified', 'Rejected')),
    remarks TEXT,
    FOREIGN KEY (repair_id) REFERENCES Repairs(repair_id),
    FOREIGN KEY (verified_by) REFERENCES Users(user_id)
);

-- 11. One repeat record per new complaint, only when a verified earlier repair qualifies.
CREATE TABLE IF NOT EXISTS Repeat_Damage_Tracking (
    repeat_id INTEGER PRIMARY KEY AUTOINCREMENT,
    new_complaint_id INTEGER NOT NULL UNIQUE,
    previous_repair_id INTEGER NOT NULL,
    detected_on TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    match_reason TEXT NOT NULL,
    FOREIGN KEY (new_complaint_id) REFERENCES Complaints(complaint_id),
    FOREIGN KEY (previous_repair_id) REFERENCES Repairs(repair_id)
);

-- 12. Every operational status transition is recorded here.
CREATE TABLE IF NOT EXISTS Status_History (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_id INTEGER NOT NULL,
    changed_by INTEGER NOT NULL,
    old_status TEXT,
    new_status TEXT NOT NULL CHECK (new_status IN ('Submitted', 'Assigned', 'In Progress', 'Awaiting Verification', 'Verified')),
    changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    remarks TEXT,
    FOREIGN KEY (complaint_id) REFERENCES Complaints(complaint_id),
    FOREIGN KEY (changed_by) REFERENCES Users(user_id)
);

CREATE INDEX IF NOT EXISTS idx_segments_road ON Road_Segments(road_id);
CREATE INDEX IF NOT EXISTS idx_complaints_segment_category ON Complaints(segment_id, category_id);
CREATE INDEX IF NOT EXISTS idx_complaints_status ON Complaints(status);
CREATE INDEX IF NOT EXISTS idx_complaints_historical ON Complaints(is_historical);
CREATE INDEX IF NOT EXISTS idx_assignments_department ON Assignments(department_id, is_active);
CREATE INDEX IF NOT EXISTS idx_repairs_complaint_date ON Repairs(complaint_id, repair_date);
CREATE INDEX IF NOT EXISTS idx_verifications_repair_status ON Repair_Verification(repair_id, verification_status);
CREATE INDEX IF NOT EXISTS idx_repeat_new_complaint ON Repeat_Damage_Tracking(new_complaint_id);
CREATE INDEX IF NOT EXISTS idx_history_complaint ON Status_History(complaint_id, changed_at);
