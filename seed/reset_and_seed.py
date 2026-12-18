"""
Vide les bases VESTIA puis les remplit avec les données du front (seed/catalog-seed.json).

    MongoDB  (catalogue) : collection products vidée puis remplie avec les 8 produits.
    Neon     (Postgres)  : comptes, paniers, commandes, paiements, notifications et stock vidés ;
                           entrepôt + stock recréés pour chaque produit.
                           Le compte admin est recréé au redémarrage d'auth-service
                           à partir d'ADMIN_EMAIL / ADMIN_PASSWORD du fichier .env.

Usage (depuis la racine du projet) :
    pip install pymongo asyncpg
    python seed/reset_and_seed.py --yes
    docker compose restart auth-service      # recrée le compte admin

Variables lues dans .env : DATABASE_URL (Neon) et MONGODB_URI. Pour MongoDB, l'hôte
host.docker.internal (vu depuis Docker) est remplacé par localhost.
"""

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import asyncpg
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parent.parent
SEED_FILE = Path(__file__).resolve().parent / "catalog-seed.json"

# Tables métier vidées (les rôles auth.roles et l'historique des migrations sont conservés)
NEON_TABLES = [
    "notifications.notifications",
    "payments.refunds",
    "payments.payments",
    "orders.order_items",
    "orders.orders",
    "orders.cart_items",
    "orders.carts",
    "orders.customers",
    "inventory.stock",
    "inventory.warehouses",
    "auth.user_roles",
    "auth.users",
]


def read_env(path: Path) -> dict[str, str]:
    env = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip()
    return env


def mongo_target(uri: str) -> tuple[str, str]:
    parts = urlsplit(uri.replace("host.docker.internal", "localhost"))
    database = parts.path.lstrip("/") or "vestia_catalog"
    return urlunsplit((parts.scheme, parts.netloc, "/", parts.query, "")), database


def seed_mongo(uri: str, products: list[dict]) -> None:
    server_uri, database = mongo_target(uri)
    client = MongoClient(server_uri, serverSelectionTimeoutMS=5000)
    collection = client[database]["products"]
    deleted = collection.delete_many({}).deleted_count
    now = datetime.now(timezone.utc)
    collection.insert_many([{**p, "date_creation": now, "date_mise_a_jour": now} for p in products])
    print(f"MongoDB {database}.products : {deleted} supprimé(s), {len(products)} inséré(s)")
    client.close()


async def seed_neon(database_url: str, products: list[dict], stock: dict) -> None:
    # asyncpg ne connaît pas channel_binding : on garde seulement l'hôte, la base et les identifiants
    parts = urlsplit(database_url)
    dsn = urlunsplit(("postgresql", parts.netloc, parts.path, "", ""))
    conn = await asyncpg.connect(dsn, ssl="require")
    try:
        async with conn.transaction():
            await conn.execute(f"TRUNCATE {', '.join(NEON_TABLES)} RESTART IDENTITY")
            warehouse = stock["warehouse"]
            await conn.execute(
                "INSERT INTO inventory.warehouses (id, name, capacity_units) VALUES ($1, $2, $3)",
                warehouse["id"], warehouse["name"], warehouse["capacity_units"],
            )
            await conn.execute(
                "SELECT setval('inventory.warehouses_id_seq', (SELECT MAX(id) FROM inventory.warehouses))"
            )
            await conn.executemany(
                "INSERT INTO inventory.stock (product_id, warehouse_id, quantity) VALUES ($1, $2, $3)",
                [(p["id_produit"], warehouse["id"], stock["default_quantity"]) for p in products],
            )
        print(f"Neon : {len(NEON_TABLES)} tables vidées, entrepôt + stock de {len(products)} produits recréés "
              f"({stock['default_quantity']} unités chacun)")
    finally:
        await conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--yes", action="store_true", help="confirme la suppression des données")
    args = parser.parse_args()
    if not args.yes:
        print("Ce script SUPPRIME toutes les données (comptes, commandes, paiements, catalogue).")
        print("Relance avec --yes pour confirmer.")
        return 1

    env = read_env(ROOT / ".env")
    seed = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    seed_mongo(env.get("MONGODB_URI", "mongodb://localhost:27017/vestia_catalog"), seed["products"])
    asyncio.run(seed_neon(env["DATABASE_URL"], seed["products"], seed["stock"]))
    print("Terminé. Redémarre auth-service pour recréer le compte admin : docker compose restart auth-service")
    return 0


if __name__ == "__main__":
    sys.exit(main())
