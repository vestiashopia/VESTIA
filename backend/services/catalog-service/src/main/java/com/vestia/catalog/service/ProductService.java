package com.vestia.catalog.service;

import com.vestia.catalog.dto.ProductRequest;
import com.vestia.catalog.dto.ProductResponse;
import com.vestia.catalog.entity.ProductDocument;
import com.vestia.catalog.exception.ProductConflictException;
import com.vestia.catalog.exception.ProductNotFoundException;
import com.vestia.catalog.mapper.ProductMapper;
import com.vestia.catalog.repository.ProductRepository;
import java.time.Instant;
import java.util.List;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;

@Service
public class ProductService {

    private static final String ACTIVE = "actif";
    private static final String INACTIVE = "inactif";

    private final ProductRepository productRepository;
    private final ProductMapper productMapper;

    public ProductService(ProductRepository productRepository, ProductMapper productMapper) {
        this.productRepository = productRepository;
        this.productMapper = productMapper;
    }

    public List<ProductResponse> getProducts() {
        return productRepository.findAllByStatusOrderByProductIdAsc(ACTIVE).stream()
                .map(productMapper::toResponse)
                .toList();
    }

    /** Une page du catalogue actif, triée par id_produit (sans requête de comptage). */
    public List<ProductResponse> getProducts(int page, int size) {
        return productRepository
                .findAllByStatusOrderByProductIdAsc(ACTIVE, PageRequest.of(page, size))
                .stream()
                .map(productMapper::toResponse)
                .toList();
    }

    public long countActiveProducts() {
        return productRepository.countByStatus(ACTIVE);
    }

    public ProductResponse getProduct(int productId) {
        return productRepository.findByProductIdAndStatus(productId, ACTIVE)
                .map(productMapper::toResponse)
                .orElseThrow(() -> new ProductNotFoundException(productId));
    }

    public ProductResponse createProduct(ProductRequest request) {
        if (productRepository.existsByProductId(request.idProduit())) {
            throw new ProductConflictException("Cet identifiant produit est déjà utilisé.");
        }
        ensureSlugAvailable(request.slug(), null);
        return save(productMapper.toDocument(request));
    }

    public ProductResponse updateProduct(int productId, ProductRequest request) {
        ProductDocument product = productRepository.findByProductId(productId)
                .orElseThrow(() -> new ProductNotFoundException(productId));
        if (request.idProduit() != productId) {
            throw new ProductConflictException(
                    "id_produit doit correspondre à l’identifiant de l’URL.");
        }
        ensureSlugAvailable(request.slug(), productId);
        productMapper.updateDocument(product, request);
        return save(product);
    }

    public void deactivateProduct(int productId) {
        ProductDocument product = productRepository.findByProductId(productId)
                .orElseThrow(() -> new ProductNotFoundException(productId));
        product.setStatus(INACTIVE);
        product.setUpdatedAt(Instant.now());
        save(product);
    }

    private void ensureSlugAvailable(String slug, Integer excludedProductId) {
        boolean alreadyUsed = excludedProductId == null
                ? productRepository.existsBySlug(slug)
                : productRepository.existsBySlugAndProductIdNot(slug, excludedProductId);
        if (alreadyUsed) {
            throw new ProductConflictException("Ce slug est déjà utilisé.");
        }
    }

    private ProductResponse save(ProductDocument product) {
        try {
            return productMapper.toResponse(productRepository.save(product));
        } catch (DuplicateKeyException exception) {
            throw new ProductConflictException("Cet identifiant ou ce slug est déjà utilisé.");
        }
    }
}
