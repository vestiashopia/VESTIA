package com.vestia.stock.controller;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.BDDMockito.given;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.jwt;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.vestia.stock.config.JwtConfiguration;
import com.vestia.stock.config.SecurityConfiguration;
import com.vestia.stock.dto.InventoryResponse;
import com.vestia.stock.dto.StockAdjustmentRequest;
import com.vestia.stock.dto.StockMovementRequest;
import com.vestia.stock.exception.InsufficientStockException;
import com.vestia.stock.exception.ApiExceptionHandler;
import com.vestia.stock.service.InventoryService;
import com.vestia.stock.service.WarehouseService;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest({InventoryController.class, WarehouseController.class})
@Import({SecurityConfiguration.class, JwtConfiguration.class, ApiExceptionHandler.class})
@TestPropertySource(properties = {
    "security.jwt.issuer=vestia-auth-test",
    "security.jwt.secret=MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
})
class InventoryControllerSecurityTest {

    @Autowired
    private MockMvc mockMvc;

    @MockitoBean
    private InventoryService inventoryService;

    @MockitoBean
    private WarehouseService warehouseService;

    @Test
    void allowsAnonymousInventoryLookupsByProductId() throws Exception {
        given(inventoryService.getInventory())
                .willReturn(List.of(new InventoryResponse(1, 1, 12)));

        mockMvc.perform(get("/api/v1/inventory/products"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].productId").value(1))
                .andExpect(jsonPath("$[0].quantity").value(12));
    }

    @Test
    void requiresAuthenticationToUpdateStock() throws Exception {
        mockMvc.perform(put("/api/v1/inventory/products/1")
                        .contentType("application/json")
                        .content("""
                                {"warehouseId": 1, "quantity": 5}
                                """))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void forbidsCustomersFromUpdatingStock() throws Exception {
        mockMvc.perform(put("/api/v1/inventory/products/1")
                        .with(jwt().authorities(new SimpleGrantedAuthority("ROLE_CUSTOMER")))
                        .contentType("application/json")
                        .content("""
                                {"warehouseId": 1, "quantity": 5}
                                """))
                .andExpect(status().isForbidden());
    }

    @Test
    void allowsLogisticsToUpdateStock() throws Exception {
        given(inventoryService.updateStock(eq(1), any(StockAdjustmentRequest.class)))
                .willReturn(new InventoryResponse(1, 1, 5));

        mockMvc.perform(put("/api/v1/inventory/products/1")
                        .with(jwt().authorities(new SimpleGrantedAuthority("ROLE_LOGISTICS")))
                        .contentType("application/json")
                        .content("""
                                {"warehouseId": 1, "quantity": 5}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.quantity").value(5));
    }

    @Test
    void requiresAuthenticationToReserveStock() throws Exception {
        mockMvc.perform(post("/api/v1/inventory/reserve")
                        .contentType("application/json")
                        .content("""
                                {"productId": 1, "quantity": 2}
                                """))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void allowsAuthenticatedCustomerToReserveStock() throws Exception {
        given(inventoryService.reserve(any(StockMovementRequest.class)))
                .willReturn(new InventoryResponse(1, 1, 10));

        mockMvc.perform(post("/api/v1/inventory/reserve")
                        .with(jwt().authorities(new SimpleGrantedAuthority("ROLE_CUSTOMER")))
                        .contentType("application/json")
                        .content("""
                                {"productId": 1, "quantity": 2}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.quantity").value(10));
    }

    @Test
    void returnsConflictWhenStockIsInsufficient() throws Exception {
        given(inventoryService.reserve(any(StockMovementRequest.class)))
                .willThrow(new InsufficientStockException(1, 99));

        mockMvc.perform(post("/api/v1/inventory/reserve")
                        .with(jwt().authorities(new SimpleGrantedAuthority("ROLE_CUSTOMER")))
                        .contentType("application/json")
                        .content("""
                                {"productId": 1, "quantity": 99}
                                """))
                .andExpect(status().isConflict());
    }

    @Test
    void allowsAuthenticatedCustomerToReleaseStock() throws Exception {
        given(inventoryService.release(any(StockMovementRequest.class)))
                .willReturn(new InventoryResponse(1, 1, 12));

        mockMvc.perform(post("/api/v1/inventory/release")
                        .with(jwt().authorities(new SimpleGrantedAuthority("ROLE_CUSTOMER")))
                        .contentType("application/json")
                        .content("""
                                {"productId": 1, "quantity": 2}
                                """))
                .andExpect(status().isOk());
    }
}
