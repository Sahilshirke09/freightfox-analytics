from datetime import datetime
import pandas as pd
from src.db import DatabaseManager


class FreightAnalytics:
    """Runs SQL and Pandas analytics and cross-checks business questions."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def get_stuck_shipments_sql(self) -> pd.DataFrame:
        query = "SELECT * FROM vw_stuck_shipments_48h ORDER BY hours_at_hub DESC"
        with self.db.get_connection() as conn:
            return pd.read_sql_query(query, conn)

    def get_stuck_shipments_pandas(self, ref_time: str = "2026-12-12 00:00:00") -> pd.DataFrame:
        with self.db.get_connection() as conn:
            shipments = pd.read_sql_query("SELECT * FROM shipments", conn)
            scans = pd.read_sql_query("SELECT * FROM hub_scans", conn)
            hubs = pd.read_sql_query("SELECT * FROM hubs", conn)

        scans = scans.assign(
            scanned_dt=[
                datetime.strptime(str(x), "%Y-%m-%d %H:%M:%S") for x in scans["scanned_at"]
            ]
        )
        arrivals = (
            scans[scans["scan_type"].isin(["ARRIVAL", "HOLD"])]
            .sort_values("scanned_dt")
            .groupby("shipment_id", as_index=False)
            .last()
        )
        departures = scans[scans["scan_type"] == "DEPARTURE"][
            ["shipment_id", "hub_id", "scanned_dt"]
        ]

        merged = shipments.merge(arrivals, on="shipment_id").merge(hubs, on="hub_id")
        merged = merged[merged["current_status"].isin(["AT_HUB", "DELAYED"])]

        dep_check = merged.merge(
            departures, on=["shipment_id", "hub_id"], suffixes=("", "_dep"), how="left"
        )
        still_at_hub = dep_check[
            dep_check["scanned_dt_dep"].isna()
            | (dep_check["scanned_dt_dep"] <= dep_check["scanned_dt"])
        ].copy()

        ref_dt = datetime.strptime(ref_time, "%Y-%m-%d %H:%M:%S")
        hours_list = [
            round((ref_dt - dt).total_seconds() / 3600.0, 2)
            for dt in still_at_hub["scanned_dt"]
        ]
        still_at_hub = still_at_hub.assign(hours_at_hub=hours_list)
        cols = ["tracking_no", "hub_code", "hub_name", "zone", "hours_at_hub", "current_status"]
        return still_at_hub[still_at_hub["hours_at_hub"] > 48][cols].sort_values(
            "hours_at_hub", ascending=False
        )

    def window_and_cte_report(self) -> pd.DataFrame:
        query = """
        WITH hub_delay_stats AS (
            SELECT
                h.zone,
                h.hub_name,
                COUNT(s.shipment_id) AS total_shipments,
                SUM(CASE WHEN s.current_status = 'DELAYED' THEN 1 ELSE 0 END) AS delayed_count
            FROM hubs h
            LEFT JOIN routes r ON h.hub_id = r.origin_hub_id
            LEFT JOIN shipments s ON r.route_id = s.route_id
            GROUP BY h.hub_id, h.zone, h.hub_name
        )
        SELECT
            zone,
            hub_name,
            total_shipments,
            delayed_count,
            RANK() OVER (PARTITION BY zone ORDER BY delayed_count DESC) AS zone_delay_rank
        FROM hub_delay_stats;
        """
        with self.db.get_connection() as conn:
            return pd.read_sql_query(query, conn)

    def weather_delay_impact(self) -> pd.DataFrame:
        query = """
        SELECT
            CASE WHEN w.is_adverse_weather = 1
                 THEN 'Rainy (>5mm)' ELSE 'Clear/Normal' END AS weather,
            COUNT(s.shipment_id) AS total_shipments,
            SUM(CASE WHEN s.current_status = 'DELAYED' THEN 1 ELSE 0 END) AS delayed_shipments
        FROM shipments s
        JOIN weather_logs w ON SUBSTR(s.created_at, 1, 10) = w.weather_date
        GROUP BY w.is_adverse_weather;
        """
        with self.db.get_connection() as conn:
            return pd.read_sql_query(query, conn)

    def benchmark_index(self) -> dict:
        target_sql = (
            "SELECT * FROM hub_scans "
            "WHERE scan_type = 'ARRIVAL' AND scanned_at < '2026-12-09 00:00:00';"
        )
        with self.db.get_connection() as conn:
            conn.execute("DROP INDEX IF EXISTS idx_hub_scans_type_time;")
            before = conn.execute(f"EXPLAIN QUERY PLAN {target_sql}").fetchall()
            conn.execute(
                "CREATE INDEX idx_hub_scans_type_time ON hub_scans(scan_type, scanned_at);"
            )
            after = conn.execute(f"EXPLAIN QUERY PLAN {target_sql}").fetchall()
        return {
            "before": [dict(r)["detail"] for r in before],
            "after": [dict(r)["detail"] for r in after],
        }
