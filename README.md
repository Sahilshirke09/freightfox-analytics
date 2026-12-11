# FreightFox – Shipment Tracking & Delivery Analytics (Case Study No. 40)

**Author:** Sahil Surendra Shirke | **Domain:** Logistics & Courier (Chennai) | **Scale:** 20 Hubs, 40,000 Shipments/Month

A modular Python 3 and SQLite backend built for **FreightFox (Chennai)** to replace manual parcel tracking with a 3NF relational database, an idempotent ETL pipeline enriched with Open-Meteo weather data, and SQL/Pandas analytics answering which shipments have been stuck at a hub for more than 48 hours.

---

## Project Structure

    freightfox-analytics/
    ├── sql/
    │   └── schema.sql               # 3NF DDL (7 tables, constraints, and vw_stuck_shipments_48h view)
    ├── src/
    │   ├── db.py                    # SQLite connection manager (PRAGMA foreign_keys = ON) & transactions
    │   ├── seed.py                  # Synthetic generator (20 Chennai hubs, 1,250+ dirty/clean shipments)
    │   ├── etl_pipeline.py          # Generator scan reader, Pandas cleaning, Open-Meteo API & UPSERT ETL
    │   ├── analytics.py             # SQL CTE/Window queries, Pandas cross-check & EXPLAIN QUERY PLAN
    │   └── app.py                   # OOP menu-driven CLI with parameterized CRUD & atomic transactions
    ├── tests/
    │   └── test_freightfox.py       # Pytest suite using in-memory SQLite fixtures
    ├── reports/                     # Saved pytest results, flake8 report, and final project report
    ├── .env.example                 # Environment configuration template (secrets excluded via .gitignore)
    └── requirements.txt             # Pinned Python dependencies

---

## Database Schema (3NF)

| Table | Purpose & Constraints |
| :--- | :--- |
| `hubs` | 20 Chennai hubs (`hub_code UNIQUE`, zone `CHECK` across North/South/Central/West Chennai) |
| `routes` | Origin-destination hub pairs (`origin_hub_id != dest_hub_id`), distance, and SLA hours |
| `drivers` | Fleet driver roster with `license_no UNIQUE` and active status checks |
| `vehicles` | Delivery fleet (`Mini-Van`, `3-Wheeler EV`, `Box Truck`) with 1:1 `driver_id UNIQUE` assignment |
| `shipments` | Core parcel tracking (`tracking_no UNIQUE`, `weight_kg > 0`, status state machine) |
| `hub_scans` | Event log (`ARRIVAL`, `DEPARTURE`, `HOLD`) eliminating repeating groups from `shipments` |
| `weather_logs` | Daily Chennai weather from Open-Meteo API keyed by `weather_date` (eliminates transitive dependency) |

---

## Setup & Run on macOS (zsh)

1. **Create and activate a virtual environment:**

       python3 -m venv venv
       source venv/bin/activate
       pip install -r requirements.txt

2. **Configure environment variables:**

       cp .env.example .env

3. **Launch the interactive CLI:**

       python -m src.app

   * **Option 1:** Initialize 3NF schema and generate synthetic data (`1,280` raw shipment rows + daily scan CSV).
   * **Option 2:** Run the re-runnable ETL pipeline (deduplicates to `1,250` rows; running twice inserts `0` duplicates).
   * **Options 3–6:** Perform parameterized CRUD operations with atomic `commit`/`rollback`.
   * **Option 7:** Query `vw_stuck_shipments_48h` (stuck `> 48` hours) and cross-check against Pandas (`261` shipments matched).
   * **Option 8:** Run CTE + `RANK()` window analysis, weather delay correlation, and before/after index `EXPLAIN QUERY PLAN`.
   * **Option 9:** Stream daily scan CSV records using the `yield` generator (`read_daily_scans_generator`).

---

## Testing & Code Quality

    # Run unit tests with in-memory SQLite fixtures
    python -m pytest -v

    # Check PEP8 compliance
    flake8 src tests --max-line-length=100

---

## Execution & Test Output

![FreightFox Analytics Output 1](reports/output_1.png)

![FreightFox Analytics Output 2](reports/output_2.png)
