package com.vestia.catalog.exception;

import com.vestia.catalog.dto.ApiErrorResponse;
import jakarta.servlet.http.HttpServletRequest;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.stream.Collectors;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice
public class ApiExceptionHandler {

    @ExceptionHandler(ProductNotFoundException.class)
    ResponseEntity<ApiErrorResponse> handleNotFound(
            ProductNotFoundException exception,
            HttpServletRequest request) {
        return error(HttpStatus.NOT_FOUND, "Produit introuvable", exception.getMessage(),
                request.getRequestURI(), Map.of());
    }

    @ExceptionHandler(ProductConflictException.class)
    ResponseEntity<ApiErrorResponse> handleConflict(
            ProductConflictException exception,
            HttpServletRequest request) {
        return error(HttpStatus.CONFLICT, "Conflit de produit", exception.getMessage(),
                request.getRequestURI(), Map.of());
    }

    @ExceptionHandler(DuplicateKeyException.class)
    ResponseEntity<ApiErrorResponse> handleDuplicateKey(HttpServletRequest request) {
        return error(HttpStatus.CONFLICT, "Conflit de produit",
                "Le slug ou le SKU est déjà utilisé.", request.getRequestURI(), Map.of());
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
        ApiErrorResponse body = new ApiErrorResponse(
                Instant.now(), status.value(), title, message, path, fields);
        return ResponseEntity.status(status).body(body);
    }

    private String toSnakeCase(String value) {
        return value.replaceAll("([a-z])([A-Z])", "$1_$2").toLowerCase();
    }
}
