"""Benchmark Spark : trois optimisations du pipeline, mesurées sur 500 000 événements commandes.

  A. Compaction (job batch_daily) : Bronze tel qu'écrit par le streaming (beaucoup de petits
     fichiers, un lot toutes les 15 s) contre Silver compacté (un fichier par jour).
  B. spark.sql.shuffle.partitions : 200 (défaut Spark) contre 4 (valeur du docker-compose).
  C. Partitionnement de Bronze par event_type : lecture d'un seul type d'événement.

La requête mesurée est compute_gold_kpis de stream_orders.py (celle que le streaming relance
à chaque micro-batch). Exécution (Spark local[2], comme le worker du docker-compose) :
    sh benchmarks/spark/bench_spark.sh
"""

import json
import random
import statistics
import sys
import time
from datetime import datetime, timedelta

sys.path.insert(0, "/opt/spark-jobs")
from pyspark.sql import SparkSession  # noqa: E402
from pyspark.sql.functions import col  # noqa: E402

import stream_orders  # noqa: E402

EVENTS = 500_000
SMALL_FILES = 2_000   # ≈ 8 h de streaming à 15 s par micro-batch, 1 fichier par lot
RUNS = 5
BASE = "/tmp/bench"


def make_events(spark):
    random.seed(1)
    types = ["ORDER_CREATED"] * 4 + ["ORDER_CONFIRMED"] * 3 + ["ORDER_SHIPPED"] * 2 + ["ORDER_CANCELLED"]
    start = datetime(2026, 11, 1)
    rows = []
    for i in range(EVENTS):
        et = random.choice(types)
        rows.append((
            f"evt-{i}", et, start + timedelta(seconds=i * 5), "orders-service", i // 3,
            random.randint(1, 20000), random.randint(1990, 30000), random.randint(1, 4),
            "CANCELLED" if et == "ORDER_CANCELLED" else "CONFIRMED",
        ))
    return spark.createDataFrame(
        rows, "event_id string, event_type string, event_time timestamp, service string, order_id long, "
              "customer_id long, total_cents long, item_count long, status string")


def timed(fn) -> float:
    fn()  # échauffement (JIT, cache de métadonnées)
    samples = []
    for _ in range(RUNS):
        t0 = time.perf_counter()
        fn()
        samples.append(time.perf_counter() - t0)
    return round(statistics.median(samples) * 1000)


def gold_kpis(spark, path):
    return lambda: stream_orders.compute_gold_kpis(spark.read.parquet(path)).collect()


def main():
    spark = (SparkSession.builder.master("local[2]").appName("bench")
             .config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "4")
             .config("spark.driver.memory", "1g").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    events = make_events(spark).cache()
    events.count()

    # Bronze tel qu'écrit par le streaming : partitionné par event_type, beaucoup de petits fichiers
    events.repartition(SMALL_FILES).write.mode("overwrite").partitionBy("event_type").parquet(f"{BASE}/small")
    # Silver compacté par le batch
    events.coalesce(1).write.mode("overwrite").partitionBy("event_type").parquet(f"{BASE}/compacted")
    # Même données sans partitionnement (pour C)
    events.coalesce(1).write.mode("overwrite").parquet(f"{BASE}/flat")

    def files(path):
        jvm = spark._jvm
        fs = jvm.org.apache.hadoop.fs.FileSystem.getLocal(spark._jsc.hadoopConfiguration())
        it = fs.listFiles(jvm.org.apache.hadoop.fs.Path(path), True)
        n = 0
        while it.hasNext():
            if it.next().getPath().getName().endswith(".parquet"):
                n += 1
        return n

    result = {"events": EVENTS, "runs": RUNS}

    small_ms = timed(gold_kpis(spark, f"{BASE}/small"))
    compact_ms = timed(gold_kpis(spark, f"{BASE}/compacted"))
    result["A_compaction"] = {
        "before": {"files": files(f"{BASE}/small"), "median_ms": small_ms},
        "after": {"files": files(f"{BASE}/compacted"), "median_ms": compact_ms},
        "speedup": round(small_ms / compact_ms, 1),
    }

    spark.conf.set("spark.sql.shuffle.partitions", "200")
    p200 = timed(gold_kpis(spark, f"{BASE}/compacted"))
    spark.conf.set("spark.sql.shuffle.partitions", "4")
    p4 = timed(gold_kpis(spark, f"{BASE}/compacted"))
    result["B_shuffle_partitions"] = {
        "before": {"partitions": 200, "median_ms": p200},
        "after": {"partitions": 4, "median_ms": p4},
        "speedup": round(p200 / p4, 1),
    }

    def shipped(path):
        return lambda: spark.read.parquet(path).where(col("event_type") == "ORDER_SHIPPED") \
            .groupBy("customer_id").count().collect()

    flat_ms = timed(shipped(f"{BASE}/flat"))
    part_ms = timed(shipped(f"{BASE}/compacted"))
    result["C_partition_pruning"] = {
        "before": {"layout": "non partitionné", "median_ms": flat_ms},
        "after": {"layout": "partitionBy(event_type)", "median_ms": part_ms},
        "speedup": round(flat_ms / part_ms, 1),
    }
    print("RESULT " + json.dumps(result, ensure_ascii=False))
    spark.stop()


if __name__ == "__main__":
    main()
