#!/bin/sh
# Lance bench_spark.py dans l'image Spark du projet (local[2]) et écrit benchmarks/results/spark.json.
# Les fichiers sont copiés dans le conteneur (docker cp) plutôt que montés : plus robuste avec
# le partage de fichiers de Docker Desktop sur macOS.
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$ROOT/benchmarks/results"
docker rm -f vestia-bench-spark >/dev/null 2>&1 || true
docker create --name vestia-bench-spark bitnamilegacy/spark:3.5 python /bench/bench_spark.py >/dev/null
trap 'docker rm -f vestia-bench-spark >/dev/null 2>&1' EXIT
docker cp "$ROOT/data/spark/jobs/." vestia-bench-spark:/opt/spark-jobs/
docker cp "$ROOT/benchmarks/spark/." vestia-bench-spark:/bench/
docker start -a vestia-bench-spark 2>/dev/null | grep '^RESULT ' | sed 's/^RESULT //' \
  | python3 -m json.tool --no-ensure-ascii > "$ROOT/benchmarks/results/spark.json"
cat "$ROOT/benchmarks/results/spark.json"
