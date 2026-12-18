"""
Job BATCH quotidien : complète le streaming (run_pipeline.py) par un traitement planifié.

Le streaming calcule les indicateurs en continu (Gold, toutes les 15 s). Ce job, lancé
une fois par jour par le service docker-compose « spark-batch », fait ce qu'un flux ne
peut pas faire efficacement :

  1. Ingestion d'une source hors Kafka : instantané du catalogue (MongoDB, via l'API
     catalog-service)                        → s3a://bronze/catalog/snapshot_date=J/
  2. Nettoyage + compaction de Bronze : dédoublonnage par event_id, contrôles qualité,
     pseudonymisation de customer_id, partition par jour, un fichier par partition
                                             → s3a://silver/<source>_clean/event_date=J/
     Les lignes invalides sont isolées       → s3a://silver/_quarantine/<source>/
  3. Rapports finaux (zone Platinum), sans aucune donnée personnelle :
       ventes par produit enrichies du catalogue  → s3a://platinum/sales_by_product/
       ventes par catégorie et par jour           → s3a://platinum/sales_by_category/
       rapport de qualité des données             → s3a://platinum/data_quality/
       export CSV de la veille pour la finance    → s3a://platinum/exports/

Pourquoi la compaction : chaque micro-batch du streaming écrit de petits fichiers Parquet
(un par partition toutes les 15 s, soit des milliers par jour). Les relire coûte surtout
en ouverture de fichiers ; Silver regroupe un jour en un fichier. Gain mesuré :
benchmarks/results/spark.json.

Exécution autonome :
    spark-submit --packages org.apache.hadoop:hadoop-aws:3.3.4 /opt/spark-jobs/batch_daily.py
"""

import json
import os
import urllib.request
from datetime import date, datetime, timedelta, timezone

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import (
    coalesce,
    col,
    concat,
    count,
    countDistinct,
    explode,
    lit,
    sha2,
    sum as spark_sum,
    to_date,
    when,
)
from pyspark.sql.types import (
    DoubleType,
    LongType,
    StringType,
    StructField,
    StructType,
)

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "http://minio:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "vestia-admin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "vestia-secret-2024")
CATALOG_URL = os.getenv("CATALOG_SERVICE_URL", "http://catalog-service:8082")
# Sel de pseudonymisation : sans lui, un hash de customer_id se retrouve par force brute
PSEUDO_SALT = os.getenv("LAKEHOUSE_PSEUDO_SALT", "change-me-lakehouse-salt")

# Sources Bronze (écrites par le streaming) et colonnes obligatoires de chacune
SOURCES = {
    "orders": ["event_id", "event_type", "event_time", "order_id"],
    "payments": ["event_id", "event_type", "event_time", "order_id"],
    "stock": ["event_id", "event_type", "event_time", "product_id"],
    "clicks": ["event_id", "event_type", "event_time"],
    "notifications": ["event_id", "event_type", "event_time"],
}

catalog_schema = StructType([
    StructField("product_id", LongType()),
    StructField("name", StringType()),
    StructField("category", StringType()),
    StructField("brand", StringType()),
    StructField("price_cents", LongType()),
    StructField("status", StringType()),
])

quality_schema = StructType([
    StructField("report_date", StringType()),
    StructField("source", StringType()),
    StructField("raw_events", LongType()),
    StructField("duplicates", LongType()),
    StructField("rejected", LongType()),
    StructField("clean_events", LongType()),
    StructField("quality_rate", DoubleType()),
])

def create_spark_session(app_name: str = "VESTIA Daily Batch") -> SparkSession:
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
        # N'écrase que les partitions (jours) recalculées, pas tout l'historique
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        .config("spark.sql.shuffle.partitions", "4")
        .getOrCreate()
    )


# ── 1. Source catalogue (MongoDB via l'API REST) ─────────────────────────────

def fetch_catalog(base_url: str = CATALOG_URL, timeout: float = 10.0) -> list[dict]:
    """Produits du catalogue (clés françaises de l'API) normalisés ; [] si l'API est injoignable."""
    try:
        with urllib.request.urlopen(f"{base_url}/api/v1/products", timeout=timeout) as response:
            raw = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 — le batch continue avec le dernier instantané
        print(f"[batch] catalogue injoignable ({exc}) : instantané du jour ignoré", flush=True)
        return []
    return [
        {
            "product_id": p.get("id_produit"),
            "name": p.get("nom"),
            "category": p.get("categorie"),
            "brand": p.get("marque"),
            "price_cents": p.get("prix_centimes"),
            "status": p.get("statut"),
        }
        for p in raw
        if p.get("id_produit") is not None
    ]


