"""Préparation des commandes : date d'expédition et numéro de suivi.

Statuts : PENDING_PAYMENT → CONFIRMED (payée, à préparer) → SHIPPED (expédiée par la logistique).

Revision ID: 0002_orders_fulfillment
Revises: 0001_orders_schema
"""
from alembic import op

revision = "0002_orders_fulfillment"
down_revision = "0001_orders_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE orders.orders ADD COLUMN IF NOT EXISTS shipped_at TIMESTAMPTZ")
    op.execute("ALTER TABLE orders.orders ADD COLUMN IF NOT EXISTS tracking_number TEXT")


def downgrade() -> None:
    op.execute("ALTER TABLE orders.orders DROP COLUMN IF EXISTS tracking_number")
    op.execute("ALTER TABLE orders.orders DROP COLUMN IF EXISTS shipped_at")
