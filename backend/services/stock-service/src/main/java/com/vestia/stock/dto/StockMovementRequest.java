package com.vestia.stock.dto;

import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;

/** Réservation ou libération de stock demandée par le service commandes. */
public record StockMovementRequest(
        @NotNull @Positive Integer productId,
        @NotNull @Positive Integer quantity) {}