# ── 2. Nettoyage Bronze → Silver ─────────────────────────────────────────────

def pseudonymize(df: DataFrame, salt: str = PSEUDO_SALT) -> DataFrame:
    """Remplace customer_id par un pseudonyme stable (SHA-256 salé) : les comptages de clients
    distincts restent exacts, mais l'identifiant réel ne quitte pas Bronze."""
    if "customer_id" not in df.columns:
        return df
    return df.withColumn(
        "customer_key",
        when(col("customer_id").isNotNull(), sha2(concat(lit(salt), col("customer_id").cast(StringType())), 256)),
    ).drop("customer_id")


def split_valid(df: DataFrame, required: list[str]) -> tuple[DataFrame, DataFrame]:
    """(lignes valides, lignes rejetées) : une colonne obligatoire nulle rend la ligne invalide."""
    present = [c for c in required if c in df.columns]
    missing = [c for c in required if c not in df.columns]
    if missing:  # colonne absente du Bronze : toute la source est rejetée
        return df.limit(0), df.withColumn("reject_reason", lit(f"missing columns: {','.join(missing)}"))
    condition = None
    for name in present:
        clause = col(name).isNull()
        condition = clause if condition is None else (condition | clause)
    rejected = df.where(condition).withColumn("reject_reason", lit("null required field"))
    return df.where(~condition), rejected


def clean_source(bronze: DataFrame, required: list[str], salt: str = PSEUDO_SALT) -> dict:
    """Nettoie une source Bronze. Renvoie les DataFrames et les compteurs qualité."""
    raw_count = bronze.count()
    deduped = bronze.dropDuplicates(["event_id"])
    deduped_count = deduped.count()
    valid, rejected = split_valid(deduped, required)
    clean = pseudonymize(valid, salt).withColumn("event_date", to_date(col("event_time")))
    rejected_count = rejected.count()
    return {
        "clean": clean,
        "rejected": pseudonymize(rejected, salt),
        "metrics": {
            "raw_events": raw_count,
            "duplicates": raw_count - deduped_count,
            "rejected": rejected_count,
            "clean_events": deduped_count - rejected_count,
        },
    }


# ── 3. Rapports Platinum ─────────────────────────────────────────────────────

def compute_sales_by_product(orders_clean: DataFrame, catalog: DataFrame) -> DataFrame:
    """Par jour et par produit : pièces vendues et chiffre d'affaires des commandes confirmées
    non remboursées, enrichis du nom / catégorie / marque du catalogue."""
    if "items" not in orders_clean.columns:
        return orders_clean.sparkSession.createDataFrame(
            [], "report_date string, product_id long, name string, category string, brand string, "
                "orders long, units_sold long, revenue_cents long")
    refunded = (
        orders_clean.where((col("event_type") == "ORDER_CANCELLED") & (col("status") == "CANCELLED"))
        .select("order_id").distinct()
    )
    lines = (
        orders_clean.where((col("event_type") == "ORDER_CONFIRMED") & col("items").isNotNull())
        .join(refunded, "order_id", "left_anti")
        .select("event_date", "order_id", explode("items").alias("item"))
        .select(
            col("event_date").cast(StringType()).alias("report_date"),
            "order_id",
            col("item.product_id").alias("product_id"),
            col("item.quantity").alias("quantity"),
            col("item.line_total_cents").alias("line_total_cents"),
        )
        .dropDuplicates(["order_id", "product_id"])
    )
    sales = lines.groupBy("report_date", "product_id").agg(
        countDistinct("order_id").alias("orders"),
        spark_sum("quantity").alias("units_sold"),
        spark_sum("line_total_cents").alias("revenue_cents"),
    )
    return (
        sales.join(catalog.select("product_id", "name", "category", "brand"), "product_id", "left")
        .select(
            "report_date", "product_id",
            coalesce(col("name"), lit("Produit inconnu")).alias("name"),
            coalesce(col("category"), lit("non classé")).alias("category"),
            coalesce(col("brand"), lit("")).alias("brand"),
            "orders", "units_sold", "revenue_cents",
        )
        .orderBy("report_date", col("revenue_cents").desc())
    )


