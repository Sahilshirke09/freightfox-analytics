import random
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd
from faker import Faker
from src.db import DatabaseManager

fake = Faker("en_IN")
random.seed(42)

CHENNAI_LOCALITIES = [
    ("Guindy", "South Chennai"), ("Ambattur", "West Chennai"),
    ("T. Nagar", "Central Chennai"), ("Adyar", "South Chennai"),
    ("Anna Nagar", "Central Chennai"), ("Tambaram", "South Chennai"),
    ("Velachery", "South Chennai"), ("Perambur", "North Chennai"),
    ("Sholinganallur", "South Chennai"), ("Porur", "West Chennai"),
    ("Royapuram", "North Chennai"), ("Poonamallee", "West Chennai"),
    ("Chromepet", "South Chennai"), ("Egmore", "Central Chennai"),
    ("Thiruvottiyur", "North Chennai"), ("Madhavaram", "North Chennai"),
    ("Vadapalani", "Central Chennai"), ("Avadi", "West Chennai"),
    ("Mylapore", "Central Chennai"), ("Sriperumbudur", "West Chennai"),
]


def seed_database(db: DatabaseManager, raw_csv_path: Path, scan_dir: Path) -> None:
    """Seeds master tables and creates synthetic dirty shipment + scan files."""
    with db.transaction() as conn:
        for idx, (name, zone) in enumerate(CHENNAI_LOCALITIES, start=1):
            conn.execute(
                """INSERT OR IGNORE INTO hubs (hub_code, hub_name, zone, capacity)
                   VALUES (?, ?, ?, ?)""",
                (f"CHN-{idx:02d}", f"{name} Hub", zone, random.randint(500, 2000)),
            )

        for idx in range(1, 31):
            conn.execute(
                """INSERT OR IGNORE INTO drivers (license_no, full_name, phone, status)
                   VALUES (?, ?, ?, ?)""",
                (f"TN01-2026-{1000 + idx}", fake.name(), fake.phone_number(), "ACTIVE"),
            )
            v_type = random.choice(["Mini-Van", "3-Wheeler EV", "Box Truck"])
            cap = {"3-Wheeler EV": 500.0, "Mini-Van": 1200.0, "Box Truck": 4500.0}[v_type]
            conn.execute(
                """INSERT OR IGNORE INTO vehicles (reg_no, vehicle_type, capacity_kg, driver_id)
                   VALUES (?, ?, ?, ?)""",
                (f"TN-01-FF-{2000 + idx}", v_type, cap, idx),
            )

        for idx in range(1, 41):
            orig = random.randint(1, 20)
            dest = random.choice([h for h in range(1, 21) if h != orig])
            dist = round(random.uniform(6.0, 48.0), 1)
            conn.execute(
                """INSERT OR IGNORE INTO routes
                   (route_code, origin_hub_id, dest_hub_id, distance_km, sla_hours)
                   VALUES (?, ?, ?, ?, ?)""",
                (f"RT-CHN-{idx:02d}", orig, dest, dist, random.choice([24, 36, 48])),
            )

    base_time = datetime(2026, 12, 1, 8, 0, 0)
    records = []
    scan_rows = []
    hub_variants = [
        "Guindy Hub", " guindy hub ", "GUINDY HUB",
        "Ambattur Hub", "Tambaram Hub", "Madhavaram Hub",
    ]

    for i in range(1, 1251):
        trk = f"FFX{100000 + i}"
        route_id = random.randint(1, 40)
        veh_id = random.randint(1, 30)
        created = base_time + timedelta(hours=random.randint(0, 230))
        promised = created + timedelta(hours=36)
        status = random.choices(
            ["DELIVERED", "AT_HUB", "IN_TRANSIT", "DELAYED"],
            weights=[0.72, 0.12, 0.08, 0.08],
        )[0]

        if status == "DELIVERED":
            delivered = (created + timedelta(hours=random.randint(12, 60))).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        else:
            delivered = None

        records.append({
            "tracking_no": trk,
            "route_id": route_id,
            "vehicle_id": veh_id,
            "hub_name_raw": random.choice(hub_variants),
            "weight_kg": round(random.uniform(0.5, 45.0), 2),
            "created_at": created.strftime("%Y-%m-%d %H:%M:%S"),
            "promised_delivery": promised.strftime("%Y-%m-%d %H:%M:%S"),
            "delivered_at": delivered,
            "current_status": status,
        })

        arrival_dt = created + timedelta(hours=2)
        scan_rows.append({
            "tracking_no": trk,
            "hub_code": f"CHN-{random.randint(1, 20):02d}",
            "scan_type": "ARRIVAL",
            "scanned_at": arrival_dt.strftime("%Y-%m-%d %H:%M:%S"),
        })
        if status == "DELIVERED":
            scan_rows.append({
                "tracking_no": trk,
                "hub_code": f"CHN-{random.randint(1, 20):02d}",
                "scan_type": "DEPARTURE",
                "scanned_at": (arrival_dt + timedelta(hours=6)).strftime("%Y-%m-%d %H:%M:%S"),
            })

    records.extend(records[:30])
    raw_csv_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(records).to_csv(raw_csv_path, index=False)

    scan_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(scan_rows).to_csv(scan_dir / "scans_2026_12_11.csv", index=False)
