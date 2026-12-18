package com.vestia.stock.exception;

public class CatalogUnavailableException extends RuntimeException {

    public CatalogUnavailableException(Throwable cause) {
        super("Le service Catalogue est indisponible; le stock n’a pas été modifié.", cause);
    }
}
