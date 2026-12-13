# Databricks notebook source
#time zone

from pyspark.sql import functions as F

BRONZE = "workspace.api_analytics.bronze_api_logs"
SILVER = "workspace.api_analytics.silver_api_logs"

spark.conf.set("spark.sql.session.timeZone", "Asia/Kolkata")

# COMMAND ----------

bronze = spark.read.table(BRONZE)
typed = bronze.select(
    F.expr("try_to_timestamp(CAST(`timestamp` AS STRING))").alias("event_ts"),
    F.col("requestId").cast("string").alias("request_id"),
    F.upper(F.trim(F.col("method"))).alias("method"),
    F.lower(F.trim(F.col("endpoint"))).alias("endpoint"),
    F.expr("try_cast(status AS INT)").alias("status"),
    F.expr("try_cast(latencyMs AS INT)").alias("latency_ms"),
    F.col("userId").cast("string").alias("user_id"),
    F.col("source_file"),
)
# display(bronze.limit(5))
display(typed.limit(5))

# COMMAND ----------

#removing bad rows and duplicates
clean = (
    typed.filter(F.col("event_ts").isNotNull())
         .filter(F.col("request_id").isNotNull())
         .filter(F.col("status").between(100, 599))
         .filter(F.col("latency_ms") >= 0)
         .dropDuplicates(["request_id"])
)

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT
# MAGIC   SUM(CASE WHEN status IS NULL OR status NOT BETWEEN 100 AND 599 THEN 1 ELSE 0 END)  AS bad_status,
# MAGIC   SUM(CASE WHEN try_to_timestamp(`timestamp`) IS NULL THEN 1 ELSE 0 END)             AS bad_timestamp,
# MAGIC   SUM(CASE WHEN latencyMs < 0 THEN 1 ELSE 0 END)                                     AS negative_latency,
# MAGIC   SUM(CASE WHEN userId IS NULL THEN 1 ELSE 0 END)                                    AS null_user,
# MAGIC   COUNT(*) - COUNT(DISTINCT requestId)                                               AS duplicates
# MAGIC FROM workspace.api_analytics.bronze_api_logs

# COMMAND ----------

silver = (
    clean.withColumn("event_date", F.to_date("event_ts"))
         .withColumn("event_hour", F.hour("event_ts"))
         .withColumn("is_error",   F.col("status") >= 500)
)

silver.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(SILVER)

# COMMAND ----------

#final result

b = spark.table(BRONZE).count()
s = spark.table(SILVER).count()
print(f"Bronze Rows: {b:,} | Silver Rows: {s:,} | Removed: {b - s:,}")
assert s > 0, "Silver is empty: check column names"
display(spark.table(SILVER).limit(5))