"""Schéma orders : customers, carts, cart_items, orders, order_items.

Idempotent : reproduit la structure déjà présente sur Neon et ne crée que ce qui manque.

Revision ID: 0001_orders_schema
Revises:
"""
from alembic import op

revision = "0001_orders_schema"
down_revision = None
branch_labels = None
depends_on = None

STATEMENTS = [
    "CREATE SCHEMA IF NOT EXISTS orders",
    """CREATE TABLE IF NOT EXISTS orders.customers (
        id SERIAL PRIMARY KEY,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE
    )""",
    """CREATE TABLE IF NOT EXISTS orders.carts (
        id SERIAL PRIMARY KEY,
        customer_id INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'ACTIVE',
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_carts_customer_id ON orders.carts (customer_id)",
    "CREATE INDEX IF NOT EXISTS idx_carts_status ON orders.carts (status)",
    """CREATE TABLE IF NOT EXISTS orders.cart_items (
        id SERIAL PRIMARY KEY,
        cart_id INTEGER NOT NULL REFERENCES orders.carts(id) ON DELETE CASCADE,
        product_id INTEGER NOT NULL,
        sku TEXT,
        quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_cart_items_cart_id ON orders.cart_items (cart_id)",
    """CREATE TABLE IF NOT EXISTS orders.orders (
        id SERIAL PRIMARY KEY,
        customer_id INTEGER NOT NULL REFERENCES orders.customers(id),
        status TEXT NOT NULL,
        total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        subtotal_cents INTEGER,
        shipping_cents INTEGER DEFAULT 0,
        currency TEXT DEFAULT 'EUR',
        shipping_address JSONB,
        updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_orders_customer_id ON orders.orders (customer_id)",
    "CREATE INDEX IF NOT EXISTS idx_orders_status ON orders.orders (status)",
    """CREATE TABLE IF NOT EXISTS orders.order_items (
        id SERIAL PRIMARY KEY,
        order_id INTEGER NOT NULL REFERENCES orders.orders(id),
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents >= 0),
        sku TEXT,
        product_name_snapshot TEXT,
        size_snapshot TEXT,
        color_snapshot TEXT,
        line_total_cents INTEGER
    )""",
    "CREATE INDEX IF NOT EXISTS idx_order_items_order_id ON orders.order_items (order_id)",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    # Volontairement vide : on ne supprime jamais les données de commandes.
    pass
