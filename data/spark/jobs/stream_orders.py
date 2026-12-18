"""
Spark Structured Streaming — événements commandes (topic vestia.orders.events).

    Kafka ──► Bronze  s3a://bronze/orders/              événements bruts (Parquet, par event_type)
          ──► Silver  s3a://silver/orders_aggregated/   agrégats par fenêtre de 5 min
          ──► Gold    s3a://gold/orders_kpis/           KPIs par jour, lus par le dashboard (JSON)
          ──► Gold    s3a://gold/product_sales/         ventes / expéditions par produit (JSON)

Bronze et Gold sont écrits dans le même foreachBatch : le Gold est recalculé juste
après chaque écriture Bronze, il reflète donc toujours le dernier événement reçu.

Exécution autonome :
    spark-submit --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0,\
    org.apache.hadoop:hadoop-aws:3.3.4 /opt/spark-jobs/stream_orders.py
(en temps normal, run_pipeline.py lance ce job avec les autres)
"""

import os

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import (
    coalesce,
    col,
    count,
    countDistinct,
    current_timestamp,
    explode,
    from_json,
    lit,
    sum as spark_sum,
    to_date,
    when,
    window,
)
from pyspark.sql.types import ArrayType, LongType, StringType, StructField, StructType, TimestampType

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "http://minio:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "vestia-admin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "vestia-secret-2024")

TOPIC = "vestia.orders.events"
BRONZE_PATH = "s3a://bronze/orders/"
SILVER_PATH = "s3a://silver/orders_aggregated/"
GOLD_PATH = "s3a://gold/orders_kpis/"
GOLD_PRODUCT_SALES_PATH = "s3a://gold/product_sales/"

# Détail par produit (événements publiés depuis l'ajout de la conversion ; absent des plus anciens)
order_item_schema = StructType([
    StructField("product_id", LongType()),
    StructField("quantity", LongType()),
    StructField("line_total_cents", LongType()),
])

# ── Schéma de l'événement publié par orders-service ──
order_data_schema = StructType([
    StructField("order_id", LongType()),
    StructField("customer_id", LongType()),
    StructField("total_cents", LongType()),
    StructField("item_count", LongType()),
    StructField("status", StringType()),
    StructField("items", ArrayType(order_item_schema)),
])

event_schema = StructType([
    StructField("event_id", StringType()),
    StructField("event_type", StringType()),
    StructField("timestamp", StringType()),
    StructField("service", StringType()),
    StructField("data", order_data_schema),
])


def create_spark_session(app_name: str = "VESTIA Orders Streaming") -> SparkSession:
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
    """Lit le topic depuis le début (le checkpoint évite les doublons au redémarrage)."""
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
            col("event.service"),
            col("event.data.*"),
        )
        .where(col("event_id").isNotNull())
        .withColumn("ingested_at", current_timestamp())
    )


def compute_gold_kpis(bronze: DataFrame) -> DataFrame:
    """KPIs par jour.

    Chiffre d'affaires = commandes confirmées − commandes payées puis annulées (remboursées).
    Une annulation au statut PAYMENT_FAILED n'avait rien encaissé : elle n'est pas déduite.
    """
    events = bronze.dropDuplicates(["event_id"])
    return (
        events
        .withColumn("day", to_date(col("event_time")))
        .groupBy("day")
        .agg(
            spark_sum(when(col("event_type") == "ORDER_CREATED", 1).otherwise(0)).alias("orders_created"),
            spark_sum(when(col("event_type") == "ORDER_CONFIRMED", 1).otherwise(0)).alias("orders_confirmed"),
            spark_sum(when((col("event_type") == "ORDER_CANCELLED") & (col("status") == "CANCELLED"), 1)
                      .otherwise(0)).alias("orders_cancelled"),
            spark_sum(when(col("status") == "PAYMENT_FAILED", 1).otherwise(0)).alias("payments_failed"),
            spark_sum(when(col("event_type") == "ORDER_SHIPPED", 1).otherwise(0)).alias("orders_shipped"),
            spark_sum(when(col("event_type") == "ORDER_CONFIRMED", col("total_cents")).otherwise(0))
            .alias("confirmed_revenue_cents"),
            spark_sum(when((col("event_type") == "ORDER_CANCELLED") & (col("status") == "CANCELLED"),
                           col("total_cents")).otherwise(0)).alias("refunded_cents"),
            spark_sum(when(col("event_type") == "ORDER_CONFIRMED", col("item_count")).otherwise(0))
            .alias("items_sold"),
            countDistinct("customer_id").alias("active_customers"),
        )
        .withColumn("revenue_cents", col("confirmed_revenue_cents") - col("refunded_cents"))
        .withColumn("day", col("day").cast(StringType()))
        .orderBy("day")
    )


