# Databricks notebook source
# MAGIC %md
# MAGIC # 01 - Ingest bronze
# MAGIC Loads extractor output and partner feeds from the landing volume into
# MAGIC append-only bronze tables. Manifest checksums are verified before loading.

# COMMAND ----------

import sys

sys.path.insert(0, "../src")

from homeward.common.logging import set_run_id  # noqa: E402
from homeward.config.settings import load_settings  # noqa: E402
from homeward.ingestion.pipeline import ingest_bronze  # noqa: E402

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

settings = load_settings(env)
counts = ingest_bronze(settings, run_id=run_id)
for table, rows in sorted(counts.items()):
    print(f"{table:<36} {rows:>10,} new rows")
