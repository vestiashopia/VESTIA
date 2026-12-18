"""payments.card_brand / card_last4 : carte utilisée (marque + 4 derniers chiffres uniquement).

Revision ID: 0003_payments_card
Revises: 0002_payments_customer_email
"""
from alembic import op

revision = "0003_payments_card"
down_revision = "0002_payments_customer_email"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE payments.payments ADD COLUMN IF NOT EXISTS card_brand VARCHAR(20)")
    op.execute("ALTER TABLE payments.payments ADD COLUMN IF NOT EXISTS card_last4 VARCHAR(4)")


def downgrade() -> None:
    op.execute("ALTER TABLE payments.payments DROP COLUMN IF EXISTS card_last4")
    op.execute("ALTER TABLE payments.payments DROP COLUMN IF EXISTS card_brand")
