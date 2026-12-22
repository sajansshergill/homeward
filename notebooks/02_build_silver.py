# Databricks notebook source
# MAGIC %md
# MAGIC # 02 - Build silver
# MAGIC Harmonizes bronze into canonical silver tables: key mapping, code
# MAGIC translation, currency and time zone normalization, deduplication,
# MAGIC SCD Type 2 travelers, expectations and quarantine.

# COMMAND ----------

import sys

sys.path.insert(0, "../src")

from homeward.common.logging import set_run_id  # noqa: E402
from homeward.config.settings import load_settings  # noqa: E402
from homeward.harmonization.harmonizer import build_silver  # noqa: E402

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

summary = build_silver(load_settings(env), run_id=run_id)
for table, stats in sorted(summary.items()):
    print(f"{table:<32} {stats}")
