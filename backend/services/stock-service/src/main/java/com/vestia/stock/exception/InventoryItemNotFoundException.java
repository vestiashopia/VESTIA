package com.vestia.stock.exception;

public class InventoryItemNotFoundException extends RuntimeException {

    public InventoryItemNotFoundException(Integer productId) {
        super("Aucun stock n’est configuré pour le produit " + productId + ".");
    }
}
