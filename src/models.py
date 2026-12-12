from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class Hub:
    hub_code: str
    hub_name: str
    zone: str
    capacity: int


@dataclass
class Shipment:
    tracking_no: str
    route_id: int
    weight_kg: float
    created_at: str
    promised_delivery: str
    current_status: str = "BOOKED"
    delivered_at: Optional[str] = None

    def is_stuck_over_threshold(self, last_arrival: str, ref_time: str, hours: int = 48) -> bool:
        if self.current_status not in ("AT_HUB", "DELAYED"):
            return False
        arr_dt = datetime.strptime(last_arrival, "%Y-%m-%d %H:%M:%S")
        ref_dt = datetime.strptime(ref_time, "%Y-%m-%d %H:%M:%S")
        return ((ref_dt - arr_dt).total_seconds() / 3600.0) > hours
