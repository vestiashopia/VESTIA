"""Notifications : schéma, table et index (idempotent), après la migration initiale.

Sur Neon la table existe déjà et la version d7a201ecd59c est enregistrée :
cette migration n'ajoute que ce qui manque. Sur une base vide, d7a201ecd59c
crée la table puis celle-ci ajoute l'index sur order_id.

Revision ID: 0002_notifications_indexes
Revises: d7a201ecd59c
"""
from alembic import op

revision = "0002_notifications_indexes"
down_revision = "d7a201ecd59c"
branch_labels = None
depends_on = None

STATEMENTS = [
    "CREATE SCHEMA IF NOT EXISTS notifications",
    """CREATE TABLE IF NOT EXISTS notifications.notifications (
        id SERIAL PRIMARY KEY,
        customer_email VARCHAR(255) NOT NULL,
        channel VARCHAR(20) NOT NULL DEFAULT 'EMAIL',
        type VARCHAR(50) NOT NULL,
        subject VARCHAR(500) NOT NULL,
        body TEXT NOT NULL,
        order_id INTEGER,
        is_read BOOLEAN NOT NULL DEFAULT FALSE,
        sent BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_notifications_order_id ON notifications.notifications (order_id)",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS notifications.idx_notifications_order_id")