def compute_sales_by_category(sales_by_product: DataFrame) -> DataFrame:
    return (
        sales_by_product.groupBy("report_date", "category")
        .agg(
            spark_sum("orders").alias("orders"),
            spark_sum("units_sold").alias("units_sold"),
            spark_sum("revenue_cents").alias("revenue_cents"),
            count("product_id").alias("products_sold"),
        )
        .orderBy("report_date", col("revenue_cents").desc())
    )


def quality_rows(report_date: str, metrics: dict[str, dict]) -> list[dict]:
    rows = []
    for source, m in sorted(metrics.items()):
        raw = m["raw_events"] or 0
        rows.append({
            "report_date": report_date,
            "source": source,
            **m,
            "quality_rate": round(m["clean_events"] / raw, 4) if raw else None,
        })
    return rows


# ── Orchestration (I/O MinIO) ────────────────────────────────────────────────

def _read_parquet(spark: SparkSession, path: str) -> DataFrame | None:
    try:
        return spark.read.option("mergeSchema", "true").parquet(path)
    except Exception:  # noqa: BLE001 — la source n'a encore reçu aucun événement
        return None


def run(spark: SparkSession, today: str | None = None) -> dict:
    today = today or datetime.now(timezone.utc).date().isoformat()
    summary: dict = {"report_date": today, "sources": {}}

    # 1. Instantané du catalogue (source MongoDB)
    products = fetch_catalog()
    if products:
        (spark.createDataFrame(products, catalog_schema).withColumn("snapshot_date", lit(today))
         .coalesce(1).write.mode("overwrite").partitionBy("snapshot_date").parquet("s3a://bronze/catalog/"))
    summary["catalog_products"] = len(products)
    catalog_all = _read_parquet(spark, "s3a://bronze/catalog/")
    if catalog_all is not None:
        latest = catalog_all.agg({"snapshot_date": "max"}).first()[0]
        catalog = catalog_all.where(col("snapshot_date") == latest)
    else:
        catalog = spark.createDataFrame([], catalog_schema)

    # 2. Bronze → Silver (nettoyé, pseudonymisé, compacté : 1 fichier par jour)
    metrics: dict[str, dict] = {}
    orders_clean = None
    for source, required in SOURCES.items():
        bronze = _read_parquet(spark, f"s3a://bronze/{source}/")
        if bronze is None:
            continue
        result = clean_source(bronze, required)
        clean = result["clean"]
        clean.repartition("event_date").write.mode("overwrite").partitionBy("event_date") \
            .parquet(f"s3a://silver/{source}_clean/")
        if result["metrics"]["rejected"]:
            result["rejected"].coalesce(1).write.mode("overwrite").parquet(f"s3a://silver/_quarantine/{source}/")
        metrics[source] = result["metrics"]
        if source == "orders":
            orders_clean = spark.read.parquet("s3a://silver/orders_clean/")  # relu compacté
    summary["sources"] = metrics

    # 3. Platinum
    if orders_clean is not None:
        by_product = compute_sales_by_product(orders_clean, catalog).cache()
        by_product.coalesce(1).write.mode("overwrite").json("s3a://platinum/sales_by_product/")
        compute_sales_by_category(by_product).coalesce(1).write.mode("overwrite") \
            .json("s3a://platinum/sales_by_category/")
        # Export CSV de la veille : la dernière journée complète au moment du batch nocturne
        export_day = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
        (by_product.where(col("report_date") == export_day).coalesce(1).write.mode("overwrite")
         .option("header", "true").csv(f"s3a://platinum/exports/sales_by_product_{export_day}/"))
        summary["export_date"] = export_day
        summary["platinum_rows"] = by_product.count()
        by_product.unpersist()

    rows = quality_rows(today, metrics)
    if rows:
        spark.createDataFrame(rows, quality_schema).coalesce(1).write.mode("overwrite").json("s3a://platinum/data_quality/")
    return summary


def main():
    spark = create_spark_session()
    spark.sparkContext.setLogLevel("WARN")
    started = datetime.now(timezone.utc)
    summary = run(spark)
    summary["duration_s"] = round((datetime.now(timezone.utc) - started).total_seconds(), 1)
    print(f"[batch] terminé : {json.dumps(summary, ensure_ascii=False)}", flush=True)
    spark.stop()


if __name__ == "__main__":
    main()
