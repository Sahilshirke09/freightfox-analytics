import logging
import os
import sqlite3
from pathlib import Path
from dotenv import load_dotenv
from src.analytics import FreightAnalytics
from src.db import DatabaseManager
from src.etl_pipeline import FreightETL, read_daily_scans_generator
from src.seed import seed_database

load_dotenv()
Path("logs").mkdir(exist_ok=True)
logging.basicConfig(
    filename=os.getenv("LOG_FILE", "logs/freightfox.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


class FreightFoxCLI:
    """Menu-driven CLI for FreightFox shipment tracking and analytics."""

    def __init__(self):
        self.db = DatabaseManager(Path(os.getenv("DB_PATH", "data/freightfox.db")))
        self.analytics = FreightAnalytics(self.db)

    def create_shipment(self) -> None:
        trk = input("Tracking No (e.g. FFX999001): ").strip().upper()
        route_id = int(input("Route ID (1-40): "))
        weight = float(input("Weight (kg): "))
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO shipments
                   (tracking_no, route_id, weight_kg, created_at,
                    promised_delivery, current_status)
                   VALUES (?, ?, ?, datetime('now'), datetime('now', '+36 hours'), 'BOOKED')""",
                (trk, route_id, weight),
            )
        print(f"Shipment {trk} committed.")

    def read_shipment(self) -> None:
        trk = input("Enter Tracking No: ").strip().upper()
        with self.db.get_connection() as conn:
            row = conn.execute("SELECT * FROM shipments WHERE tracking_no = ?", (trk,)).fetchone()
        print(dict(row) if row else "Shipment not found.")

    def update_status_with_scan(self) -> None:
        trk = input("Tracking No: ").strip().upper()
        hub_code = input("Hub Code (e.g. CHN-01): ").strip().upper()
        new_status = input("New Status (AT_HUB/IN_TRANSIT/DELIVERED/DELAYED): ").strip().upper()
        with self.db.transaction() as conn:
            ship = conn.execute(
                "SELECT shipment_id FROM shipments WHERE tracking_no = ?", (trk,)
            ).fetchone()
            hub = conn.execute(
                "SELECT hub_id FROM hubs WHERE hub_code = ?", (hub_code,)
            ).fetchone()
            if not ship or not hub:
                raise ValueError("Invalid tracking number or hub code — rolling back.")
            conn.execute(
                "UPDATE shipments SET current_status = ? WHERE shipment_id = ?",
                (new_status, ship["shipment_id"]),
            )
            conn.execute(
                """INSERT INTO hub_scans (shipment_id, hub_id, scan_type, scanned_at)
                   VALUES (?, ?, 'ARRIVAL', datetime('now'))""",
                (ship["shipment_id"], hub["hub_id"]),
            )
        print(f"Updated {trk} -> {new_status} and logged scan atomically.")

    def delete_shipment(self) -> None:
        trk = input("Tracking No to delete: ").strip().upper()
        with self.db.transaction() as conn:
            cur = conn.execute("DELETE FROM shipments WHERE tracking_no = ?", (trk,))
        print(f"Deleted {cur.rowcount} record(s).")

    def run(self) -> None:
        while True:
            print("\n=== FreightFox Chennai CLI ===")
            print("1. Init DB & Seed Synthetic Data (1,250 rows)")
            print("2. Run Re-runnable ETL Pipeline (Weather + Pandas + Generator)")
            print("3. Create Shipment (CRUD - Create)")
            print("4. View Shipment (CRUD - Read)")
            print("5. Update Status & Log Scan (CRUD - Update + Transaction)")
            print("6. Delete Shipment (CRUD - Delete)")
            print("7. Answer Business Question: Stuck > 48h (SQL View vs Pandas)")
            print("8. Run SQL Window/CTE, Weather Impact & Index EXPLAIN Benchmark")
            print("9. Stream Daily Scan File via Generator (Preview 5 rows)")
            print("0. Exit")
            choice = input("Select option: ").strip()
            try:
                if choice == "1":
                    self.db.init_schema(Path("sql/schema.sql"))
                    seed_database(
                        self.db, Path("data/raw_shipments.csv"), Path("data/daily_scans")
                    )
                    print("Database initialized and seeded.")
                elif choice == "2":
                    FreightETL(self.db).run(
                        Path("data/raw_shipments.csv"), Path("data/daily_scans")
                    )
                    print("ETL completed cleanly (re-runnable, 0 duplicates).")
                elif choice == "3":
                    self.create_shipment()
                elif choice == "4":
                    self.read_shipment()
                elif choice == "5":
                    self.update_status_with_scan()
                elif choice == "6":
                    self.delete_shipment()
                elif choice == "7":
                    sql_df = self.analytics.get_stuck_shipments_sql()
                    pd_df = self.analytics.get_stuck_shipments_pandas()
                    print(f"\nSQL View Count: {len(sql_df)} | Pandas Count: {len(pd_df)}")
                    print(sql_df.head(10).to_string(index=False))
                elif choice == "8":
                    print("\n--- Zone Delay Ranking (CTE + Window) ---")
                    print(self.analytics.window_and_cte_report().head(8).to_string(index=False))
                    print("\n--- Weather Impact on Delays ---")
                    print(self.analytics.weather_delay_impact().to_string(index=False))
                    print("\n--- Index EXPLAIN QUERY PLAN ---")
                    print(self.analytics.benchmark_index())
                elif choice == "9":
                    gen = read_daily_scans_generator(
                        Path("data/daily_scans/scans_2026_12_11.csv")
                    )
                    for _ in range(5):
                        print(next(gen))
                elif choice == "0":
                    break
            except (sqlite3.Error, ValueError) as exc:
                print(f"Operation failed safely (rolled back): {exc}")


if __name__ == "__main__":
    FreightFoxCLI().run()
