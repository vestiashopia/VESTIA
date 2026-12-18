INSERT INTO inventory.warehouses (id, name, capacity_units)
VALUES (1, 'Entrepôt principal', 200)
ON CONFLICT (id) DO NOTHING;

SELECT setval(
    'inventory.warehouses_id_seq',
    (SELECT MAX(id) FROM inventory.warehouses),
    true);

INSERT INTO inventory.stock (product_id, warehouse_id, quantity)
VALUES
    (1, 1, 12),
    (2, 1, 8),
    (3, 1, 15),
    (4, 1, 4),
    (5, 1, 20),
    (6, 1, 10),
    (7, 1, 7),
    (8, 1, 5)
ON CONFLICT (product_id) DO NOTHING;
