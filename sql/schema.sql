PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS hubs (
    hub_id INTEGER PRIMARY KEY AUTOINCREMENT,
    hub_code TEXT NOT NULL UNIQUE,
    hub_name TEXT NOT NULL,
    zone TEXT NOT NULL CHECK (zone IN ('North Chennai', 'South Chennai', 'Central Chennai', 'West Chennai')),
    capacity INTEGER NOT NULL CHECK (capacity > 0)
);

CREATE TABLE IF NOT EXISTS routes (
    route_id INTEGER PRIMARY KEY AUTOINCREMENT,
    route_code TEXT NOT NULL UNIQUE,
    origin_hub_id INTEGER NOT NULL,
    dest_hub_id INTEGER NOT NULL,
    distance_km REAL NOT NULL CHECK (distance_km > 0),
    sla_hours INTEGER NOT NULL CHECK (sla_hours > 0),
    FOREIGN KEY (origin_hub_id) REFERENCES hubs(hub_id) ON DELETE RESTRICT,
    FOREIGN KEY (dest_hub_id) REFERENCES hubs(hub_id) ON DELETE RESTRICT,
    CHECK (origin_hub_id != dest_hub_id)
);

CREATE TABLE IF NOT EXISTS drivers (
    driver_id INTEGER PRIMARY KEY AUTOINCREMENT,
    license_no TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'ON_LEAVE', 'INACTIVE'))
);

CREATE TABLE IF NOT EXISTS vehicles (
    vehicle_id INTEGER PRIMARY KEY AUTOINCREMENT,
    reg_no TEXT NOT NULL UNIQUE,
    vehicle_type TEXT NOT NULL CHECK (vehicle_type IN ('Mini-Van', '3-Wheeler EV', 'Box Truck')),
    capacity_kg REAL NOT NULL CHECK (capacity_kg > 0),
    driver_id INTEGER UNIQUE,
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS weather_logs (
    weather_date TEXT PRIMARY KEY,
    temp_max_c REAL,
    precipitation_mm REAL NOT NULL DEFAULT 0.0,
    weather_code INTEGER,
    is_adverse_weather INTEGER NOT NULL DEFAULT 0 CHECK (is_adverse_weather IN (0, 1))
);

CREATE TABLE IF NOT EXISTS shipments (
    shipment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    tracking_no TEXT NOT NULL UNIQUE,
    route_id INTEGER NOT NULL,
    vehicle_id INTEGER,
    weight_kg REAL NOT NULL CHECK (weight_kg > 0),
    created_at TEXT NOT NULL,
    promised_delivery TEXT NOT NULL,
    delivered_at TEXT,
    current_status TEXT NOT NULL CHECK (
        current_status IN ('BOOKED', 'AT_HUB', 'IN_TRANSIT', 'DELIVERED', 'DELAYED')
    ),
    FOREIGN KEY (route_id) REFERENCES routes(route_id) ON DELETE RESTRICT,
    FOREIGN KEY (vehicle_id) REFERENCES vehicles(vehicle_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS hub_scans (
    scan_id INTEGER PRIMARY KEY AUTOINCREMENT,
    shipment_id INTEGER NOT NULL,
    hub_id INTEGER NOT NULL,
    scan_type TEXT NOT NULL CHECK (scan_type IN ('ARRIVAL', 'DEPARTURE', 'HOLD')),
    scanned_at TEXT NOT NULL,
    FOREIGN KEY (shipment_id) REFERENCES shipments(shipment_id) ON DELETE CASCADE,
    FOREIGN KEY (hub_id) REFERENCES hubs(hub_id) ON DELETE RESTRICT,
    UNIQUE (shipment_id, hub_id, scan_type, scanned_at)
);

CREATE VIEW IF NOT EXISTS vw_stuck_shipments_48h AS
WITH latest_arrivals AS (
    SELECT
        hs.shipment_id,
        hs.hub_id,
        hs.scanned_at AS arrival_time,
        ROW_NUMBER() OVER (PARTITION BY hs.shipment_id ORDER BY hs.scanned_at DESC) AS rn
    FROM hub_scans hs
    WHERE hs.scan_type IN ('ARRIVAL', 'HOLD')
)
SELECT
    s.tracking_no,
    h.hub_code,
    h.hub_name,
    h.zone,
    la.arrival_time,
    ROUND((JULIANDAY('2026-12-12 00:00:00') - JULIANDAY(la.arrival_time)) * 24, 2) AS hours_at_hub,
    s.current_status
FROM shipments s
JOIN latest_arrivals la ON s.shipment_id = la.shipment_id AND la.rn = 1
JOIN hubs h ON la.hub_id = h.hub_id
WHERE s.current_status IN ('AT_HUB', 'DELAYED')
  AND NOT EXISTS (
      SELECT 1 FROM hub_scans dep
      WHERE dep.shipment_id = s.shipment_id
        AND dep.hub_id = la.hub_id
        AND dep.scan_type = 'DEPARTURE'
        AND dep.scanned_at > la.arrival_time
  )
  AND ((JULIANDAY('2026-12-12 00:00:00') - JULIANDAY(la.arrival_time)) * 24) > 48;
