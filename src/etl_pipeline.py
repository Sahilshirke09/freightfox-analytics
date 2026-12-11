import csv
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Generator
import pandas as pd
import requests
from dotenv import load_dotenv
from src.db import DatabaseManager

load_dotenv()
logger = logging.getLogger(__name__)


def read_daily_scans_generator(scan_file: Path) -> Generator[Dict[str, str], None, None]:
    """Special Requirement: Memory-efficient generator yielding daily hub scan records."""
    with Path(scan_file).open(mode="r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            yield {
                "tracking_no": row["tracking_no"].strip().upper(),
                "hub_code": row["hub_code"].strip().upper(),
                "scan_type": row["scan_type"].strip().upper(),
                "scanned_at": row["scanned_at"].strip(),
            }


class FreightETL:
    """Re-runnable ETL pipeline for shipments, daily scans, and Open-Meteo weather."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def fetch_chennai_weather(self) -> pd.DataFrame:
        """Extracts daily weather from Open-Meteo API for Chennai."""
        url = os.getenv("OPEN_METEO_URL", "https://api.open-meteo.com/v1/forecast")
        params = {
            "latitude": float(os.getenv("CHENNAI_LAT", "13.0827")),
            "longitude": float(os.getenv("CHENNAI_LON", "80.2707")),
            "daily": "temperature_2m_max,precipitation_sum,weather_code",
            "past_days": 14,
            "forecast_days": 1,
            "timezone": "Asia/Kolkata",
        }
        try:
            resp = requests.get(url, params=params, timeout=10)
            resp.raise_for_status()
            daily = resp.json()["daily"]
            precip = [float(p) if p is not None else 0.0 for p in daily["precipitation_sum"]]
            df = pd.DataFrame({
                "weather_date": daily["time"],
                "temp_max_c": daily["temperature_2m_max"],
                "precipitation_mm": precip,
                "weather_code": daily["weather_code"],
                "is_adverse_weather": [1 if p > 5.0 else 0 for p in precip],
            })
            logger.info("Fetched %d weather records from Open-Meteo API", len(df))
            return df
        except Exception as exc:
            logger.warning("Open-Meteo unreachable (%s); using synthetic fallback.", exc)
            return pd.DataFrame([{
                "weather_date": "2026-12-10",
                "temp_max_c": 30.5,
                "precipitation_mm": 14.2,
                "weather_code": 61,
                "is_adverse_weather": 1,
            }])

    def clean_shipments(self, raw_csv: Path) -> pd.DataFrame:
        """Cleans raw shipment CSV and engineers transit & delay features."""
        df = pd.read_csv(raw_csv)
        initial_count = len(df)

        df = df.assign(
            tracking_no=[str(x).strip().upper() for x in df["tracking_no"]],
            hub_name_clean=[str(x).strip().title() for x in df["hub_name_raw"]],
        )
        df = df.drop_duplicates(subset=["tracking_no"], keep="first").copy()

        transit_hours = []
        is_late = []
        for created_s, promised_s, delivered_s in zip(
            df["created_at"], df["promised_delivery"], df["delivered_at"]
        ):
            c_dt = datetime.strptime(str(created_s), "%Y-%m-%d %H:%M:%S")
            p_dt = datetime.strptime(str(promised_s), "%Y-%m-%d %H:%M:%S")
            if pd.isna(delivered_s) or not str(delivered_s).strip():
                transit_hours.append(None)
                is_late.append(False)
            else:
                d_dt = datetime.strptime(str(delivered_s), "%Y-%m-%d %H:%M:%S")
                transit_hours.append(round((d_dt - c_dt).total_seconds() / 3600.0, 2))
                is_late.append(d_dt > p_dt)

        df = df.assign(
            shipment_date=[str(x)[:10] for x in df["created_at"]],
            transit_hours=transit_hours,
            is_late=is_late,
        )
        logger.info(
            "Cleaned shipments: %d raw -> %d unique (removed %d duplicates)",
            initial_count, len(df), initial_count - len(df),
        )
        return df

    def run(self, raw_csv: Path, scan_dir: Path) -> None:
        weather_df = self.fetch_chennai_weather()
        shipments_df = self.clean_shipments(raw_csv)

        with self.db.transaction() as conn:
            for row in weather_df.itertuples(index=False):
                conn.execute(
                    """INSERT INTO weather_logs
                       (weather_date, temp_max_c, precipitation_mm,
                        weather_code, is_adverse_weather)
                       VALUES (?, ?, ?, ?, ?)
                       ON CONFLICT(weather_date) DO UPDATE SET
                           temp_max_c=excluded.temp_max_c,
                           precipitation_mm=excluded.precipitation_mm,
                           is_adverse_weather=excluded.is_adverse_weather""",
                    (
                        row.weather_date, row.temp_max_c, row.precipitation_mm,
                        int(row.weather_code), int(row.is_adverse_weather),
                    ),
                )

            for row in shipments_df.itertuples(index=False):
                conn.execute(
                    """INSERT OR IGNORE INTO shipments
                       (tracking_no, route_id, vehicle_id, weight_kg, created_at,
                        promised_delivery, delivered_at, current_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        row.tracking_no, int(row.route_id), int(row.vehicle_id),
                        float(row.weight_kg), row.created_at, row.promised_delivery,
                        None if pd.isna(row.delivered_at) else str(row.delivered_at),
                        row.current_status,
                    ),
                )

            hub_map = dict(conn.execute("SELECT hub_code, hub_id FROM hubs").fetchall())
            ship_map = dict(
                conn.execute("SELECT tracking_no, shipment_id FROM shipments").fetchall()
            )

            loaded_scans = 0
            for scan_file in sorted(Path(scan_dir).glob("*.csv")):
                for scan in read_daily_scans_generator(scan_file):
                    s_id = ship_map.get(scan["tracking_no"])
                    h_id = hub_map.get(scan["hub_code"])
                    if s_id and h_id:
                        cur = conn.execute(
                            """INSERT OR IGNORE INTO hub_scans
                               (shipment_id, hub_id, scan_type, scanned_at)
                               VALUES (?, ?, ?, ?)""",
                            (s_id, h_id, scan["scan_type"], scan["scanned_at"]),
                        )
                        loaded_scans += cur.rowcount

            logger.info("ETL completed. New hub scans inserted: %d", loaded_scans)
