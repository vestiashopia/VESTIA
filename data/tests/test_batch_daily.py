"""Tests fonctionnels du job batch (Spark local, sans MinIO).

Exécutés dans l'image Spark (pyspark présent) :
    docker run --rm -v "$PWD/data:/data" -w /data bitnamilegacy/spark:3.5 \
      sh -c "pip install -q pytest && python -m pytest -q tests/test_batch_daily.py"
Ignorés automatiquement si pyspark n'est pas installé.
"""

import os
import sys
from datetime import datetime

import pytest

pyspark = pytest.importorskip("pyspark")
from pyspark.sql import SparkSession  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "spark", "jobs"))
import batch_daily  # noqa: E402

ORDER_SCHEMA = (
    "event_id string, event_type string, event_time timestamp, order_id long, customer_id long, "
    "total_cents long, status string, items array<struct<product_id:long,quantity:long,line_total_cents:long>>"
)


@pytest.fixture(scope="module")
def spark():
    session = (SparkSession.builder.master("local[1]").appName("test-batch")
               .config("spark.sql.shuffle.partitions", "1").config("spark.ui.enabled", "false")
               .getOrCreate())
    yield session
    session.stop()


def _orders(spark):
    t = datetime(2026, 12, 1, 10, 0)
    item = [(10, 2, 5000)]
    rows = [
        ("e1", "ORDER_CONFIRMED", t, 1, 100, 5000, "CONFIRMED", item),
        ("e1", "ORDER_CONFIRMED", t, 1, 100, 5000, "CONFIRMED", item),       # doublon
        ("e2", "ORDER_CONFIRMED", t, 2, 200, 3000, "CONFIRMED", [(11, 1, 3000)]),
        ("e3", "ORDER_CANCELLED", t, 2, 200, 3000, "CANCELLED", None),        # remboursée
        ("e4", "ORDER_CONFIRMED", None, 3, 300, 1000, "CONFIRMED", item),     # sans date
    ]
    return spark.createDataFrame(rows, ORDER_SCHEMA)


def test_clean_source_dedups_rejects_and_counts(spark):
    result = batch_daily.clean_source(_orders(spark), batch_daily.SOURCES["orders"], salt="s")
    assert result["metrics"] == {"raw_events": 5, "duplicates": 1, "rejected": 1, "clean_events": 3}
    assert result["clean"].count() == 3


def test_pseudonymize_removes_customer_id_and_keeps_distinct_counts(spark):
    clean = batch_daily.clean_source(_orders(spark), batch_daily.SOURCES["orders"], salt="s")["clean"]
    assert "customer_id" not in clean.columns
    keys = {r.customer_key for r in clean.select("customer_key").collect()}
    assert len(keys) == 2 and all(len(k) == 64 for k in keys)
    other_salt = batch_daily.clean_source(_orders(spark), batch_daily.SOURCES["orders"], salt="t")["clean"]
    assert keys.isdisjoint({r.customer_key for r in other_salt.select("customer_key").collect()})


def test_sales_by_product_excludes_refunded_orders_and_joins_catalog(spark):
    clean = batch_daily.clean_source(_orders(spark), batch_daily.SOURCES["orders"], salt="s")["clean"]
    catalog = spark.createDataFrame(
        [(10, "Robe satin", "robes", "VESTIA", 2500, "actif")], batch_daily.catalog_schema)
    rows = batch_daily.compute_sales_by_product(clean, catalog).collect()
    assert len(rows) == 1  # la commande 2 a été remboursée
    row = rows[0]
    assert (row.report_date, row.product_id, row.name, row.category) == ("2026-12-01", 10, "Robe satin", "robes")
    assert (row.orders, row.units_sold, row.revenue_cents) == (1, 2, 5000)


def test_sales_by_category_aggregates_products(spark):
    sales = spark.createDataFrame(
        [("2026-12-01", 1, "A", "robes", "", 1, 2, 100), ("2026-12-01", 2, "B", "robes", "", 2, 3, 200)],
        "report_date string, product_id long, name string, category string, brand string, "
        "orders long, units_sold long, revenue_cents long")
    row = batch_daily.compute_sales_by_category(sales).collect()[0]
    assert (row.category, row.orders, row.units_sold, row.revenue_cents, row.products_sold) == ("robes", 3, 5, 300, 2)


def test_quality_rows_compute_rate():
    rows = batch_daily.quality_rows("2026-12-01", {"orders": {
        "raw_events": 4, "duplicates": 1, "rejected": 1, "clean_events": 2}})
    assert rows[0]["quality_rate"] == 0.5 and rows[0]["source"] == "orders"


def test_fetch_catalog_returns_empty_list_when_api_is_down():
    assert batch_daily.fetch_catalog("http://127.0.0.1:9", timeout=0.5) == []
