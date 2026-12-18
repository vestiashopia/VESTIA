"""
Spark Structured Streaming — paiements, stock et notifications.

    vestia.payments.events       ─┐
    vestia.stock.events          ─┼─► Bronze  s3a://bronze/{payments,stock,notifications}/
    vestia.notifications.events  ─┘
                                  ──► Gold    s3a://gold/payments_kpis/   KPIs paiements par jour
                                  ──► Gold    s3a://gold/stock_alerts/    produits sous le seuil
                                  ──► Gold    s3a://gold/notifications_kpis/

Exécution autonome :
    spark-submit --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0,\
    org.apache.hadoop:hadoop-aws:3.3.4 /opt/spark-jobs/stream_operations.py
"""

import os

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql.functions import (
    col,
    current_timestamp,
    from_json,
    row_number,
    sum as spark_sum,
    to_date,
    when,
)
from pyspark.sql.types import BooleanType, LongType, StringType, StructField, StructType, TimestampType

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "http://minio:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "vestia-admin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "vestia-secret-2024")

TOPICS = {
    "vestia.payments.events": "payments",
    "vestia.stock.events": "stock",
    "vestia.notifications.events": "notifications",
}

# Union des champs « data » des trois topics (absents = null)
data_schema = StructType([
    # paiements
    StructField("payment_id", LongType()),
    StructField("order_id", LongType()),
    StructField("customer_id", LongType()),
    StructField("amount_cents", LongType()),
    StructField("status", StringType()),
    # stock
    StructField("product_id", LongType()),
    StructField("quantity", LongType()),
    StructField("remaining", LongType()),
    StructField("threshold", LongType()),
    # notifications
    StructField("notification_id", LongType()),
    StructField("type", StringType()),
    StructField("channel", StringType()),
    StructField("sent", BooleanType()),
])

event_schema = StructType([
    StructField("event_id", StringType()),
    StructField("event_type", StringType()),
    StructField("timestamp", StringType()),
    StructField("service", StringType()),
    StructField("data", data_schema),
])


def create_spark_session(app_name: str = "VESTIA Operations Streaming") -> SparkSession:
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
        .option("subscribe", ",".join(TOPICS))
        .option("startingOffsets", "earliest")
        .option("failOnDataLoss", "false")
        .load()
    )
    return (
        raw_stream
        .selectExpr("topic", "CAST(value AS STRING) as json_str")
        .select(col("topic"), from_json(col("json_str"), event_schema).alias("event"))
        .select(
            col("topic"),
            col("event.event_id"),
            col("event.event_type"),
            col("event.timestamp").cast(TimestampType()).alias("event_time"),
            col("event.service"),
            col("event.data.*"),
        )
        .where(col("event_id").isNotNull())
        .withColumn("ingested_at", current_timestamp())
    )


def compute_payments_kpis(payments: DataFrame) -> DataFrame:
    return (
        payments.dropDuplicates(["event_id"])
        .withColumn("day", to_date(col("event_time")).cast(StringType()))
        .groupBy("day")
        .agg(
            spark_sum(when(col("event_type") == "PAYMENT_SUCCEEDED", 1).otherwise(0)).alias("payments_succeeded"),
            spark_sum(when(col("event_type") == "PAYMENT_FAILED", 1).otherwise(0)).alias("payments_failed"),
            spark_sum(when(col("event_type") == "REFUND_ISSUED", 1).otherwise(0)).alias("refunds"),
            spark_sum(when(col("event_type") == "PAYMENT_SUCCEEDED", col("amount_cents")).otherwise(0))
            .alias("collected_cents"),
            spark_sum(when(col("event_type") == "REFUND_ISSUED", col("amount_cents")).otherwise(0))
            .alias("refunded_cents"),
        )
        .orderBy("day")
    )


def compute_stock_alerts(stock: DataFrame) -> DataFrame:
    """Dernier état connu de chaque produit ; on garde ceux qui sont au seuil ou en dessous."""
    movements = stock.dropDuplicates(["event_id"]).where(col("remaining").isNotNull())
    latest = Window.partitionBy("product_id").orderBy(col("event_time").desc())
    return (
        movements
        .withColumn("rank", row_number().over(latest))
        .where((col("rank") == 1) & (col("remaining") <= col("threshold")))
        .select(
            col("product_id"),
            col("remaining"),
            col("threshold"),
            col("event_time").cast(StringType()).alias("since"),
        )
        .orderBy("remaining")
    )


def compute_notifications_kpis(notifications: DataFrame) -> DataFrame:
    return (
        notifications.dropDuplicates(["event_id"])
        .groupBy("type")
        .agg(
            spark_sum(when(col("sent"), 1).otherwise(0)).alias("sent"),
            spark_sum(when(col("sent"), 0).otherwise(1)).alias("failed"),
        )
    )


def _read_if_exists(spark: SparkSession, path: str):
    try:
        return spark.read.parquet(path)
    except Exception:  # noqa: BLE001 — chemin pas encore créé
        return None


def write_bronze_and_gold(batch: DataFrame, batch_id: int) -> None:
    if batch.isEmpty():
        return
    spark = batch.sparkSession
    batch.cache()
    for topic, name in TOPICS.items():
        part = batch.where(col("topic") == topic)
        if part.isEmpty():
            continue
        part.drop("topic").write.mode("append").partitionBy("event_type").parquet(f"s3a://bronze/{name}/")
    batch.unpersist()

    payments = _read_if_exists(spark, "s3a://bronze/payments/")
    if payments is not None:
        compute_payments_kpis(payments).coalesce(1).write.mode("overwrite").json("s3a://gold/payments_kpis/")
    stock = _read_if_exists(spark, "s3a://bronze/stock/")
    if stock is not None:
        compute_stock_alerts(stock).coalesce(1).write.mode("overwrite").json("s3a://gold/stock_alerts/")
    notifications = _read_if_exists(spark, "s3a://bronze/notifications/")
    if notifications is not None:
        compute_notifications_kpis(notifications).coalesce(1).write.mode("overwrite").json(
            "s3a://gold/notifications_kpis/")


def start_queries(spark: SparkSession) -> list:
    query = (
        read_events(spark).writeStream
        .foreachBatch(write_bronze_and_gold)
        .option("checkpointLocation", "s3a://bronze/_checkpoints/operations/")
        .queryName("operations_bronze_gold")
        .trigger(processingTime="15 seconds")
        .start()
    )
    return [query]


def main():
    spark = create_spark_session()
    spark.sparkContext.setLogLevel("WARN")
    start_queries(spark)
    spark.streams.awaitAnyTermination()


if __name__ == "__main__":
    main()
