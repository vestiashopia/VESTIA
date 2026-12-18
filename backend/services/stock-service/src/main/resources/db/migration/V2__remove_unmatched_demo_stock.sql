DELETE FROM inventory.stock
WHERE (product_id, warehouse_id, quantity) IN (
    (4, 1, 4),
    (5, 1, 20),
    (6, 1, 10),
    (7, 1, 7),
    (8, 1, 5)
);
