-- Unity Catalog layout for the Homeward lakehouse.
-- Replace ${catalog} with homeward_dev, homeward_test or homeward.

CREATE CATALOG IF NOT EXISTS ${catalog}
  COMMENT 'Homeward legacy-to-lakehouse migration';

CREATE SCHEMA IF NOT EXISTS ${catalog}.landing
  COMMENT 'Landing volumes for extractor output and partner feeds';

CREATE SCHEMA IF NOT EXISTS ${catalog}.bronze
  COMMENT 'Raw, append-only, source-faithful tables with ingestion metadata';

CREATE SCHEMA IF NOT EXISTS ${catalog}.silver
  COMMENT 'Harmonized canonical entities, SCD2 history and quarantine tables';

CREATE SCHEMA IF NOT EXISTS ${catalog}.gold
  COMMENT 'Dimensional model: dimensions, facts and semantic views';

CREATE SCHEMA IF NOT EXISTS ${catalog}.recon
  COMMENT 'Reconciliation results, diff samples and migration sign-off';

CREATE SCHEMA IF NOT EXISTS ${catalog}.ops
  COMMENT 'Operational tables such as the run log';

USE CATALOG ${catalog};

CREATE TABLE IF NOT EXISTS recon.recon_results (
  run_id        STRING    NOT NULL,
  domain        STRING    NOT NULL,
  check         STRING    NOT NULL,
  status        STRING    NOT NULL COMMENT 'PASS or FAIL',
  legacy_value  STRING,
  target_value  STRING,
  difference    STRING,
  diff_count    BIGINT,
  details       STRING,
  checked_at    TIMESTAMP
)
USING DELTA
COMMENT 'One row per reconciliation check and domain per run';

CREATE TABLE IF NOT EXISTS recon.recon_diffs (
  run_id         STRING NOT NULL,
  domain         STRING NOT NULL,
  check          STRING NOT NULL,
  diff_type      STRING COMMENT 'MISSING, EXTRA, CHANGED, DUPLICATE, SUM_MISMATCH, CONTROL_TOTAL_MISMATCH',
  key            STRING,
  legacy_value   STRING,
  target_value   STRING,
  columns        STRING,
  legacy_record  STRING,
  target_record  STRING,
  checked_at     TIMESTAMP
)
USING DELTA
COMMENT 'Sample of differing records for each failed check';

CREATE TABLE IF NOT EXISTS recon.migration_signoff (
  domain       STRING NOT NULL,
  status       STRING NOT NULL COMMENT 'PENDING, EXTRACTED, RECONCILING, RECONCILED, SIGNED_OFF, FAILED',
  run_id       STRING,
  approved_by  STRING COMMENT 'Named approver; required for SIGNED_OFF',
  approved_at  TIMESTAMP,
  updated_at   TIMESTAMP,
  checks       STRING
)
USING DELTA
COMMENT 'Sign-off gate. Cutover requires every domain to be SIGNED_OFF';

MERGE INTO recon.migration_signoff AS t
USING (
  SELECT explode(array('travelers', 'bookings', 'payments', 'feedback')) AS domain
) AS s
ON t.domain = s.domain
WHEN NOT MATCHED THEN INSERT (domain, status, updated_at)
VALUES (s.domain, 'PENDING', current_timestamp());

CREATE TABLE IF NOT EXISTS ops.run_log (
  run_id     STRING NOT NULL,
  stage      STRING NOT NULL,
  status     STRING NOT NULL,
  env        STRING,
  logged_at  TIMESTAMP,
  details    STRING
)
USING DELTA
COMMENT 'Structured run events shared by the Java extractor and Python jobs';
