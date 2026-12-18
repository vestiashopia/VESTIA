"""Index alignés sur les requêtes du service (mesures : benchmarks/results/postgres.json).

- liste des notifications : WHERE customer_email = ? ORDER BY created_at DESC
- compteur de non lues    : COUNT(*) WHERE customer_email = ? AND is_read = false
  (index partiel : ne contient que les non lues, la minorité des lignes → index-only scan)

Additive et idempotente. CONCURRENTLY : pas de verrou bloquant en production.

Revision ID: 0003_notifications_query_indexes
Revises: 0002_notifications_indexes
"""
from alembic import op

revision = "0003_notifications_query_indexes"
down_revision = "0002_notifications_indexes"
branch_labels = None
depends_on = None

INDEXES = {
    "idx_notifications_email_created": "notifications.notifications (customer_email, created_at DESC)",
    "idx_notifications_unread": "notifications.notifications (customer_email) WHERE is_read = false",
}


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for name, definition in INDEXES.items():
            op.execute(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {name} ON {definition}")


def downgrade() -> None:
    with op.get_context().autocommit_block():
        for name in INDEXES:
            op.execute(f"DROP INDEX CONCURRENTLY IF EXISTS notifications.{name}")
