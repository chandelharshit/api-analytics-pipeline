# Databricks notebook source
# MAGIC %sql
# MAGIC USE CATALOG workspace;
# MAGIC USE SCHEMA api_analytics;

# COMMAND ----------

# MAGIC %sql
# MAGIC CREATE OR REPLACE TABLE gold_endpoint_latency AS
# MAGIC SELECT
# MAGIC   endpoint,
# MAGIC   COUNT(*)                                                 AS requests,
# MAGIC   ROUND(AVG(latency_ms), 1)                                AS avg_ms,
# MAGIC   percentile_approx(latency_ms, 0.95)                      AS p95_ms,
# MAGIC   MAX(latency_ms)                                          AS max_ms,
# MAGIC   ROUND(100.0 * SUM(CAST(is_error AS INT)) / COUNT(*), 2)  AS error_rate_pct
# MAGIC FROM silver_api_logs
# MAGIC GROUP BY endpoint;

# COMMAND ----------

# MAGIC %sql
# MAGIC Select * from gold_endpoint_latency  

# COMMAND ----------

# MAGIC %sql
# MAGIC -- hourly traffic Tablee
# MAGIC CREATE OR REPLACE TABLE gold_hourly_traffic AS
# MAGIC SELECT
# MAGIC   event_date,
# MAGIC   event_hour,
# MAGIC   COUNT(*)                                                 AS requests,
# MAGIC   SUM(CAST(is_error AS INT))                               AS errors,
# MAGIC   ROUND(100.0 * SUM(CAST(is_error AS INT)) / COUNT(*), 2)  AS error_rate_pct
# MAGIC FROM silver_api_logs
# MAGIC GROUP BY event_date, event_hour;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- daily summary table 
# MAGIC
# MAGIC CREATE OR REPLACE TABLE gold_daily_summary AS
# MAGIC SELECT
# MAGIC   event_date,
# MAGIC   COUNT(*)                                                 AS requests,
# MAGIC   COUNT(DISTINCT user_id)                                  AS unique_users,
# MAGIC   ROUND(100.0 * SUM(CAST(is_error AS INT)) / COUNT(*), 2)  AS error_rate_pct,
# MAGIC   percentile_approx(latency_ms, 0.95)                      AS p95_ms
# MAGIC FROM silver_api_logs
# MAGIC GROUP BY event_date;

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT * FROM gold_endpoint_latency ORDER BY p95_ms DESC;

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT * FROM gold_hourly_traffic
# MAGIC WHERE requests >= 30
# MAGIC ORDER BY error_rate_pct DESC
# MAGIC LIMIT 5;

# COMMAND ----------

# MAGIC %sql
# MAGIC SHOW TABLES IN workspace.api_analytics;

# COMMAND ----------

