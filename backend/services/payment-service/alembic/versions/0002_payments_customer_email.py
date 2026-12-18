"""payments.customer_email : rattache chaque paiement au compte (claim sub du JWT).

Revision ID: 0002_payments_customer_email
Revises: 0001_payments_schema
"""
from alembic import op

revision = "0002_payments_customer_email"
down_revision = "0001_payments_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE payments.payments ADD COLUMN IF NOT EXISTS customer_email VARCHAR(255)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_payments_customer_email ON payments.payments (customer_email)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS payments.idx_payments_customer_email")
    op.execute("ALTER TABLE payments.payments DROP COLUMN IF EXISTS customer_email")
