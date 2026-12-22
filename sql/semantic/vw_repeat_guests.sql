-- Share of guests who booked again within 24 months.
CREATE OR REPLACE VIEW ${catalog}.gold.vw_repeat_guests
COMMENT 'Share of guests who booked again within 24 months of a previous booking'
AS
WITH bookings AS (
  SELECT
    d.traveler_key,
    b.booking_id,
    CAST(dd.full_date AS DATE) AS booked_date
  FROM ${catalog}.gold.fact_booking b
  JOIN ${catalog}.gold.dim_traveler d ON d.traveler_sk = b.traveler_sk
  JOIN ${catalog}.gold.dim_date dd ON dd.date_key = b.booked_date_key
  WHERE b.status <> 'CANCELLED'
    AND d.traveler_key <> 'UNKNOWN'
),
sequenced AS (
  SELECT
    traveler_key,
    booking_id,
    booked_date,
    LEAD(booked_date) OVER (PARTITION BY traveler_key ORDER BY booked_date, booking_id) AS next_booked_date
  FROM bookings
),
guests AS (
  SELECT
    traveler_key,
    MIN(booked_date) AS first_booked_date,
    COUNT(*) AS booking_count,
    MAX(CASE
          WHEN next_booked_date IS NOT NULL
           AND next_booked_date <= add_months(booked_date, 24)
          THEN 1 ELSE 0
        END) AS repeated_within_24_months
  FROM sequenced
  GROUP BY traveler_key
)
SELECT
  YEAR(first_booked_date)                                         AS cohort_year,
  COUNT(*)                                                        AS guests,
  SUM(repeated_within_24_months)                                  AS repeat_guests,
  ROUND(SUM(repeated_within_24_months) / COUNT(*), 4)             AS repeat_guest_share,
  ROUND(AVG(booking_count), 2)                                    AS avg_bookings_per_guest
FROM guests
GROUP BY YEAR(first_booked_date);
