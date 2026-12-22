# Architecture

Homeward moves a tour operator's data from three legacy databases and partner feeds into a Databricks lakehouse, and proves that the migrated data matches the source before cutover.

![Architecture](architecture.png)

## Components

| Component | Responsibility |
|---|---|
| Legacy systems | Oracle reservations, SQL Server loyalty and payments, PostgreSQL guest feedback, partner CSV/JSON files and Kafka booking events |
| `homeward-extractor` | Java 17 Spring Boot and Spring Batch service. Reads each table in key order, writes gzipped JSON Lines chunks, fingerprints and a manifest, and resumes from the last committed chunk after a failure |
| Landing zone | `landing/raw`, `landing/fingerprints`, `landing/manifests`, `landing/partner`. On Databricks these live in the Unity Catalog volume `/Volumes/<catalog>/landing/files` |
| Bronze | Append-only copy of every source row with `_ingest_ts`, `_source_system`, `_run_id` and `_file_name`. Manifest checksums and source row counts are verified before loading |
| Silver | Canonical entities with mapped keys, translated codes, USD amounts, UTC timestamps, deduplication, SCD Type 2 traveler history and quarantine tables |
| Gold | Star schema: `dim_traveler`, `dim_trip`, `dim_date`, `fact_booking`, `fact_payment`, `fact_feedback`, plus semantic views |
| Reconciliation | Compares the legacy extract with silver: row counts, financial sums, key completeness, per-key hashes and extractor fingerprints. Results go to `recon.recon_results` and `recon.recon_diffs` |
| Sign-off | `recon.migration_signoff` tracks each domain from `PENDING` to `SIGNED_OFF`. `deploy/scripts/cutover.sh` blocks cutover until every domain is signed off by a named approver |
| Consumers | Databricks SQL dashboards, Power BI and the Angular admin console |

## Landing layout

```
landing/
  raw/{source}/{table}/run_id={runId}/part-00000.jsonl.gz
  fingerprints/{source}/{table}/run_id={runId}/fp-00000.jsonl.gz
  manifests/{source}/{table}/{runId}.json
  runs/{runId}.json
  partner/bus_holds/*.csv
  partner/hotel_confirmations/*.json
  partner/booking_events/*.json
```

Every data row is written with lower-case column names and canonical text values. Fingerprint files contain the business key and the SHA-256 row hash of that canonical row. The Python package computes the same hash, and both test suites use the same golden vectors.

The manifest records each file's row count and SHA-256, the number of rows counted directly at the source, and the source-side control totals grouped by currency and month.

## Extraction reliability

- Keyset paging reads `WHERE key > last_key ORDER BY key`, so pages have stable cost and restarts continue after the last committed key.
- Chunk file names come from the chunk index stored in the step execution context. A chunk that is written again after a failure overwrites the same file, so rows are not duplicated.
- Transient read failures are retried with exponential backoff.
- `POST /runs` with the `runId` of a failed run resumes its failed tables and skips completed tables.

## Data flow

1. `make seed` creates legacy schemas and loads deterministic synthetic data with the problems listed in `legacy/seed/messiness_profile.yaml`.
2. The extractor lands each table and writes its manifest.
3. `notebooks/01_ingest_bronze.py` verifies manifests and appends new files to bronze.
4. `notebooks/02_build_silver.py` builds silver tables and quarantines rows that fail expectations.
5. `notebooks/03_build_gold.py` builds the dimensional model.
6. `notebooks/04_run_reconciliation.py` runs the checks and updates sign-off status.
7. A named approver signs off reconciled domains. Cutover proceeds only when all domains are signed off.

Databricks Workflows run these steps as `migration_batch_job`. Partner streams run in `partner_stream_job`.

## Local execution

Without Unity Catalog, the Python pipeline stores tables as JSON Lines under `warehouse/<schema>/<table>/data.jsonl`. The transformations are the same as those used by the notebooks. Set `HOMEWARD_USE_UNITY_CATALOG=true` to write Delta tables in Unity Catalog.
