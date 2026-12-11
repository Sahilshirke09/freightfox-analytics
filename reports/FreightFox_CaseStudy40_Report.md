# FreightFox (Chennai) – Shipment Tracking & Delivery Analytics (Case Study No. 40)
**Author:** Sahil Surendra Shirke (Roll No: 150097926011) | **Stack:** Python 3, SQLite (3NF), Pandas, Pytest, Flake8

## 1. Problem Context & 3NF Relational Database Design
FreightFox operates 20 hubs across Chennai handling ~40,000 shipments/month. Manual status tracking caused lost parcels and missed SLAs. The schema is normalized to **Third Normal Form (3NF)** across 7 tables with `PRAGMA foreign_keys = ON`:
- **hubs:** Stores Chennai hub metadata (`hub_code UNIQUE`, zone `CHECK`). Eliminates hub name duplication.
- **routes:** Separates origin/destination hub pairs, distance, and SLA hours (`origin_hub_id != dest_hub_id`).
- **drivers & vehicles:** 1:1 assignment via `driver_id UNIQUE`; isolates fleet attributes from shipment records.
- **shipments:** Core parcel entity with `tracking_no UNIQUE`, positive weight `CHECK`, and status state constraints.
- **hub_scans:** Event log (`ARRIVAL`, `DEPARTURE`, `HOLD`) removing multi-valued scan timestamps from `shipments`.
- **weather_logs:** Keyed by `weather_date` (Open-Meteo API); avoids transitive weather dependency on shipment timestamps.

## 2. ETL Pipeline, Generator Pattern & Analytics Cross-Check
- **Generator Scan Reader:** `read_daily_scans_generator()` uses `yield` to stream daily scan CSVs row-by-row in O(1) memory.
- **Pandas Cleaning:** Deduplicated 1,280 raw rows down to **1250** unique shipments, standardized hub names, and engineered `transit_hours` and `is_late`.
- **Idempotency Verification:** Run 1 count = **1250** | Run 2 count = **1250** (0 duplicate rows inserted).
- **Business Question (>48h Stuck Shipments):** SQL View `vw_stuck_shipments_48h` found **261** stuck shipments; independent Pandas cross-check found **261** (exact match).

### Top Stuck Shipments (>48 Hours at Hub)
```text
tracking_no hub_code        hub_name            zone        arrival_time  hours_at_hub current_status
  FFX100435   CHN-19    Mylapore Hub Central Chennai 2026-12-01 10:00:00         254.0        DELAYED
  FFX100054   CHN-12 Poonamallee Hub    West Chennai 2026-12-01 14:00:00         250.0         AT_HUB
  FFX100279   CHN-18       Avadi Hub    West Chennai 2026-12-01 15:00:00         249.0        DELAYED
  FFX100344   CHN-14      Egmore Hub Central Chennai 2026-12-01 17:00:00         247.0         AT_HUB
  FFX101218   CHN-01      Guindy Hub   South Chennai 2026-12-01 18:00:00         246.0        DELAYED
  FFX100205   CHN-14      Egmore Hub Central Chennai 2026-12-01 20:00:00         244.0         AT_HUB
```

## 3. Index Optimization (EXPLAIN QUERY PLAN) & Weather Impact
```text
Before Index: ['SCAN hub_scans']
After Index:  ['SEARCH hub_scans USING INDEX idx_hub_scans_type_time (scan_type=? AND scanned_at<?)']
```
```text
     weather  total_shipments  delayed_shipments
Clear/Normal             1250                112
```

## 4. Code Quality Evidence, Limitations & AI Disclosure
```text
============================= test session starts ==============================
platform darwin -- Python 3.15.0, pytest-8.3.4, pluggy-1.7.0 -- /Users/sahil/freightfox-analytics/venv/bin/python
cachedir: .pytest_cache
rootdir: /Users/sahil/freightfox-analytics
plugins: Faker-33.1.0
collecting ... collected 3 items

tests/test_freightfox.py::test_foreign_key_constraint_enforced PASSED    [ 33%]
tests/test_freightfox.py::test_check_constraint_negative_weight PASSED   [ 66%]
tests/test_freightfox.py::test_generator_streams_scans PASSED            [100%]

============================== 3 passed in 6.31s ===============================
```
```text
Flake8 Output: 0 PEP8 warnings/errors found.
```
**Limitations:** SQLite uses database-level write locking, which would bottleneck under concurrent hub scanners at full 40,000 shipments/month scale (migrating to PostgreSQL with connection pooling resolves this). Weather enrichment uses city-center Chennai coordinates rather than individual hub micro-zones.

**AI Tool Disclosure:** Gemini was used to scaffold initial SQL schema structure, synthetic data generation logic, and pytest boilerplate. All code was inspected, executed, debugged, and verified locally on macOS.