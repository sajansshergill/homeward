-- Completed trips, occupancy and revenue by route and season.
CREATE OR REPLACE VIEW ${catalog}.gold.vw_trip_performance
COMMENT 'Completed trips, occupancy and revenue by route and season'
AS
WITH trip_bookings AS (
  SELECT
    t.trip_sk,
    t.trip_id,
    t.trip_code,
    t.title,
    t.trip_type,
    t.route,
    t.destination_region,
    t.season,
    t.start_date,
    CAST(t.capacity AS INT) AS capacity,
    COUNT(CASE WHEN b.status = 'COMPLETED' THEN b.booking_id END)            AS completed_bookings,
    COUNT(CASE WHEN b.status = 'CANCELLED' THEN b.booking_id END)            AS cancelled_bookings,
    SUM(CASE WHEN b.status = 'COMPLETED' THEN b.party_size ELSE 0 END)       AS completed_travelers,
    SUM(CASE WHEN b.status <> 'CANCELLED' THEN b.party_size ELSE 0 END)      AS booked_seats,
    SUM(CASE WHEN b.status = 'COMPLETED' THEN CAST(b.total_amount_usd AS DECIMAL(18, 2)) ELSE 0 END)
                                                                             AS completed_revenue_usd,
    SUM(CASE WHEN b.status <> 'CANCELLED' THEN CAST(b.total_amount_usd AS DECIMAL(18, 2)) ELSE 0 END)
                                                                             AS booked_revenue_usd
  FROM ${catalog}.gold.dim_trip t
  LEFT JOIN ${catalog}.gold.fact_booking b ON b.trip_sk = t.trip_sk
  WHERE t.trip_sk <> -1
  GROUP BY t.trip_sk, t.trip_id, t.trip_code, t.title, t.trip_type, t.route,
           t.destination_region, t.season, t.start_date, t.capacity
)
SELECT
  *,
  ROUND(CASE WHEN capacity > 0 THEN booked_seats / capacity END, 4) AS occupancy_rate,
  YEAR(CAST(start_date AS DATE)) AS trip_year
FROM trip_bookings;
