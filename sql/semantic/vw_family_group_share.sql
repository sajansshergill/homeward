-- Family and group bookings versus solo travel over time.
CREATE OR REPLACE VIEW ${catalog}.gold.vw_family_group_share
COMMENT 'Family and group bookings compared with solo and couple travel by month'
AS
SELECT
  dd.year_month,
  dd.year,
  dd.month,
  COUNT(*)                                                                   AS bookings,
  SUM(CASE WHEN b.party_category IN ('FAMILY', 'GROUP') THEN 1 ELSE 0 END)   AS family_group_bookings,
  SUM(CASE WHEN b.party_category = 'FAMILY' THEN 1 ELSE 0 END)               AS family_bookings,
  SUM(CASE WHEN b.party_category = 'GROUP' THEN 1 ELSE 0 END)                AS group_bookings,
  SUM(CASE WHEN b.party_category = 'COUPLE' THEN 1 ELSE 0 END)               AS couple_bookings,
  SUM(CASE WHEN b.party_category = 'SOLO' THEN 1 ELSE 0 END)                 AS solo_bookings,
  ROUND(SUM(CASE WHEN b.party_category IN ('FAMILY', 'GROUP') THEN 1 ELSE 0 END) / COUNT(*), 4)
                                                                             AS family_group_share,
  SUM(CASE WHEN b.party_category IN ('FAMILY', 'GROUP')
           THEN CAST(b.total_amount_usd AS DECIMAL(18, 2)) ELSE 0 END)       AS family_group_revenue_usd,
  SUM(CAST(b.total_amount_usd AS DECIMAL(18, 2)))                            AS revenue_usd
FROM ${catalog}.gold.fact_booking b
JOIN ${catalog}.gold.dim_date dd ON dd.date_key = b.booked_date_key
WHERE b.status <> 'CANCELLED'
GROUP BY dd.year_month, dd.year, dd.month;
