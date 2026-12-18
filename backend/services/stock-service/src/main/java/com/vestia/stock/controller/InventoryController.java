package com.vestia.stock.controller;

import com.vestia.stock.dto.InventoryResponse;
import com.vestia.stock.dto.StockAdjustmentRequest;
import com.vestia.stock.dto.StockMovementRequest;
import com.vestia.stock.service.InventoryService;
import jakarta.validation.Valid;
import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/inventory")
public class InventoryController {

    private final InventoryService inventoryService;

    public InventoryController(InventoryService inventoryService) {
        this.inventoryService = inventoryService;
    }

    @GetMapping("/products")
    public List<InventoryResponse> getInventory() {
        return inventoryService.getInventory();
    }

    @GetMapping("/products/{productId}")
    public InventoryResponse getStock(@PathVariable Integer productId) {
        return inventoryService.getStock(productId);
    }

    @PutMapping("/products/{productId}")
    public InventoryResponse updateStock(
            @PathVariable Integer productId,
            @Valid @RequestBody StockAdjustmentRequest request) {
        return inventoryService.updateStock(productId, request);
    }

    /** Appelé par le service commandes : décrémente le stock ou renvoie 409. */
    @PostMapping("/reserve")
    public InventoryResponse reserve(@Valid @RequestBody StockMovementRequest request) {
        return inventoryService.reserve(request);
    }

    /** Appelé par le service commandes (annulation ou échec de paiement). */
    @PostMapping("/release")
    public InventoryResponse release(@Valid @RequestBody StockMovementRequest request) {
        return inventoryService.release(request);
    }
}
