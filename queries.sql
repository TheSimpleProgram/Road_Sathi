-- RoadSathi: beginner-friendly SQLite queries (12 core tables only).
-- Run these statements in DB Browser for SQLite or: sqlite3 road_sathi.db < queries.sql
-- Some parameterised queries use :complaint_id or :new_complaint_id. Set the value first.

-- 1. Display complaints with citizen, road, segment and damage-category information.
SELECT c.complaint_id, c.date_reported, u.full_name AS citizen,
       r.road_name, s.segment_name, cat.category_name,
       c.description, c.status, c.risk_score, c.priority,
       c.is_historical
FROM Complaints c
LEFT JOIN Users u ON u.user_id = c.user_id
LEFT JOIN Road_Segments s ON s.segment_id = c.segment_id
LEFT JOIN Roads r ON r.road_id = s.road_id
JOIN Categories cat ON cat.category_id = c.category_id
ORDER BY date(c.date_reported) DESC;

-- 2. Show unresolved live complaints with the highest risk first.
SELECT complaint_id, date_reported, description, risk_score, priority, status
FROM Complaints
WHERE is_historical = 0
  AND status IN ('Submitted', 'Assigned', 'In Progress', 'Awaiting Verification')
ORDER BY risk_score DESC, date(date_reported) ASC;

-- 3. Count live complaints by workflow status.
SELECT status, COUNT(*) AS complaint_count
FROM Complaints
WHERE is_historical = 0
GROUP BY status
ORDER BY complaint_count DESC;

-- 4. Count historical and live reports by damage category without merging their meaning.
SELECT cat.category_name,
       SUM(CASE WHEN c.is_historical = 1 THEN 1 ELSE 0 END) AS historical_reports,
       SUM(CASE WHEN c.is_historical = 0 THEN 1 ELSE 0 END) AS live_complaints
FROM Categories cat
LEFT JOIN Complaints c ON c.category_id = cat.category_id
GROUP BY cat.category_id, cat.category_name
ORDER BY cat.category_name;

-- 5. Find each repeat-damage report and the previous citizen-verified repair.
SELECT rt.repeat_id, rt.new_complaint_id,
       newc.date_reported AS new_report_date,
       newroad.road_name, newseg.segment_name, newcat.category_name,
       rt.previous_repair_id, oldc.complaint_id AS previous_complaint_id,
       rp.repair_date AS previous_repair_date,
       rv.verification_date AS previous_verification_date,
       rt.match_reason
FROM Repeat_Damage_Tracking rt
JOIN Complaints newc ON newc.complaint_id = rt.new_complaint_id
JOIN Road_Segments newseg ON newseg.segment_id = newc.segment_id
JOIN Roads newroad ON newroad.road_id = newseg.road_id
JOIN Categories newcat ON newcat.category_id = newc.category_id
JOIN Repairs rp ON rp.repair_id = rt.previous_repair_id
JOIN Complaints oldc ON oldc.complaint_id = rp.complaint_id
JOIN Repair_Verification rv ON rv.repair_id = rp.repair_id
WHERE rv.verification_status = 'Verified'
  AND oldc.status = 'Verified'
ORDER BY date(rt.detected_on) DESC;

-- 6. Calculate road health for each segment that has live complaints.
-- D is based only on repairs that citizens accepted as Verified.
SELECT s.segment_id, r.road_name, s.segment_name,
       SUM(CASE WHEN c.status IN ('Submitted','Assigned','In Progress','Awaiting Verification') THEN 1 ELSE 0 END) AS U_unresolved,
       SUM(CASE WHEN c.status IN ('Submitted','Assigned','In Progress','Awaiting Verification') AND c.severity >= 4 THEN 1 ELSE 0 END) AS S_serious,
       (SELECT COUNT(*)
        FROM Repeat_Damage_Tracking rt
        JOIN Complaints rc ON rc.complaint_id = rt.new_complaint_id
        WHERE rc.segment_id = s.segment_id AND rc.is_historical = 0) AS R_repeat,
       (SELECT AVG(julianday(rp.repair_date) - julianday(vc.date_reported))
        FROM Complaints vc
        JOIN Repairs rp ON rp.complaint_id = vc.complaint_id
        JOIN Repair_Verification rv ON rv.repair_id = rp.repair_id
        WHERE vc.segment_id = s.segment_id AND vc.is_historical = 0
          AND rv.verification_status = 'Verified') AS D_average_verified_days,
       MAX(0, MIN(100, ROUND(100
         - 6 * SUM(CASE WHEN c.status IN ('Submitted','Assigned','In Progress','Awaiting Verification') THEN 1 ELSE 0 END)
         - 5 * SUM(CASE WHEN c.status IN ('Submitted','Assigned','In Progress','Awaiting Verification') AND c.severity >= 4 THEN 1 ELSE 0 END)
         - 10 * (SELECT COUNT(*) FROM Repeat_Damage_Tracking rt
                 JOIN Complaints rc ON rc.complaint_id = rt.new_complaint_id
                 WHERE rc.segment_id = s.segment_id AND rc.is_historical = 0)
         - 1.5 * COALESCE((SELECT AVG(julianday(rp.repair_date) - julianday(vc.date_reported))
                           FROM Complaints vc
                           JOIN Repairs rp ON rp.complaint_id = vc.complaint_id
                           JOIN Repair_Verification rv ON rv.repair_id = rp.repair_id
                           WHERE vc.segment_id = s.segment_id AND vc.is_historical = 0
                             AND rv.verification_status = 'Verified'), 0)))) AS road_health_score
