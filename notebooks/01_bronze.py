# Databricks notebook source
from pyspark.sql import functions as F

CATALOG  = "workspace"
SCHEMA   = "api_analytics"
RAW_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/raw/landing"
BRONZE   = f"{CATALOG}.{SCHEMA}.bronze_api_logs"

# COMMAND ----------

#Create Storage
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.raw")
dbutils.fs.mkdirs(RAW_PATH)
print("Upload your .json files into:", RAW_PATH)

# COMMAND ----------

#read the raw files

raw = spark.read.json(RAW_PATH)
raw.printSchema()
display(raw.limit(5))

# COMMAND ----------

#adding audit columns and save
bronze = (
    raw.withColumn("ingestion_time", F.current_timestamp())
       .withColumn("source_file", F.col("_metadata.file_path"))
)

bronze.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(BRONZE)

# COMMAND ----------

display(spark.table(BRONZE).groupBy("source_file").count())
print("Bronze rows:", spark.table(BRONZE).count())