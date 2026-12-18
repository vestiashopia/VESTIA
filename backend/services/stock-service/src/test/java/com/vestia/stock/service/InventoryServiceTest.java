package com.vestia.stock.service;

import com.vestia.stock.dto.StockMovementRequest;
import com.vestia.stock.entity.InventoryItem;
import com.vestia.stock.event.StockEventPublisher;
import com.vestia.stock.exception.InsufficientStockException;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.BDDMockito.given;
import static org.mockito.BDDMockito.willThrow;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;

import com.vestia.stock.client.CatalogProductClient;
import com.vestia.stock.dto.StockAdjustmentRequest;
import com.vestia.stock.entity.InventoryItem;
import com.vestia.stock.exception.CatalogProductNotFoundException;
import com.vestia.stock.exception.WarehouseNotFoundException;
import com.vestia.stock.repository.InventoryItemRepository;
import com.vestia.stock.repository.WarehouseRepository;
import java.util.Optional;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

@ExtendWith(MockitoExtension.class)
class InventoryServiceTest {

    @Mock
    private InventoryItemRepository inventoryItemRepository;

    @Mock
    private WarehouseRepository warehouseRepository;

    @Mock
    private CatalogProductClient catalogProductClient;

    @Mock
    private StockEventPublisher stockEventPublisher;

    private InventoryService inventoryService;

    @BeforeEach
    void setUp() {
        inventoryService = new InventoryService(
                inventoryItemRepository, warehouseRepository, catalogProductClient, stockEventPublisher);
    }

    @Test
    void createsStockForAFrontendProduct() {
        given(warehouseRepository.existsById(1)).willReturn(true);
        given(inventoryItemRepository.findById(1)).willReturn(Optional.empty());
        given(inventoryItemRepository.save(any())).willAnswer(invocation -> invocation.getArgument(0));

        var response = inventoryService.updateStock(1, new StockAdjustmentRequest(1, 12));

        verify(catalogProductClient).verifyProductExists(1);
        assertEquals(1, response.productId());
        assertEquals(1, response.warehouseId());
        assertEquals(12, response.quantity());
    }

    @Test
    void updatesExistingProductStock() {
        InventoryItem item = new InventoryItem(1, 1, 12);
        given(warehouseRepository.existsById(2)).willReturn(true);
        given(inventoryItemRepository.findById(1)).willReturn(Optional.of(item));
        given(inventoryItemRepository.save(item)).willReturn(item);

        var response = inventoryService.updateStock(1, new StockAdjustmentRequest(2, 8));

        assertEquals(2, response.warehouseId());
        assertEquals(8, response.quantity());
    }

    @Test
    void rejectsStockForUnknownWarehouse() {
        given(warehouseRepository.existsById(99)).willReturn(false);

        assertThrows(
                WarehouseNotFoundException.class,
                () -> inventoryService.updateStock(1, new StockAdjustmentRequest(99, 8)));

        verify(catalogProductClient).verifyProductExists(1);
        verify(inventoryItemRepository, never()).save(any());
    }

    @Test
    void doesNotCreateStockForAProductMissingFromCatalog() {
        willThrow(new CatalogProductNotFoundException(99))
                .given(catalogProductClient)
                .verifyProductExists(99);

        assertThrows(
                CatalogProductNotFoundException.class,
                () -> inventoryService.updateStock(99, new StockAdjustmentRequest(1, 8)));

        verify(warehouseRepository, never()).existsById(any());
        verify(inventoryItemRepository, never()).save(any());
    }

    @Test
    void reservationPublishesAStockEvent() {
        given(inventoryItemRepository.reserve(1, 2)).willReturn(1);
        given(inventoryItemRepository.findById(1)).willReturn(Optional.of(new InventoryItem(1, 1, 10)));

        inventoryService.reserve(new StockMovementRequest(1, 2));

        verify(stockEventPublisher).reserved(1, 2, 10);
    }

    @Test
    void failedReservationPublishesNothing() {
        given(inventoryItemRepository.reserve(1, 99)).willReturn(0);
        given(inventoryItemRepository.existsById(1)).willReturn(true);

        assertThrows(InsufficientStockException.class,
                () -> inventoryService.reserve(new StockMovementRequest(1, 99)));

        verifyNoInteractions(stockEventPublisher);
    }

    @Test
    void releasePublishesAStockEvent() {
        given(inventoryItemRepository.release(1, 2)).willReturn(1);
        given(inventoryItemRepository.findById(1)).willReturn(Optional.of(new InventoryItem(1, 1, 12)));

        inventoryService.release(new StockMovementRequest(1, 2));

        verify(stockEventPublisher).released(1, 2, 12);
    }
}
