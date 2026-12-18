-- État AVANT optimisation : tables et index tels que créés par les migrations actuelles
-- (orders 0001-0002, payments 0001-0003, notifications d7a201ecd59c + 0002).
-- Seules les colonnes utiles aux requêtes mesurées sont reprises.

DROP SCHEMA IF EXISTS orders CASCADE;
DROP SCHEMA IF EXISTS payments CASCADE;
DROP SCHEMA IF EXISTS notifications CASCADE;
CREATE SCHEMA orders;
CREATE SCHEMA payments;
CREATE SCHEMA notifications;

CREATE TABLE orders.customers (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE
);

CREATE TABLE orders.carts (
    id SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_carts_customer_id ON orders.carts (customer_id);
CREATE INDEX idx_carts_status ON orders.carts (status);

CREATE TABLE orders.orders (
    id SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES orders.customers(id),
    status TEXT NOT NULL,
    total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    subtotal_cents INTEGER,
    shipping_cents INTEGER DEFAULT 0,
    currency TEXT DEFAULT 'EUR',
    shipping_address JSONB,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    shipped_at TIMESTAMPTZ,
    tracking_number TEXT
);
CREATE INDEX idx_orders_customer_id ON orders.orders (customer_id);
CREATE INDEX idx_orders_status ON orders.orders (status);

CREATE TABLE payments.payments (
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
    customer_email VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_payments_order_id ON payments.payments (order_id);
CREATE INDEX idx_payments_customer_id ON payments.payments (customer_id);
CREATE INDEX idx_payments_customer_email ON payments.payments (customer_email);

CREATE TABLE notifications.notifications (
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
);
CREATE INDEX ix_notifications_notifications_customer_email ON notifications.notifications (customer_email);
CREATE INDEX idx_notifications_order_id ON notifications.notifications (order_id);
