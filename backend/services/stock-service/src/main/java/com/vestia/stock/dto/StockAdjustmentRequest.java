package com.vestia.stock.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.PositiveOrZero;

public record StockAdjustmentRequest(
        @NotNull @Positive Integer warehouseId,
        @NotNull @PositiveOrZero Integer quantity) {}
