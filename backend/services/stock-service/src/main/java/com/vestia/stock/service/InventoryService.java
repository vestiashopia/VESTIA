package com.vestia.stock.service;

import com.vestia.stock.client.CatalogProductClient;
import com.vestia.stock.dto.InventoryResponse;
import com.vestia.stock.dto.StockAdjustmentRequest;
import com.vestia.stock.dto.StockMovementRequest;
import com.vestia.stock.entity.InventoryItem;
import com.vestia.stock.event.StockEventPublisher;
import com.vestia.stock.exception.InsufficientStockException;
import com.vestia.stock.exception.InventoryItemNotFoundException;
import com.vestia.stock.exception.WarehouseNotFoundException;
import com.vestia.stock.repository.InventoryItemRepository;
import com.vestia.stock.repository.WarehouseRepository;
import java.util.List;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class InventoryService {

    private final InventoryItemRepository inventoryItemRepository;
    private final WarehouseRepository warehouseRepository;
    private final CatalogProductClient catalogProductClient;
    private final StockEventPublisher stockEventPublisher;

    public InventoryService(
            InventoryItemRepository inventoryItemRepository,
            WarehouseRepository warehouseRepository,
            CatalogProductClient catalogProductClient,
            StockEventPublisher stockEventPublisher) {
        this.inventoryItemRepository = inventoryItemRepository;
        this.warehouseRepository = warehouseRepository;
        this.catalogProductClient = catalogProductClient;
        this.stockEventPublisher = stockEventPublisher;
    }

    @Transactional(readOnly = true)
    public List<InventoryResponse> getInventory() {
        return inventoryItemRepository.findAllByOrderByProductIdAsc().stream()
                .map(this::toResponse)
                .toList();
    }

    @Transactional(readOnly = true)
    public InventoryResponse getStock(Integer productId) {
        return inventoryItemRepository.findById(productId)
                .map(this::toResponse)
                .orElseThrow(() -> new InventoryItemNotFoundException(productId));
    }

    @Transactional
    public InventoryResponse updateStock(Integer productId, StockAdjustmentRequest request) {
        catalogProductClient.verifyProductExists(productId);
        Integer warehouseId = request.warehouseId();
        if (!warehouseRepository.existsById(warehouseId)) {
            throw new WarehouseNotFoundException(warehouseId);
        }

        InventoryItem item = inventoryItemRepository.findById(productId)
                .orElseGet(() -> new InventoryItem(productId, warehouseId, request.quantity()));
        item.setWarehouseId(warehouseId);
        item.setQuantityOnHand(request.quantity());
        InventoryResponse response = toResponse(inventoryItemRepository.save(item));
        stockEventPublisher.replenished(productId, response.quantity());
        return response;
    }

    @Transactional
    public InventoryResponse reserve(StockMovementRequest request) {
        Integer productId = request.productId();
        if (inventoryItemRepository.reserve(productId, request.quantity()) == 0) {
            if (!inventoryItemRepository.existsById(productId)) {
                throw new InventoryItemNotFoundException(productId);
            }
            throw new InsufficientStockException(productId, request.quantity());
        }
        InventoryResponse response = getStock(productId);
        stockEventPublisher.reserved(productId, request.quantity(), response.quantity());
        return response;
    }

    @Transactional
    public InventoryResponse release(StockMovementRequest request) {
        Integer productId = request.productId();
        if (inventoryItemRepository.release(productId, request.quantity()) == 0) {
            throw new InventoryItemNotFoundException(productId);
        }
        InventoryResponse response = getStock(productId);
        stockEventPublisher.released(productId, request.quantity(), response.quantity());
        return response;
    }

    private InventoryResponse toResponse(InventoryItem item) {
        return new InventoryResponse(
                item.getProductId(), item.getWarehouseId(), item.getQuantityOnHand());
    }
}
