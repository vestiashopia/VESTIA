package com.vestia.stock.exception;

public class InsufficientStockException extends RuntimeException {

    public InsufficientStockException(Integer productId, Integer requested) {
        super("Stock insuffisant pour le produit " + productId
                + " (quantité demandée : " + requested + ").");
    }
}
