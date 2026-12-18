package com.vestia.stock.exception;

import com.vestia.stock.dto.ApiErrorResponse;
import jakarta.servlet.http.HttpServletRequest;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.stream.Collectors;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice
public class ApiExceptionHandler {

    @ExceptionHandler(InventoryItemNotFoundException.class)
    ResponseEntity<ApiErrorResponse> handleInventoryNotFound(
            InventoryItemNotFoundException exception,
            HttpServletRequest request) {
        return error(HttpStatus.NOT_FOUND, "Stock introuvable", exception.getMessage(),
                request.getRequestURI(), Map.of());
    }

    @ExceptionHandler(InsufficientStockException.class)
    ResponseEntity<ApiErrorResponse> handleInsufficientStock(
            InsufficientStockException exception,
            HttpServletRequest request) {
        return error(HttpStatus.CONFLICT, "Stock insuffisant", exception.getMessage(),
                request.getRequestURI(), Map.of());
    }

    @ExceptionHandler(WarehouseNotFoundException.class)
    ResponseEntity<ApiErrorResponse> handleWarehouseNotFound(
            WarehouseNotFoundException exception,
            HttpServletRequest request) {
        return error(HttpStatus.NOT_FOUND, "Entrepôt introuvable", exception.getMessage(),
                request.getRequestURI(), Map.of());
    }

    @ExceptionHandler(CatalogProductNotFoundException.class)
    ResponseEntity<ApiErrorResponse> handleCatalogProductNotFound(
            CatalogProductNotFoundException exception,
            HttpServletRequest request) {
        return error(HttpStatus.NOT_FOUND, "Produit introuvable", exception.getMessage(),
                request.getRequestURI(), Map.of());
    }

    @ExceptionHandler(CatalogUnavailableException.class)
    ResponseEntity<ApiErrorResponse> handleCatalogUnavailable(
            CatalogUnavailableException exception,
            HttpServletRequest request) {
        return error(HttpStatus.SERVICE_UNAVAILABLE, "Catalogue indisponible",
                exception.getMessage(), request.getRequestURI(), Map.of());
    }

    @ExceptionHandler(DataIntegrityViolationException.class)
    ResponseEntity<ApiErrorResponse> handlePersistenceConflict(HttpServletRequest request) {
        return error(HttpStatus.CONFLICT, "Données incompatibles",
                "Vérifie que l’entrepôt existe et que les identifiants sont valides.",
                request.getRequestURI(), Map.of());
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    ResponseEntity<ApiErrorResponse> handleInvalidRequest(
            MethodArgumentNotValidException exception,
            HttpServletRequest request) {
        Map<String, String> fields = exception.getBindingResult().getFieldErrors().stream()
                .collect(Collectors.toMap(
                        field -> toSnakeCase(field.getField()),
                        field -> field.getDefaultMessage() == null
                                ? "Valeur invalide."
                                : field.getDefaultMessage(),
                        (first, ignored) -> first,
                        LinkedHashMap::new));
        return error(HttpStatus.BAD_REQUEST, "Requête invalide",
                "Vérifie les champs envoyés.", request.getRequestURI(), fields);
    }

    private ResponseEntity<ApiErrorResponse> error(
            HttpStatus status,
            String title,
            String message,
            String path,
            Map<String, String> fields) {
        return ResponseEntity.status(status).body(new ApiErrorResponse(
                Instant.now(), status.value(), title, message, path, fields));
    }

    private String toSnakeCase(String value) {
        return value.replaceAll("([a-z])([A-Z])", "$1_$2").toLowerCase();
    }
}
