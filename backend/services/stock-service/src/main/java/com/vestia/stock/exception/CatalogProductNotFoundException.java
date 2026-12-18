package com.vestia.stock.exception;

public class CatalogProductNotFoundException extends RuntimeException {

    public CatalogProductNotFoundException(Integer productId) {
        super("Le produit " + productId + " n’existe pas dans le catalogue.");
    }
}
