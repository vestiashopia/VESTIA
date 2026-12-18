"""Benchmark PostgreSQL : requêtes réelles des repositories, avant / après les index des migrations.

Lance un PostgreSQL 16 jetable dans Docker (aucune base du projet n'est touchée), charge
1 million de lignes par table (seed.sql), puis mesure chaque requête avec
EXPLAIN (ANALYZE, BUFFERS) sur 40 paramètres tirés au hasard :
  1. avec les index actuels (schema_before.sql)
  2. après ajout des index des nouvelles migrations (indexes_after.sql)

Usage : python3 benchmarks/postgres/bench_postgres.py
Résultat : benchmarks/results/postgres.json (+ tableau affiché)
"""

import json
import random
import statistics
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"
CONTAINER = "vestia-bench-postgres"
RUNS = 40

# (nom, requête « avant », requête « après », générateur de paramètre)
# Les requêtes reprennent celles des repositories SQLAlchemy.
QUERIES = [
    (
        "orders.list_orders (historique client)",
        "SELECT * FROM orders.orders WHERE customer_id = {p} ORDER BY created_at DESC",
        None,
        lambda: random.randint(1, 200000),
    ),
    (
        "orders.list_all_orders (file staff CONFIRMED)",
        "SELECT o.*, c.email FROM orders.orders o LEFT JOIN orders.customers c ON c.id = o.customer_id "
        "WHERE o.status = 'CONFIRMED' ORDER BY o.created_at ASC LIMIT 50",
        None,
        lambda: 0,
    ),
    (
        "carts.get_active_cart",
        "SELECT * FROM orders.carts WHERE customer_id = {p} AND status = 'ACTIVE'",
        None,
        lambda: random.randint(1, 200000),
    ),
    (
        "payments.get_payment_by_order",
        "SELECT * FROM payments.payments WHERE order_id = {p} ORDER BY created_at DESC LIMIT 1",
        None,
        lambda: random.randint(1, 1000000),
    ),
    (
        "payments.list_payments (client)",
        "SELECT * FROM payments.payments WHERE customer_email = 'client{p}@vestia.test' ORDER BY created_at DESC",
        None,
        lambda: random.randint(1, 200000),
    ),
    (
        "notifications.list_by_email",
        "SELECT * FROM notifications.notifications WHERE customer_email = 'client{p}@vestia.test' "
        "ORDER BY created_at DESC",
        None,
        lambda: random.randint(1, 200000),
    ),
    (
        "notifications.count_unread",
        # Avant : le repository chargeait toutes les lignes non lues puis faisait len() en Python
        "SELECT * FROM notifications.notifications WHERE customer_email = 'client{p}@vestia.test' "
        "AND is_read = false",
        # Après : COUNT(*) côté base, servi par l'index partiel (index-only scan)
        "SELECT count(*) FROM notifications.notifications WHERE customer_email = 'client{p}@vestia.test' "
        "AND is_read = false",
        lambda: random.randint(1, 200000),
    ),
]


def sh(*args: str, stdin: str | None = None) -> str:
    proc = subprocess.run(args, input=stdin, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{' '.join(args[:4])} a échoué :\n{proc.stderr.strip()}")
    return proc.stdout


def psql(sql: str) -> str:
    return sh("docker", "exec", "-i", CONTAINER, "psql", "-U", "bench", "-d", "bench",
              "-v", "ON_ERROR_STOP=1", "-qAt", stdin=sql)


def start_postgres() -> None:
    subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)
    sh("docker", "run", "-d", "--shm-size=512m", "--name", CONTAINER, "-e", "POSTGRES_USER=bench",
       "-e", "POSTGRES_PASSWORD=bench", "-e", "POSTGRES_DB=bench",
       "postgres:16-alpine", "-c", "shared_buffers=768MB", "-c", "work_mem=4MB")
    for _ in range(60):
        if subprocess.run(["docker", "exec", CONTAINER, "pg_isready", "-U", "bench"],
                          capture_output=True).returncode == 0:
            time.sleep(1)
            return
        time.sleep(1)
    raise RuntimeError("PostgreSQL n'a pas démarré")


def _summarize(plan: dict) -> dict:
    root = plan["Plan"]

    def nodes(n):
        yield n
        for child in n.get("Plans", []):
            yield from nodes(child)

    return {
        "ms": plan["Execution Time"],
        "buffers": root.get("Shared Hit Blocks", 0) + root.get("Shared Read Blocks", 0),
        "plan": " > ".join(
            n["Node Type"] + (f" ({n['Index Name']})" if "Index Name" in n else "") for n in nodes(root)
        ),
    }