def compute_product_sales(bronze: DataFrame) -> DataFrame:
    """Par produit : commandes payées, pièces vendues / annulées / expédiées, chiffre d'affaires.

    Une commande payée puis annulée (remboursée) ne compte ni comme vente ni comme commande.
    """
    events = bronze.dropDuplicates(["event_id"])
    if "items" not in events.columns:  # Bronze écrit avant l'ajout du détail par produit
        return events.sparkSession.createDataFrame([], "product_id long")
    lines = (
        events.where(col("items").isNotNull())
        .select("event_type", "status", "order_id", explode("items").alias("item"))
        .select(
            "event_type", "status", "order_id",
            col("item.product_id").alias("product_id"),
            col("item.quantity").alias("quantity"),
            col("item.line_total_cents").alias("line_total_cents"),
        )
    )
    refunded = (
        events.where((col("event_type") == "ORDER_CANCELLED") & (col("status") == "CANCELLED"))
        .select("order_id").distinct().withColumn("refunded", lit(True))
    )
    confirmed = (
        lines.where(col("event_type") == "ORDER_CONFIRMED")
        .dropDuplicates(["order_id", "product_id"])
        .join(refunded, "order_id", "left")
        .withColumn("kept", col("refunded").isNull())
        .groupBy("product_id")
        .agg(
            countDistinct(when(col("kept"), col("order_id"))).alias("orders"),
            spark_sum(when(col("kept"), col("quantity")).otherwise(0)).alias("units_sold"),
            spark_sum(when(~col("kept"), col("quantity")).otherwise(0)).alias("units_cancelled"),
            spark_sum(when(col("kept"), col("line_total_cents")).otherwise(0)).alias("revenue_cents"),
        )
    )
    shipped = (
        lines.where(col("event_type") == "ORDER_SHIPPED")
        .dropDuplicates(["order_id", "product_id"])
        .groupBy("product_id")
        .agg(spark_sum("quantity").alias("units_shipped"))
    )
    columns = ["orders", "units_sold", "units_cancelled", "revenue_cents", "units_shipped"]
    result = confirmed.join(shipped, "product_id", "full_outer")
    for name in columns:
        result = result.withColumn(name, coalesce(col(name), lit(0)))
    return result.select("product_id", *columns).orderBy(col("units_sold").desc())


def write_bronze_and_gold(batch: DataFrame, batch_id: int) -> None:
    if batch.isEmpty():
        return
    batch.write.mode("append").partitionBy("event_type").parquet(BRONZE_PATH)
    spark = batch.sparkSession
    # mergeSchema : les fichiers Bronze antérieurs n'ont pas la colonne items
    bronze = spark.read.option("mergeSchema", "true").parquet(BRONZE_PATH)
    compute_gold_kpis(bronze).coalesce(1).write.mode("overwrite").json(GOLD_PATH)
    compute_product_sales(bronze).coalesce(1).write.mode("overwrite").json(GOLD_PRODUCT_SALES_PATH)


def start_queries(spark: SparkSession) -> list:
    parsed = read_events(spark)

    # ── Bronze + Gold ──────────────────────────
    bronze_gold_query = (
        parsed.writeStream
        .foreachBatch(write_bronze_and_gold)
        .option("checkpointLocation", "s3a://bronze/_checkpoints/orders/")
        .queryName("orders_bronze_gold")
        .trigger(processingTime="15 seconds")
        .start()
    )

    # ── Silver : agrégations par fenêtre de 5 min (watermark 10 min) ─
    silver_agg = (
        parsed
        .withWatermark("event_time", "10 minutes")
        .groupBy(
            window(col("event_time"), "5 minutes"),
            col("event_type"),
        )
        .agg(
            count("*").alias("event_count"),
            spark_sum("total_cents").alias("total_revenue_cents"),
        )
    )

    silver_query = (
        silver_agg.writeStream
        .format("parquet")
        .option("path", SILVER_PATH)
        .option("checkpointLocation", "s3a://silver/_checkpoints/orders_agg/")
        .outputMode("append")
        .queryName("orders_silver")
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
