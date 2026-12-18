-- État APRÈS optimisation : index ajoutés par les migrations
--   orders-service        0003_orders_query_indexes
--   payment-service       0004_payments_query_indexes
--   notification-service  0003_notifications_query_indexes
-- Chaque index suit exactement le WHERE + ORDER BY d'une requête des repositories.

CREATE INDEX IF NOT EXISTS idx_orders_customer_created ON orders.orders (customer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_status_created ON orders.orders (status, created_at);
CREATE INDEX IF NOT EXISTS idx_carts_active_customer ON orders.carts (customer_id) WHERE status = 'ACTIVE';

CREATE INDEX IF NOT EXISTS idx_payments_order_created ON payments.payments (order_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_payments_email_created ON payments.payments (customer_email, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_notifications_email_created
    ON notifications.notifications (customer_email, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notifications_unread
    ON notifications.notifications (customer_email) WHERE is_read = false;

ANALYZE;