FROM Road_Segments s
JOIN Roads r ON r.road_id = s.road_id
JOIN Complaints c ON c.segment_id = s.segment_id
WHERE c.is_historical = 0
GROUP BY s.segment_id, r.road_name, s.segment_name
ORDER BY road_health_score ASC;

-- 7. Compare departments: pending, verified, recurring and assigned complaint counts.
-- DISTINCT prevents duplicate counts when a complaint has several repair attempts.
SELECT d.department_id, d.department_name,
       COUNT(DISTINCT CASE WHEN c.status IN ('Submitted','Assigned','In Progress','Awaiting Verification') THEN c.complaint_id END) AS pending_complaints,
       COUNT(DISTINCT CASE WHEN c.status = 'Verified' THEN c.complaint_id END) AS verified_complaints,
       COUNT(DISTINCT rt.new_complaint_id) AS recurring_complaints,
       COUNT(DISTINCT c.complaint_id) AS total_assigned
FROM Departments d
LEFT JOIN Assignments a ON a.department_id = d.department_id AND a.is_active = 1
LEFT JOIN Complaints c ON c.complaint_id = a.complaint_id AND c.is_historical = 0
LEFT JOIN Repeat_Damage_Tracking rt ON rt.new_complaint_id = c.complaint_id
GROUP BY d.department_id, d.department_name
ORDER BY d.department_name;

-- 8. Average repair time in days, using only repairs that citizens verified.
SELECT d.department_name,
       AVG(julianday(rp.repair_date) - julianday(c.date_reported)) AS average_verified_repair_days
FROM Departments d
JOIN Assignments a ON a.department_id = d.department_id AND a.is_active = 1
JOIN Complaints c ON c.complaint_id = a.complaint_id
JOIN Repairs rp ON rp.complaint_id = c.complaint_id
JOIN Repair_Verification rv ON rv.repair_id = rp.repair_id
WHERE c.is_historical = 0 AND rv.verification_status = 'Verified'
GROUP BY d.department_id, d.department_name;

-- 9. Verified percentage = verified assigned live complaints / all assigned live complaints * 100.
SELECT d.department_name,
       COUNT(DISTINCT CASE WHEN c.status = 'Verified' THEN c.complaint_id END) AS verified_assigned,
       COUNT(DISTINCT c.complaint_id) AS total_assigned,
       CASE WHEN COUNT(DISTINCT c.complaint_id) = 0 THEN 0
            ELSE ROUND(100.0 * COUNT(DISTINCT CASE WHEN c.status = 'Verified' THEN c.complaint_id END)
                       / COUNT(DISTINCT c.complaint_id), 1)
       END AS verified_percentage
FROM Departments d
LEFT JOIN Assignments a ON a.department_id = d.department_id AND a.is_active = 1
LEFT JOIN Complaints c ON c.complaint_id = a.complaint_id AND c.is_historical = 0
GROUP BY d.department_id, d.department_name;

-- 10. Display the complete status history for one complaint.
SELECT h.history_id, h.complaint_id, h.old_status, h.new_status,
       h.changed_at, u.full_name AS changed_by, h.remarks
FROM Status_History h
JOIN Users u ON u.user_id = h.changed_by
WHERE h.complaint_id = :complaint_id
ORDER BY h.changed_at, h.history_id;

