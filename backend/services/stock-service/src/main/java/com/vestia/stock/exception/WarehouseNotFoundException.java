package com.vestia.stock.exception;

public class WarehouseNotFoundException extends RuntimeException {

    public WarehouseNotFoundException(Integer warehouseId) {
        super("Entrepôt introuvable : " + warehouseId + ".");
    }
}
