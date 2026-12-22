-- Per-domain reconciliation status, diff counts and last run.
CREATE OR REPLACE VIEW ${catalog}.gold.vw_migration_health
COMMENT 'Migration sign-off status, check results and diff counts per domain'
AS
WITH latest AS (
  SELECT domain, MAX(checked_at) AS last_checked_at
  FROM ${catalog}.recon.recon_results
  GROUP BY domain
),
results AS (
  SELECT r.*
  FROM ${catalog}.recon.recon_results r
  JOIN latest l ON l.domain = r.domain AND l.last_checked_at = r.checked_at
)
SELECT
  s.domain,
  s.status                                                   AS signoff_status,
  s.approved_by,
  s.approved_at,
  MAX(r.run_id)                                              AS last_run_id,
  MAX(r.checked_at)                                          AS last_checked_at,
  COUNT(r.check)                                             AS checks_run,
  SUM(CASE WHEN r.status = 'PASS' THEN 1 ELSE 0 END)         AS checks_passed,
  SUM(CASE WHEN r.status = 'FAIL' THEN 1 ELSE 0 END)         AS checks_failed,
  COALESCE(SUM(CAST(r.diff_count AS BIGINT)), 0)             AS diff_count,
  CONCAT_WS(', ', COLLECT_LIST(CASE WHEN r.status = 'FAIL' THEN r.check END)) AS failed_checks,
  CASE WHEN s.status = 'SIGNED_OFF' AND s.approved_by IS NOT NULL THEN TRUE ELSE FALSE END AS ready_for_cutover
FROM ${catalog}.recon.migration_signoff s
LEFT JOIN results r ON r.domain = s.domain
GROUP BY s.domain, s.status, s.approved_by, s.approved_at;
