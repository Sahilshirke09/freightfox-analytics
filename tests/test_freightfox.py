import sqlite3
from pathlib import Path
import pandas as pd
import pytest
from src.db import DatabaseManager
from src.etl_pipeline import FreightETL, read_daily_scans_generator
from src.models import Shipment


@pytest.fixture
def memory_db():
    """Provides a fresh in-memory SQLite database with 3NF schema enforced."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    schema = Path("sql/schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema)
    conn.execute(
        "INSERT INTO hubs (hub_code, hub_name, zone, capacity) "
        "VALUES ('CHN-01', 'Guindy Hub', 'South Chennai', 1000)"
    )
    conn.execute(
        "INSERT INTO hubs (hub_code, hub_name, zone, capacity) "
        "VALUES ('CHN-02', 'Adyar Hub', 'South Chennai', 800)"
    )
    conn.execute(
        "INSERT INTO routes (route_code, origin_hub_id, dest_hub_id, distance_km, sla_hours) "
        "VALUES ('RT-01', 1, 2, 12.5, 24)"
    )
    conn.commit()
    yield conn
    conn.close()


def test_foreign_key_constraint_enforced(memory_db):
    with pytest.raises(sqlite3.IntegrityError):
        memory_db.execute(
            """INSERT INTO shipments
               (tracking_no, route_id, weight_kg, created_at, promised_delivery, current_status)
               VALUES ('FFX001', 999, 5.0, '2026-12-10 10:00:00',
                       '2026-12-11 10:00:00', 'BOOKED')"""
        )


def test_check_constraint_negative_weight(memory_db):
    with pytest.raises(sqlite3.IntegrityError):
        memory_db.execute(
            """INSERT INTO shipments
               (tracking_no, route_id, weight_kg, created_at, promised_delivery, current_status)
               VALUES ('FFX002', 1, -2.5, '2026-12-10 10:00:00',
                       '2026-12-11 10:00:00', 'BOOKED')"""
        )


def test_generator_streams_scans(tmp_path):
    csv_file = tmp_path / "scans.csv"
    csv_file.write_text(
        "tracking_no,hub_code,scan_type,scanned_at\n"
        "ffx100,chn-01,arrival,2026-12-10 09:00:00\n",
        encoding="utf-8",
    )
    gen = read_daily_scans_generator(csv_file)
    first = next(gen)
    assert first["tracking_no"] == "FFX100"
    assert first["hub_code"] == "CHN-01"


def test_transaction_rollback_on_error(tmp_path):
    db = DatabaseManager(tmp_path / "rollback_test.db")
    db.init_schema(Path("sql/schema.sql"))
    with pytest.raises(sqlite3.IntegrityError):
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO hubs (hub_code, hub_name, zone, capacity) "
                "VALUES ('CHN-99', 'Test Hub', 'South Chennai', 500)"
            )
            # Trigger FK failure inside same transaction -> must roll back hub insert too
            conn.execute(
                "INSERT INTO routes (route_code, origin_hub_id, dest_hub_id, distance_km, sla_hours) "
                "VALUES ('RT-BAD', 1, 999, 10.0, 24)"
            )
    with db.get_connection() as conn:
        count = conn.execute("SELECT COUNT(*) FROM hubs").fetchone()[0]
    assert count == 0


def test_etl_idempotency_no_duplicates(tmp_path, monkeypatch):
    db = DatabaseManager(tmp_path / "etl_test.db")
    db.init_schema(Path("sql/schema.sql"))
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO hubs (hub_code, hub_name, zone, capacity) "
            "VALUES ('CHN-01', 'Guindy Hub', 'South Chennai', 1000)"
        )
        conn.execute(
            "INSERT INTO hubs (hub_code, hub_name, zone, capacity) "
            "VALUES ('CHN-02', 'Adyar Hub', 'South Chennai', 800)"
        )
        conn.execute(
            "INSERT INTO routes (route_code, origin_hub_id, dest_hub_id, distance_km, sla_hours) "
            "VALUES ('RT-01', 1, 2, 12.5, 24)"
        )

    raw_csv = tmp_path / "raw.csv"
    pd.DataFrame([
        {
            "tracking_no": "ffx500", "route_id": 1, "vehicle_id": None,
            "hub_name_raw": " guindy hub ", "weight_kg": 4.5,
            "created_at": "2026-12-08 10:00:00", "promised_delivery": "2026-12-09 22:00:00",
            "delivered_at": None, "current_status": "AT_HUB",
        },
        {
            "tracking_no": "FFX500", "route_id": 1, "vehicle_id": None,
            "hub_name_raw": "Guindy Hub", "weight_kg": 4.5,
            "created_at": "2026-12-08 10:00:00", "promised_delivery": "2026-12-09 22:00:00",
            "delivered_at": None, "current_status": "AT_HUB",
        },
    ]).to_csv(raw_csv, index=False)

    scan_dir = tmp_path / "scans"
    scan_dir.mkdir()
    (scan_dir / "s1.csv").write_text(
        "tracking_no,hub_code,scan_type,scanned_at\nFFX500,CHN-01,ARRIVAL,2026-12-08 11:00:00\n",
        encoding="utf-8",
    )

    etl = FreightETL(db)
    monkeypatch.setattr(
        etl,
        "fetch_chennai_weather",
        lambda: pd.DataFrame([{
            "weather_date": "2026-12-08", "temp_max_c": 30.0,
            "precipitation_mm": 0.0, "weather_code": 1, "is_adverse_weather": 0,
        }]),
    )
    etl.run(raw_csv, scan_dir)
    etl.run(raw_csv, scan_dir)  # Second run must create 0 duplicates

    with db.get_connection() as conn:
        ship_cnt = conn.execute("SELECT COUNT(*) FROM shipments").fetchone()[0]
        scan_cnt = conn.execute("SELECT COUNT(*) FROM hub_scans").fetchone()[0]
    assert ship_cnt == 1
    assert scan_cnt == 1


def test_shipment_model_stuck_check():
    s = Shipment("FFX777", 1, 3.2, "2026-12-01 10:00:00", "2026-12-02 22:00:00", "AT_HUB")
    assert s.is_stuck_over_threshold("2026-12-01 12:00:00", "2026-12-04 00:00:00") is True
