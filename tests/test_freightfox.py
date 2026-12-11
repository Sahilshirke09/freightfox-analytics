import sqlite3
from pathlib import Path
import pytest
from src.etl_pipeline import read_daily_scans_generator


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
