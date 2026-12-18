"""Index alignés sur les requêtes du service (mesures : benchmarks/results/postgres.json).

- paiement d'une commande : WHERE order_id = ? ORDER BY created_at DESC LIMIT 1
- paiements d'un client  : WHERE customer_email = ? ORDER BY created_at DESC

Additive et idempotente. CONCURRENTLY : pas de verrou bloquant en production.

Revision ID: 0004_payments_query_indexes
Revises: 0003_payments_card
"""
from alembic import op

revision = "0004_payments_query_indexes"
down_revision = "0003_payments_card"
branch_labels = None
depends_on = None

INDEXES = {
    "idx_payments_order_created": "payments.payments (order_id, created_at DESC)",
    "idx_payments_email_created": "payments.payments (customer_email, created_at DESC)",
}


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for name, definition in INDEXES.items():
            op.execute(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {name} ON {definition}")


def downgrade() -> None:
    with op.get_context().autocommit_block():
        for name in INDEXES:
            op.execute(f"DROP INDEX CONCURRENTLY IF EXISTS payments.{name}")
