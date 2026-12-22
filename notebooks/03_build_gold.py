# Databricks notebook source
# MAGIC %md
# MAGIC # 03 - Build gold
# MAGIC Builds the dimensional model: dim_traveler, dim_trip, dim_date,
# MAGIC fact_booking, fact_payment and fact_feedback.

# COMMAND ----------

import sys

sys.path.insert(0, "../src")

from homeward.common.logging import set_run_id  # noqa: E402
from homeward.config.settings import load_settings  # noqa: E402
from homeward.gold.builder import build_gold  # noqa: E402

# COMMAND ----------

try:
    dbutils.widgets.text("run_id", "")  # noqa: F821
    dbutils.widgets.text("env", "dev")  # noqa: F821
    run_id = dbutils.widgets.get("run_id") or None  # noqa: F821
    env = dbutils.widgets.get("env")  # noqa: F821
except NameError:
    run_id, env = None, None

if run_id:
    set_run_id(run_id)

for table, rows in sorted(build_gold(load_settings(env), run_id=run_id).items()):
    print(f"{table:<20} {rows:>10,} rows")
