# Databricks notebook source
# MAGIC %md
# MAGIC # 04 - Run reconciliation
# MAGIC Compares legacy extracts with silver for travelers, bookings, payments
# MAGIC and feedback: row counts, financial sums, key completeness and per-key
# MAGIC hashes. Results go to recon.recon_results, samples to recon.recon_diffs,
# MAGIC and domain status to recon.migration_signoff.
# MAGIC
# MAGIC Set `approver` to sign off every domain that reconciled.

# COMMAND ----------

import sys

sys.path.insert(0, "../src")

from homeward.common.logging import set_run_id  # noqa: E402
from homeward.common.store import get_store  # noqa: E402
from homeward.config.settings import load_settings  # noqa: E402
from homeward.reconciliation.engine import run_reconciliation  # noqa: E402
from homeward.reconciliation.signoff import all_statuses, sign_off  # noqa: E402

# COMMAND ----------

try:
    dbutils.widgets.text("run_id", "")  # noqa: F821
    dbutils.widgets.text("env", "dev")  # noqa: F821
    dbutils.widgets.text("approver", "")  # noqa: F821
    run_id = dbutils.widgets.get("run_id") or None  # noqa: F821
    env = dbutils.widgets.get("env")  # noqa: F821
    approver = dbutils.widgets.get("approver").strip()  # noqa: F821
except NameError:
    run_id, env, approver = None, None, ""

if run_id:
    set_run_id(run_id)

settings = load_settings(env)
outcome = run_reconciliation(settings, run_id=run_id)
for domain, result in outcome["domains"].items():
    print(f"{domain:<12} {result['status']:<12} {result['checks']}")

# COMMAND ----------

store = get_store(settings)
if approver:
    for row in all_statuses(store):
        if row["status"] == "RECONCILED":
            sign_off(store, row["domain"], approver)

for row in all_statuses(store):
    print(f"{row['domain']:<12} {row['status']:<12} approved_by={row.get('approved_by')}")

if not outcome["passed"]:
    raise RuntimeError("Reconciliation failed; see recon.recon_diffs for samples")
