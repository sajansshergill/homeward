-- Sign-off status for every domain and whether cutover is allowed.
-- Cutover requires all four domains to be SIGNED_OFF by a named approver.

SELECT
  domain,
  status,
  approved_by,
  approved_at,
  run_id,
  updated_at,
  CASE WHEN status = 'SIGNED_OFF' AND approved_by IS NOT NULL AND TRIM(approved_by) <> ''
       THEN 'YES' ELSE 'NO' END AS signed_off
FROM ${catalog}.recon.migration_signoff
ORDER BY domain;

SELECT
  COUNT(*) AS domains,
  SUM(CASE WHEN status = 'SIGNED_OFF' AND approved_by IS NOT NULL AND TRIM(approved_by) <> ''
           THEN 1 ELSE 0 END) AS signed_off_domains,
  CASE
    WHEN COUNT(*) = 4
     AND SUM(CASE WHEN status = 'SIGNED_OFF' AND approved_by IS NOT NULL AND TRIM(approved_by) <> ''
                  THEN 1 ELSE 0 END) = 4
    THEN 'CUTOVER_ALLOWED'
    ELSE 'CUTOVER_BLOCKED'
  END AS cutover_decision
FROM ${catalog}.recon.migration_signoff
WHERE domain IN ('travelers', 'bookings', 'payments', 'feedback');

-- Latest check results per domain.
SELECT r.domain, r.check, r.status, r.legacy_value, r.target_value, r.difference, r.diff_count, r.checked_at
FROM ${catalog}.recon.recon_results r
JOIN (
  SELECT domain, MAX(checked_at) AS checked_at
  FROM ${catalog}.recon.recon_results
  GROUP BY domain
) latest ON latest.domain = r.domain AND latest.checked_at = r.checked_at
ORDER BY r.domain, r.check;
