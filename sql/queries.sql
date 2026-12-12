-- 1. Join & Aggregate Query: Shipment volume and delay count per Chennai hub
SELECT
    h.hub_code,
    h.hub_name,
    h.zone,
    COUNT(s.shipment_id) AS total_shipments,
    SUM(CASE WHEN s.current_status = 'DELAYED' THEN 1 ELSE 0 END) AS delayed_shipments
FROM hubs h
LEFT JOIN routes r ON h.hub_id = r.origin_hub_id
LEFT JOIN shipments s ON r.route_id = s.route_id
GROUP BY h.hub_id, h.hub_code, h.hub_name, h.zone
ORDER BY delayed_shipments DESC;

-- 2. CTE + Window Function (RANK): Rank hubs by delays within each Chennai zone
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

-- 3. Business Question View (> 48 hours stuck at a hub)
SELECT * FROM vw_stuck_shipments_48h ORDER BY hours_at_hub DESC;

-- 4. Index Optimization & EXPLAIN QUERY PLAN Comparison
DROP INDEX IF EXISTS idx_hub_scans_type_time;
EXPLAIN QUERY PLAN
SELECT * FROM hub_scans WHERE scan_type = 'ARRIVAL' AND scanned_at < '2026-12-09 00:00:00';

CREATE INDEX idx_hub_scans_type_time ON hub_scans(scan_type, scanned_at);
EXPLAIN QUERY PLAN
SELECT * FROM hub_scans WHERE scan_type = 'ARRIVAL' AND scanned_at < '2026-12-09 00:00:00';
