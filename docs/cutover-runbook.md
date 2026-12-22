# Cutover runbook

Cutover moves reporting and downstream consumers from the legacy systems to the Homeward lakehouse. It runs only after every domain is signed off.

## Preconditions

- [ ] Final extraction of every source table completed, and every manifest has status `COMPLETED`.
- [ ] Bronze row counts match manifest row counts and source row counts.
- [ ] Silver and gold builds completed for the final extraction.
- [ ] Reconciliation passed for travelers, bookings, payments and feedback.
- [ ] Quarantine tables reviewed, and each rejected row is explained by a documented rule.
- [ ] Finance approved each domain. `recon.migration_signoff` shows `SIGNED_OFF` and the approver's name.
- [ ] Dashboards and the admin console show the expected results.
- [ ] Rollback owner and communication plan agreed.

## Freeze

1. Announce the maintenance window.
2. Stop writes to the legacy Oracle, SQL Server and PostgreSQL applications.
3. Pause partner file delivery and the partner booking stream.
4. Run the final extraction:
   ```bash
   curl -X POST localhost:8080/runs -H "Content-Type: application/json" -d '{"source":"oracle"}'
   curl -X POST localhost:8080/runs -H "Content-Type: application/json" -d '{"source":"sqlserver"}'
   curl -X POST localhost:8080/runs -H "Content-Type: application/json" -d '{"source":"postgres"}'
   ```
5. Confirm each run with `GET /runs/{run_id}` reports `COMPLETED`. If a run failed, submit it again with the same `runId` to resume from its last committed chunk.

## Final migration and reconciliation

```bash
databricks bundle run migration_batch_job -t prod
```

Review `sql/recon/signoff_status.sql` and the migration health dashboard. Resolve every difference before continuing.

Sign off each reconciled domain with the approver's name, from the reconciliation notebook's `approver` parameter or the admin console.

## Cutover

Check the gate:

```bash
deploy/scripts/cutover.sh --check
```

Perform the cutover:

```bash
deploy/scripts/cutover.sh
```

The script exits with status 1 and makes no change if any domain is not `SIGNED_OFF` by a named approver.

Then:

1. Point BI connections and integrations to the lakehouse.
2. Resume the partner stream against the lakehouse.
3. Keep legacy databases read-only for the agreed retention period.

## Post-cutover checks

- Run reconciliation once more against the final extraction.
- Compare dashboard totals with the legacy control totals in `sql/recon/legacy_extract_totals.sql`.
- Check `ops.run_log` for failed stages.
- Monitor refund leakage and migration health for the first business week.

## Rollback

If a critical problem appears after cutover:

```bash
deploy/scripts/cutover.sh --rollback
```

1. Reopen writes to the legacy applications.
2. Point consumers back to the legacy systems.
3. Record changes made in the lakehouse during the cutover window so they can be replayed.
4. Set affected domains back to reconciliation, fix the cause, rerun reconciliation and obtain sign-off again.
5. Schedule a new cutover window.
