"""Schéma payments : payments (+ colonnes manquantes) et refunds.

Idempotent. La table payments existait déjà sur Neon sans les colonnes
provider_ref et failure_reason utilisées par le modèle SQLAlchemy.

Revision ID: 0001_payments_schema
Revises:
"""
from alembic import op

revision = "0001_payments_schema"
down_revision = None
branch_labels = None
depends_on = None

STATEMENTS = [
    "CREATE SCHEMA IF NOT EXISTS payments",
    """CREATE TABLE IF NOT EXISTS payments.payments (
        id SERIAL PRIMARY KEY,
        order_id INTEGER NOT NULL,
        customer_id INTEGER,
        amount_cents BIGINT NOT NULL CHECK (amount_cents >= 0),
        currency TEXT DEFAULT 'EUR',
        status TEXT NOT NULL,
        provider TEXT DEFAULT 'stripe_mock',
        provider_ref VARCHAR(255),
        failure_reason VARCHAR(500),
        idempotency_key TEXT UNIQUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
    )""",
    "ALTER TABLE payments.payments ADD COLUMN IF NOT EXISTS provider_ref VARCHAR(255)",
    "ALTER TABLE payments.payments ADD COLUMN IF NOT EXISTS failure_reason VARCHAR(500)",
    "CREATE INDEX IF NOT EXISTS idx_payments_order_id ON payments.payments (order_id)",
    "CREATE INDEX IF NOT EXISTS idx_payments_customer_id ON payments.payments (customer_id)",
    """CREATE TABLE IF NOT EXISTS payments.refunds (
        id SERIAL PRIMARY KEY,
        payment_id INTEGER NOT NULL REFERENCES payments.payments(id),
        amount_cents BIGINT NOT NULL CHECK (amount_cents > 0),
        status VARCHAR(30) NOT NULL DEFAULT 'PENDING',
        reason VARCHAR(500),
        provider_ref VARCHAR(255),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_refunds_payment_id ON payments.refunds (payment_id)",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS payments.refunds")
