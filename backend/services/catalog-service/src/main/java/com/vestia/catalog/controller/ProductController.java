package com.vestia.catalog.controller;

import com.vestia.catalog.dto.ProductRequest;
import com.vestia.catalog.dto.ProductResponse;
import com.vestia.catalog.service.ProductService;
import jakarta.validation.Valid;
import java.net.URI;
import java.util.List;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/products")
public class ProductController {

    private final ProductService productService;

    public ProductController(ProductService productService) {
        this.productService = productService;
    }

    static final int MAX_PAGE_SIZE = 100;

    /**
     * Sans paramètre : tout le catalogue actif (comportement historique, utilisé par le front).
     * Avec page/size : une page (size ≤ 100) et le total dans l'en-tête X-Total-Count.
     */
    @GetMapping
    public ResponseEntity<List<ProductResponse>> getProducts(
            @RequestParam(required = false) Integer page,
            @RequestParam(required = false) Integer size) {
        if (page == null && size == null) {
            return ResponseEntity.ok(productService.getProducts());
        }
        int safePage = Math.max(page == null ? 0 : page, 0);
        int safeSize = Math.min(Math.max(size == null ? 24 : size, 1), MAX_PAGE_SIZE);
        return ResponseEntity.ok()
                .header("X-Total-Count", String.valueOf(productService.countActiveProducts()))
                .body(productService.getProducts(safePage, safeSize));
    }

    @GetMapping("/{productId}")
    public ProductResponse getProduct(@PathVariable int productId) {
        return productService.getProduct(productId);
    }

    @PostMapping
    public ResponseEntity<ProductResponse> createProduct(
            @Valid @RequestBody ProductRequest request) {
        ProductResponse created = productService.createProduct(request);
        return ResponseEntity.created(URI.create("/api/v1/products/" + created.idProduit()))
                .body(created);
    }

    @PutMapping("/{productId}")
    public ProductResponse updateProduct(
            @PathVariable int productId,
            @Valid @RequestBody ProductRequest request) {
        return productService.updateProduct(productId, request);
    }

    @DeleteMapping("/{productId}")
    public ResponseEntity<Void> deactivateProduct(@PathVariable int productId) {
        productService.deactivateProduct(productId);
        return ResponseEntity.noContent().build();
    }
}