-- 11. Display all live high-priority complaints.
SELECT complaint_id, date_reported, severity, traffic_density,
       near_sensitive_place, previous_accident, risk_score, status, description
FROM Complaints
WHERE is_historical = 0 AND priority = 'High'
ORDER BY risk_score DESC;

-- 12. Recalculate risk score in SQL; rows with missing inputs remain NULL.
SELECT complaint_id, severity, traffic_density, near_sensitive_place, previous_accident,
       CASE WHEN severity IS NULL OR traffic_density IS NULL
                  OR near_sensitive_place IS NULL OR previous_accident IS NULL
            THEN NULL
            ELSE MIN(100, (severity * 12) + (traffic_density * 5)
                 + CASE WHEN near_sensitive_place = 1 THEN 10 ELSE 0 END
                 + CASE WHEN previous_accident = 1 THEN 15 ELSE 0 END)
       END AS recalculated_risk_score,
       CASE WHEN severity IS NULL OR traffic_density IS NULL
                  OR near_sensitive_place IS NULL OR previous_accident IS NULL
            THEN 'Not calculated'
            WHEN MIN(100, (severity * 12) + (traffic_density * 5)
                 + CASE WHEN near_sensitive_place = 1 THEN 10 ELSE 0 END
                 + CASE WHEN previous_accident = 1 THEN 15 ELSE 0 END) >= 75 THEN 'High'
            WHEN MIN(100, (severity * 12) + (traffic_density * 5)
                 + CASE WHEN near_sensitive_place = 1 THEN 10 ELSE 0 END
                 + CASE WHEN previous_accident = 1 THEN 15 ELSE 0 END) >= 50 THEN 'Medium'
            ELSE 'Low'
       END AS recalculated_priority
FROM Complaints
WHERE is_historical = 0
ORDER BY complaint_id;

-- 13. View official state/UT and national accident statistics for calendar year 2024.
SELECT state_ut, report_year, number_of_accidents,
       number_of_people_injured, number_of_people_killed, source_title
FROM Accident_Stats
WHERE report_year = 2024
ORDER BY CASE WHEN state_ut = 'India' THEN 0 ELSE 1 END, state_ut;

-- 14. Historical report points that could not be matched reliably to a road centreline.
SELECT complaint_id, source_record_id, source_ward, date_reported,
       map_latitude, map_longitude, source_location, description
FROM Complaints
WHERE is_historical = 1 AND segment_id IS NULL
ORDER BY date(date_reported);

-- 15. Show currently active department assignments.
SELECT a.assignment_id, c.complaint_id, d.department_name,
       u.full_name AS assigned_officer, a.assigned_at
FROM Assignments a
JOIN Complaints c ON c.complaint_id = a.complaint_id
JOIN Departments d ON d.department_id = a.department_id
LEFT JOIN Users u ON u.user_id = a.assigned_to_user_id
WHERE a.is_active = 1 AND c.is_historical = 0
ORDER BY a.assigned_at DESC;

-- 16. Find a previous verified repair for one new complaint using the 180-day rule.
-- The repair date (not the older complaint date) is checked against the new report date.
SELECT oldc.complaint_id AS previous_complaint_id,
       rp.repair_id AS previous_repair_id, rp.repair_date,
       rv.verification_date, newc.complaint_id AS new_complaint_id,
       newc.date_reported AS new_report_date
FROM Complaints newc
JOIN Complaints oldc ON oldc.segment_id = newc.segment_id
                    AND oldc.category_id = newc.category_id
JOIN Repairs rp ON rp.complaint_id = oldc.complaint_id
JOIN Repair_Verification rv ON rv.repair_id = rp.repair_id
WHERE newc.complaint_id = :new_complaint_id
  AND oldc.complaint_id <> newc.complaint_id
  AND oldc.is_historical = 0 AND oldc.status = 'Verified'
  AND rv.verification_status = 'Verified'
  AND date(oldc.date_reported) < date(newc.date_reported)
  AND date(rp.repair_date) >= date(newc.date_reported, '-180 days')
  AND date(rp.repair_date) < date(newc.date_reported)
  AND date(rv.verification_date) < date(newc.date_reported)
ORDER BY date(rp.repair_date) DESC
LIMIT 1;

-- 17. Delete an unused department only when no assignment references it.
-- Replace :department_id with an ID. This is a safe DELETE example for the viva.
DELETE FROM Departments
WHERE department_id = :department_id
  AND NOT EXISTS (
      SELECT 1 FROM Assignments a WHERE a.department_id = Departments.department_id
  );
