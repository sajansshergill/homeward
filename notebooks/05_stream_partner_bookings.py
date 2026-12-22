# Databricks notebook source
# MAGIC %md
# MAGIC # 05 - Stream partner bookings
# MAGIC Structured Streaming from the partner bookings Kafka topic (or the Azure
# MAGIC Event Hubs Kafka endpoint) into bronze.partner_booking_events. Late,
# MAGIC out-of-order and duplicate deliveries are kept in bronze and resolved
# MAGIC in silver, which keeps the latest event per booking.

# COMMAND ----------

import sys

sys.path.insert(0, "../src")

from homeward.common.spark import get_spark  # noqa: E402
from homeward.config.settings import load_settings  # noqa: E402
from homeward.ingestion.kafka_stream_adapter import KafkaStreamAdapter  # noqa: E402

# COMMAND ----------

try:
    dbutils.widgets.text("env", "dev")  # noqa: F821
    env = dbutils.widgets.get("env")  # noqa: F821
except NameError:
    env = None

settings = load_settings(env)
spark = get_spark("homeward-partner-stream")
query = KafkaStreamAdapter(settings).stream(spark)
query.awaitTermination()
