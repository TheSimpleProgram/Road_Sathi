# RoadSathi — data sources and limitations

**Retrieval / preparation date:** 1 December 2026. The supplied source files were inspected and imported only where their fields support the database meaning.

## 1. BBMP Fix My Street historical point records

- **Supplied file:** `data/bbmp_fix_my_street.kml.gz` (compressed copy of the supplied `BBMP FIX MY STREET DATA KML.kml`).
- **Publisher/source:** BBMP Fix My Street historical export.
- **Reporting period:** the source `Open_Date` values range from 13 April 2022 to 18 June 2022; the collection is principally May–June 2022.
- **Source fields retained:** FID, Request_Id, Open_Date, Latitude, Longitude, Ward_Name, Zone, Location, Problem_De, Status, Type_of_Wo and the source photo URL where present.
- **Privacy:** complainant phone/contact details and staff contact codes are not imported.
- **Classification:** 8,526 rows explicitly identify `Type_of_Wo = Pothole`; 3,971 more rows have no work type but their problem description contains pothole wording (including common source spellings such as `Pothol`, `Pathol` and `Porthol`). These 12,497 rows are imported as historical pothole references. The 2,427 rows explicitly classified as `Road Cutting` and 1,621 other/unclassified rows are not inserted into the Pothole category.
- **Geographical matching:** each point was compared with the supplied BBMP road-centreline geometry in a metric projected coordinate system. A point is linked only when a centreline is within 20 metres. 12,179 reports match; 318 do not. The unmatched reports retain their original coordinates and have `segment_id = NULL`.
- **Use in RoadSathi:** historical map/reference evidence only. Source status is stored in `source_status`; it is not copied into the live complaint status. No historical row gets a RoadSathi user, before-photo evidence, risk score, priority, assignment, repair, verification, repeat link or status-history entry.
- **Retrieval date:** user-supplied file received 1 December 2026.

## 2. BBMP road centreline geometry

- **Supplied file:** `data/bbmp_road_centerlines.kml.gz` (compressed copy of the supplied `bbmp road data.kml`).
- **Publisher/source:** BBMP / KGIS road-centreline export supplied with this project.
- **Reporting period:** geographical reference dataset; no reporting year is stated in the supplied KML.
- **Source fields retained:** `KGISRoad_CentrelineID`, `KGISRoad_CentrelineName` (where present), `Road_Type`, `Road_Surface`, `Road_Class` and `KGISWardID`.
- **Processing:** 101,089 features had a usable source ID and line geometry. The application seed imports only 4,961 unique centreline segments used by at least one reliable pothole-point match. Segment IDs and source codes are preserved; codes are not decoded without a codebook. Unnamed features are labelled as unnamed rather than given invented street names.
- **Use in RoadSathi:** actual mapped road reference and segment midpoints for the map. Traffic density and school/hospital proximity are not included because the KML does not supply them.
- **Retrieval date:** user-supplied file received 1 December 2026.

## 3. BBMP Fix My Street ward summary CSV

- **Supplied file:** `data/bbmp_ward_summary.csv` (copy of `BBMP FIX MY STREET DATA.csv`).
- **Publisher/source:** BBMP Fix My Street summary supplied with the project.
- **Reporting period:** same historical 2022 collection as the Fix My Street KML.
- **Coverage:** 198 ward rows; `Complaints` sums to 16,545. Ward totals were cross-checked against the KML `Ward_Name` counts.
- **Use in RoadSathi:** audit / cross-check only. This is an aggregate view of the same underlying collection, not an additional set of complaint records. It is not inserted as complaint rows and no thirteenth table is added.
- **Retrieval date:** user-supplied file received 1 December 2026.

## 4. MoRTH — Road Accidents in India 2024

- **Supplied file:** `Road Accidents in India - 2024 MORTH.pdf` (the PDF is not duplicated in the application ZIP; source details and extracted values are retained in SQL and this file).
- **Publisher:** Government of India, Ministry of Road Transport and Highways, Transport Research Wing.
- **Reporting period:** calendar year 2024.
- **Official report:** https://morth.gov.in/backend/documents/uploaded/Road%20Accidents%20in%20India%20-%202024.pdf
- **Report pages used:** printed page 6 (Table 1.1, national time-series); printed pages 114–116 (Annexures 2–4: State/UT accidents, persons killed and persons injured).
- **Imported records:** 36 State/UT rows plus one India total in `Accident_Stats` (37 rows).
- **2024 India total:** 487,707 accidents; 471,441 people injured; 177,175 people killed. The individual State/UT rows sum to these totals.
- **Use in RoadSathi:** official geographical reference statistics only. These numbers are never assigned to an individual road or complaint.
- **Retrieval date:** user-supplied PDF received 1 December 2026.

## 5. OpenStreetMap and Leaflet

- **Map provider:** https://www.openstreetmap.org/
- **Leaflet quick start:** https://leafletjs.com/examples/quick-start/
- **Tile URL used:** `https://tile.openstreetmap.org/{z}/{x}/{y}.png`
- **Tile policy:** https://operations.osmfoundation.org/policies/tiles/
- **Use in RoadSathi:** display-only basemap. Database points come from the BBMP source files or a user's manually entered report location. OpenStreetMap tiles are not bulk-downloaded or copied into the project. Visible attribution is shown in the map.
- **Retrieval date:** 1 December 2026.

## 6. Project Sadak

- **Website supplied:** https://www.projectsadak.in/
- **Research / data information:** https://www.projectsadak.in/ai
- **Use in RoadSathi:** reviewed as a reference platform for geotagged pothole reports and photo-backed repair verification. No Project Sadak CSV, PDF or GeoJSON export was supplied with this project, so no Project Sadak records are imported. Its information page describes anonymised research-data sharing by request; the application does not scrape its live map or invent its records.
- **Retrieval date:** 1 December 2026 (the research information page states it was last updated 24 November 2026).

## Known gaps (intentionally left blank)

- The supplied BBMP data does not provide verified current damage conditions, actual live complaint and repair histories, independent citizen verifications, or complete historical repair evidence. Only the four local demo login identities are provided; real user registrations and operational records are not inferred from BBMP data.
- The source KML does not provide reliable traffic-density measures or school/hospital proximity. `Road_Segments.traffic_density` and `near_school_hospital` start `NULL`; the first application user reporting a live complaint supplies an assessment. The values copied to that complaint are retained as its risk inputs.
- Historical source statuses such as `Work Done`, `Resolved`, `Rejected` or `Scheduled` are preserved only as raw source text. They do not prove RoadSathi verification and are not translated to the current complaint workflow.
- No risk score is calculated for historical records because severity, traffic density, sensitive-place proximity and prior-accident inputs are not all available.
- No record is inserted into `Assignments`, `Repairs`, `Repair_Verification`, `Repeat_Damage_Tracking` or `Status_History` until the corresponding action is performed in the application.


## Local demonstration login accounts

Four demo login identities are created at first application startup at the user's request: two Citizens (`aditya`, `adi`), one Officer (`officer`) and one Admin (`admin`). Their placeholder emails use the reserved local `.local` style and are not external contacts. Passwords are hashed before being stored. These are explicitly demo login identities, not real registered citizens or government staff. No complaint, repair, verification, assignment or status-history records are created for them.
