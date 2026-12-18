"""Tests de validation des jobs Spark (structure, imports, schémas)."""

import sys
import os
import ast

SPARK_JOBS_DIR = os.path.join(os.path.dirname(__file__), "..", "spark", "jobs")


def _parse_file(filename: str) -> ast.Module:
    filepath = os.path.join(SPARK_JOBS_DIR, filename)
    with open(filepath, "r", encoding="utf-8") as f:
        return ast.parse(f.read())


def test_stream_orders_is_valid_python():
    tree = _parse_file("stream_orders.py")
    assert isinstance(tree, ast.Module)


def test_stream_clicks_is_valid_python():
    tree = _parse_file("stream_clicks.py")
    assert isinstance(tree, ast.Module)


def test_stream_orders_has_main():
    tree = _parse_file("stream_orders.py")
    functions = [node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
    assert "main" in functions
    assert "create_spark_session" in functions


def test_stream_clicks_has_main():
    tree = _parse_file("stream_clicks.py")
    functions = [node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
    assert "main" in functions


def test_stream_orders_uses_kafka_topic():
    filepath = os.path.join(SPARK_JOBS_DIR, "stream_orders.py")
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    assert "vestia.orders.events" in content


def test_stream_clicks_uses_kafka_topic():
    filepath = os.path.join(SPARK_JOBS_DIR, "stream_clicks.py")
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    assert "vestia.clicks.events" in content


def test_stream_orders_writes_to_bronze_and_silver():
    filepath = os.path.join(SPARK_JOBS_DIR, "stream_orders.py")
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    assert "s3a://bronze/orders/" in content
    assert "s3a://silver/orders_aggregated/" in content


def test_stream_clicks_writes_to_bronze_and_silver():
    filepath = os.path.join(SPARK_JOBS_DIR, "stream_clicks.py")
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    assert "s3a://bronze/clicks/" in content
    assert "s3a://silver/trending_products/" in content


def test_both_jobs_use_minio_config():
    for filename in ["stream_orders.py", "stream_clicks.py"]:
        filepath = os.path.join(SPARK_JOBS_DIR, filename)
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        assert "fs.s3a.endpoint" in content, f"{filename} doit configurer MinIO"
        assert "fs.s3a.access.key" in content, f"{filename} doit avoir access key"
        assert "fs.s3a.path.style.access" in content, f"{filename} doit utiliser path style"


def test_stream_orders_uses_windowing():
    filepath = os.path.join(SPARK_JOBS_DIR, "stream_orders.py")
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    assert "window" in content
    assert "5 minutes" in content
    assert "watermark" in content.lower()


def test_docker_compose_valid():
    """Vérifie que docker-compose.yml est un YAML valide avec les bons services."""
    import yaml
    compose_path = os.path.join(os.path.dirname(__file__), "..", "docker-compose.yml")
    with open(compose_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    services = config["services"]
    expected = ["zookeeper", "kafka", "kafka-init", "minio", "minio-init",
                "spark-master", "spark-worker", "dashboard-api"]
    for svc in expected:
        assert svc in services, f"Service '{svc}' manquant dans docker-compose.yml"
