package com.vestia.catalog.exception;

public class ProductNotFoundException extends RuntimeException {

    public ProductNotFoundException(int productId) {
        super("Le produit " + productId + " est introuvable.");
    }
}
