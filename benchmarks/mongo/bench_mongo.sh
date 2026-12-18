#!/bin/sh
# Lance MongoDB 7 dans un conteneur jetable, exécute bench_mongo.js et écrit
# benchmarks/results/mongo.json. Aucune base du projet n'est touchée.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
OUT="$HERE/../results/mongo.json"
mkdir -p "$HERE/../results"
docker rm -f vestia-bench-mongo >/dev/null 2>&1 || true
docker run -d --name vestia-bench-mongo mongo:7 >/dev/null
docker cp "$HERE/bench_mongo.js" vestia-bench-mongo:/tmp/bench_mongo.js
trap 'docker rm -f vestia-bench-mongo >/dev/null 2>&1' EXIT
until docker exec vestia-bench-mongo mongosh --quiet --eval 'db.runCommand({ping:1}).ok' >/dev/null 2>&1; do sleep 1; done
echo "Insertion de 200 000 produits puis mesures…"
docker exec vestia-bench-mongo mongosh --quiet /tmp/bench_mongo.js | tail -1 | python3 -m json.tool --no-ensure-ascii > "$OUT"
python3 - "$OUT" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
print(f"{'Requête':34} {'config':6} {'ms':>6} {'docs lus':>9} {'clés lues':>10} {'tri mém.':>8} {'Ko':>7}")
for row in r["before"] + r["after"]:
    print(f"{row['query']:34} {row['config']:6} {row['median_ms']:>6} {row['docs_examined']:>9} "
          f"{row['keys_examined']:>10} {str(row['in_memory_sort']):>8} {row['payload_kb']:>7}")
PY
