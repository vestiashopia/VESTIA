-- Jeu de données synthétique au volume d'une plateforme en production :
--   200 000 clients, 1 000 000 de commandes, 1 000 000 de paiements,
--   1 000 000 de paniers (historique), 1 000 000 de notifications.
-- Les commandes sont créées dans l'ordre chronologique ; les plus récentes
-- (2 %) sont encore à préparer (CONFIRMED) ou en attente de paiement.

SELECT setseed(0.42);

INSERT INTO orders.customers (name, email)
SELECT 'Client ' || g, 'client' || g || '@vestia.test'
FROM generate_series(1, 200000) g;

INSERT INTO orders.orders (customer_id, status, total_cents, created_at, subtotal_cents, shipping_cents)
SELECT
    1 + floor(random() * 200000)::int,
    CASE
        WHEN g > 980000 AND random() < 0.8 THEN 'CONFIRMED'
        WHEN g > 980000 THEN 'PENDING_PAYMENT'
        WHEN random() < 0.12 THEN 'CANCELLED'
        ELSE 'SHIPPED'
    END,
    t.total, now() - ((1000000 - g) * interval '60 seconds'), t.total - 490, 490
FROM generate_series(1, 1000000) g
CROSS JOIN LATERAL (SELECT 1990 + floor(random() * 30000)::int + g * 0 AS total) t;

INSERT INTO payments.payments (order_id, customer_id, amount_cents, status, customer_email, idempotency_key, created_at)
SELECT o.id, o.customer_id, o.total_cents,
       CASE WHEN o.status = 'CANCELLED' THEN 'REFUNDED' ELSE 'SUCCEEDED' END,
       'client' || o.customer_id || '@vestia.test', 'order-' || o.id, o.created_at + interval '5 seconds'
FROM orders.orders o;

INSERT INTO orders.carts (customer_id, status, created_at)
SELECT 1 + floor(random() * 200000)::int,
       CASE WHEN g > 900000 THEN 'ACTIVE' ELSE 'CONVERTED' END,
       now() - ((1000000 - g) * interval '60 seconds')
FROM generate_series(1, 1000000) g;

INSERT INTO notifications.notifications (customer_email, type, subject, body, order_id, is_read, sent, created_at)
SELECT 'client' || (1 + floor(random() * 200000)::int) || '@vestia.test',
       'ORDER_CONFIRMED', 'Votre commande est confirmée', repeat('Merci pour votre commande. ', 20),
       g, random() < 0.9, true, now() - ((1000000 - g) * interval '60 seconds')
FROM generate_series(1, 1000000) g;

VACUUM ANALYZE;