def explain_many(sqls: list[str]) -> list[dict]:
    """Exécute tous les EXPLAIN ANALYZE dans une seule session psql (pas de coût docker exec)."""
    marker = "@@END@@"
    script = "".join(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {q};\n\\echo {marker}\n" for q in sqls)
    chunks = [c.strip() for c in psql(script).split(marker)]
    return [_summarize(json.loads(c)[0]) for c in chunks if c]


def prewarm() -> None:
    """Charge tables et index en mémoire : on mesure le plan d'exécution, pas le disque de la VM Docker."""
    psql("CREATE EXTENSION IF NOT EXISTS pg_prewarm;"
         "SELECT pg_prewarm(c.oid) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
         "WHERE n.nspname IN ('orders','payments','notifications') AND c.relkind IN ('r','i');")


def measure(phase: str) -> list[dict]:
    prewarm()
    rows = []
    for name, before_sql, after_sql, param in QUERIES:
        sql = after_sql if (phase == "after" and after_sql) else before_sql
        random.seed(7)  # mêmes paramètres avant et après
        sqls = [sql.format(p=param()) for _ in range(RUNS)]
        explain_many(sqls)  # passe d'échauffement
        passes = [explain_many(sqls) for _ in range(3)]
        # pour chaque paramètre : meilleur des 3 passes (élimine le bruit de la machine hôte)
        best = [min((p[i] for p in passes), key=lambda s: s["ms"]) for i in range(RUNS)]
        times = sorted(s["ms"] for s in best)
        rows.append({
            "query": name,
            "median_ms": round(statistics.median(times), 3),
            "p95_ms": round(times[int(0.95 * (len(times) - 1))], 3),
            "buffers": int(statistics.median(s["buffers"] for s in best)),
            "plan": best[-1]["plan"],
        })
    return rows


def write_cost(label: str) -> float:
    """Coût d'écriture : insertion de 3 × 20 000 lignes (commandes, paiements, notifications), médiane de 3 essais."""
    script = (
        "\\timing on\n"
        "BEGIN;\n"
        "INSERT INTO orders.orders (customer_id, status, total_cents) "
        "SELECT 1 + (g % 200000), 'PENDING_PAYMENT', 5000 FROM generate_series(1, 20000) g;\n"
        "INSERT INTO payments.payments (order_id, amount_cents, status, customer_email) "
        "SELECT g, 5000, 'SUCCEEDED', 'client' || g || '@vestia.test' FROM generate_series(1, 20000) g;\n"
        "INSERT INTO notifications.notifications (customer_email, type, subject, body) "
        "SELECT 'client' || g || '@vestia.test', 'T', 'S', 'B' FROM generate_series(1, 20000) g;\n"
        "ROLLBACK;\n"
    )
    totals = []
    for _ in range(3):
        out = psql(script)
        totals.append(sum(float(line.split()[1]) for line in out.splitlines() if line.startswith("Time:")))
    total = statistics.median(totals)
    print(f"  écriture 3×20 000 lignes ({label}) : {total:.0f} ms")
    return round(total, 1)


def index_size() -> int:
    return int(psql(
        "SELECT sum(pg_relation_size(indexrelid)) FROM pg_index i JOIN pg_class c ON c.oid = i.indrelid "
        "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname IN ('orders','payments','notifications')"
    ).strip())


def main() -> None:
    print("Démarrage de PostgreSQL 16 (conteneur jetable)…")
    start_postgres()
    try:
        psql((HERE / "schema_before.sql").read_text())
        print("Chargement de 4,2 millions de lignes…")
        t0 = time.time()
        psql((HERE / "seed.sql").read_text())
        print(f"  chargé en {time.time() - t0:.0f} s")

        print("Mesures AVANT (index actuels)…")
        before = measure("before")
        before_write, before_size = write_cost("avant"), index_size()

        psql((HERE / "indexes_after.sql").read_text())
        print("Mesures APRÈS (nouveaux index)…")
        after = measure("after")
        after_write, after_size = write_cost("après"), index_size()
    finally:
        subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)

    result = {
        "dataset": "200k clients, 1M commandes, 1M paiements, 1M paniers, 1M notifications",
        "runs_per_query": RUNS,
        "queries": [
            {"query": b["query"], "before": {k: b[k] for k in b if k != "query"},
             "after": {k: a[k] for k in a if k != "query"},
             "speedup": round(b["median_ms"] / a["median_ms"], 1) if a["median_ms"] else None}
            for b, a in zip(before, after)
        ],
        "write_cost_ms": {"before": before_write, "after": after_write},
        "index_size_mb": {"before": round(before_size / 2**20, 1), "after": round(after_size / 2**20, 1)},
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "postgres.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")

    print(f"\n{'Requête':48} {'avant (ms)':>11} {'après (ms)':>11} {'gain':>7}")
    for q in result["queries"]:
        print(f"{q['query']:48} {q['before']['median_ms']:>11} {q['after']['median_ms']:>11} {q['speedup']:>6}x")
    print(f"Taille des index : {result['index_size_mb']['before']} Mo → {result['index_size_mb']['after']} Mo")


if __name__ == "__main__":
    main()
