-- Control totals computed inside the legacy systems, independently of the
-- extraction path. The extractor runs the same queries and stores the results
-- in each manifest; reconciliation compares them with the landed data.
-- Columns: grp (currency|month), metric, val, cnt.

-- ---------------------------------------------------------------------------
-- Oracle: bookings (run as the HOMEWARD schema owner)
-- ---------------------------------------------------------------------------
SELECT UPPER(TRIM(currency)) || '|' || TO_CHAR(booked_on, 'YYYY-MM') AS grp,
       'total_amount' AS metric,
       SUM(total_amount) AS val,
       COUNT(*) AS cnt
FROM bookings
GROUP BY UPPER(TRIM(currency)) || '|' || TO_CHAR(booked_on, 'YYYY-MM')
ORDER BY 1;

SELECT 'ACTIVE' AS grp,
       'bookings' AS metric,
       COUNT(*) AS val,
       COUNT(*) AS cnt
FROM bookings
WHERE is_deleted = 'N';

SELECT 'ACTIVE' AS grp,
       'travelers' AS metric,
       COUNT(*) AS val,
       COUNT(*) AS cnt
FROM travelers
WHERE is_deleted = 'N';

-- ---------------------------------------------------------------------------
-- SQL Server: payments and refunds (run in homeward_loyalty)
-- ---------------------------------------------------------------------------
SELECT UPPER(LTRIM(RTRIM(currency))) + '|' + FORMAT(paid_at, 'yyyy-MM') AS grp,
       'amount' AS metric,
       SUM(amount) AS val,
       COUNT(*) AS cnt
FROM dbo.payments
GROUP BY UPPER(LTRIM(RTRIM(currency))) + '|' + FORMAT(paid_at, 'yyyy-MM')
ORDER BY 1;

SELECT UPPER(LTRIM(RTRIM(currency))) + '|' + FORMAT(refunded_at, 'yyyy-MM') AS grp,
       'amount' AS metric,
       SUM(amount) AS val,
       COUNT(*) AS cnt
FROM dbo.refunds
GROUP BY UPPER(LTRIM(RTRIM(currency))) + '|' + FORMAT(refunded_at, 'yyyy-MM')
ORDER BY 1;

-- ---------------------------------------------------------------------------
-- PostgreSQL: guest surveys (run in the feedback database)
-- ---------------------------------------------------------------------------
SELECT to_char(submitted_at AT TIME ZONE 'UTC', 'YYYY-MM') AS grp,
       'surveys' AS metric,
       COUNT(*) AS val,
       COUNT(*) AS cnt
FROM guest_surveys
GROUP BY to_char(submitted_at AT TIME ZONE 'UTC', 'YYYY-MM')
ORDER BY 1;
