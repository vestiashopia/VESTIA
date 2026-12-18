"""create notifications table

Revision ID: d7a201ecd59c
Revises:
Create Date: 2026-12-12 22:48:52.225846

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'd7a201ecd59c'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'notifications',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('customer_email', sa.String(255), nullable=False),
        sa.Column('channel', sa.String(20), nullable=False, server_default='EMAIL'),
        sa.Column('type', sa.String(50), nullable=False),
        sa.Column('subject', sa.String(500), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('order_id', sa.Integer(), nullable=True),
        sa.Column('is_read', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('sent', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        schema='notifications'
    )
    op.create_index(
        'ix_notifications_notifications_customer_email',
        'notifications',
        ['customer_email'],
        unique=False,
        schema='notifications'
    )


def downgrade() -> None:
    op.drop_index(
        'ix_notifications_notifications_customer_email',
        table_name='notifications',
        schema='notifications'
    )
    op.drop_table('notifications', schema='notifications')
