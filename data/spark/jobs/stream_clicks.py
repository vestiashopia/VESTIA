"""
Spark Structured Streaming — événements de navigation (topic vestia.clicks.events).

    Kafka ──► Bronze  s3a://bronze/clicks/              événements bruts
          ──► Silver  s3a://silver/trending_products/   vues par produit, fenêtre de 5 min
          ──► Gold    s3a://gold/trending_products/     top produits (vues, ajouts panier)
          ──► Gold    s3a://gold/product_views/         vues et ajouts panier de chaque produit

Sources : PAGE_VIEW / SEARCH_QUERY (front, via POST /api/v1/events/clicks),
          ADD_TO_CART / REMOVE_FROM_CART (orders-service).

Exécution autonome :
    spark-submit --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0,\
    org.apache.hadoop:hadoop-aws:3.3.4 /opt/spark-jobs/stream_clicks.py
"""

import os

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import (
    col,
    count,
    current_timestamp,
    desc,
    from_json,
    sum as spark_sum,
    when,
    window,
)
from pyspark.sql.types import LongType, StringType, StructField, StructType, TimestampType

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "http://minio:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "vestia-admin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "vestia-secret-2024")

TOPIC = "vestia.clicks.events"
BRONZE_PATH = "s3a://bronze/clicks/"
SILVER_PATH = "s3a://silver/trending_products/"
GOLD_PATH = "s3a://gold/trending_products/"
GOLD_VIEWS_PATH = "s3a://gold/product_views/"
TOP_N = 10

click_data_schema = StructType([
    StructField("product_id", StringType()),
    StructField("customer_id", LongType()),
    StructField("page", StringType()),
    StructField("action", StringType()),
    StructField("quantity", LongType()),
    StructField("query", StringType()),
])

event_schema = StructType([
    StructField("event_id", StringType()),
    StructField("event_type", StringType()),
    StructField("timestamp", StringType()),
    StructField("service", StringType()),
    StructField("data", click_data_schema),
])


def create_spark_session(app_name: str = "VESTIA Clicks Streaming") -> SparkSession:
    return (
        SparkSession.builder
        .appName(app_name)
        .config("spark.hadoop.fs.s3a.endpoint", MINIO_ENDPOINT)
        .config("spark.hadoop.fs.s3a.access.key", MINIO_ACCESS_KEY)
        .config("spark.hadoop.fs.s3a.secret.key", MINIO_SECRET_KEY)
        .config("spark.hadoop.fs.s3a.path.style.access", "true")
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
        .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )


def read_events(spark: SparkSession) -> DataFrame:
    raw_stream = (
        spark.readStream
        .format("kafka")
        .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP)
        .option("subscribe", TOPIC)
        .option("startingOffsets", "earliest")
        .option("failOnDataLoss", "false")
        .load()
    )
    return (
        raw_stream
        .selectExpr("CAST(value AS STRING) as json_str")
        .select(from_json(col("json_str"), event_schema).alias("event"))
        .select(
            col("event.event_id"),
            col("event.event_type"),
            col("event.timestamp").cast(TimestampType()).alias("event_time"),
            col("event.data.*"),
        )
        .where(col("event_id").isNotNull())
        .withColumn("ingested_at", current_timestamp())
    )


def compute_product_views(bronze: DataFrame) -> DataFrame:
    """Tous les produits : vues de fiche, ajouts et retraits du panier (base du taux de conversion)."""
    return (
        bronze.dropDuplicates(["event_id"])
        .where(col("product_id").isNotNull())
        .groupBy("product_id")
        .agg(
            spark_sum(when(col("event_type") == "PAGE_VIEW", 1).otherwise(0)).alias("views"),
            spark_sum(when(col("event_type") == "ADD_TO_CART", 1).otherwise(0)).alias("add_to_cart"),
            spark_sum(when(col("event_type") == "REMOVE_FROM_CART", 1).otherwise(0)).alias("remove_from_cart"),
        )
    )


def compute_trending(bronze: DataFrame) -> DataFrame:
    """Top produits : vues de fiche produit et ajouts au panier."""
    return (
        compute_product_views(bronze)
        .withColumn("score", col("views") + 3 * col("add_to_cart"))
        .orderBy(desc("score"), desc("views"))
        .limit(TOP_N)
    )


def write_bronze_and_gold(batch: DataFrame, batch_id: int) -> None:
    if batch.isEmpty():
        return
    batch.write.mode("append").partitionBy("event_type").parquet(BRONZE_PATH)
    bronze = batch.sparkSession.read.parquet(BRONZE_PATH)
    compute_trending(bronze).coalesce(1).write.mode("overwrite").json(GOLD_PATH)
    compute_product_views(bronze).coalesce(1).write.mode("overwrite").json(GOLD_VIEWS_PATH)


def start_queries(spark: SparkSession) -> list:
    parsed = read_events(spark)

    # ── Bronze + Gold ──────────────────────────
    bronze_gold_query = (
        parsed.writeStream
        .foreachBatch(write_bronze_and_gold)
        .option("checkpointLocation", "s3a://bronze/_checkpoints/clicks/")
        .queryName("clicks_bronze_gold")
        .trigger(processingTime="15 seconds")
        .start()
    )

    # ── Silver : vues par produit, fenêtre de 5 min ─
    trending = (
        parsed
        .filter(col("event_type") == "PAGE_VIEW")
        .withWatermark("event_time", "10 minutes")
        .groupBy(
            window(col("event_time"), "5 minutes"),
            col("product_id"),
        )
        .agg(count("*").alias("view_count"))
    )

    silver_query = (
        trending.writeStream
        .format("parquet")
        .option("path", SILVER_PATH)
        .option("checkpointLocation", "s3a://silver/_checkpoints/trending/")
        .outputMode("append")
        .queryName("clicks_silver")
        .trigger(processingTime="1 minute")
        .start()
    )

    return [bronze_gold_query, silver_query]


def main():
    spark = create_spark_session()
    spark.sparkContext.setLogLevel("WARN")
    start_queries(spark)
    spark.streams.awaitAnyTermination()


if __name__ == "__main__":
    main()
