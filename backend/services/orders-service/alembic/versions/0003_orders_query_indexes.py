"""Index alignés sur les requêtes du service (mesures : benchmarks/results/postgres.json).

- historique client : WHERE customer_id = ? ORDER BY created_at DESC
- file de préparation staff : WHERE status = ? ORDER BY created_at ASC LIMIT n
- panier actif : WHERE customer_id = ? AND status = 'ACTIVE' (index partiel : seuls les paniers actifs)

Additive et idempotente : les index existants sont conservés.
CONCURRENTLY évite de bloquer les écritures pendant la création sur une base en production.

Revision ID: 0003_orders_query_indexes
Revises: 0002_orders_fulfillment
"""
from alembic import op

revision = "0003_orders_query_indexes"
down_revision = "0002_orders_fulfillment"
branch_labels = None
depends_on = None

INDEXES = {
    "idx_orders_customer_created": "orders.orders (customer_id, created_at DESC)",
    "idx_orders_status_created": "orders.orders (status, created_at)",
    "idx_carts_active_customer": "orders.carts (customer_id) WHERE status = 'ACTIVE'",
}


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for name, definition in INDEXES.items():
            op.execute(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {name} ON {definition}")


def downgrade() -> None:
    with op.get_context().autocommit_block():
        for name in INDEXES:
            op.execute(f"DROP INDEX CONCURRENTLY IF EXISTS orders.{name}")
