package com.vestia.catalog.mapper;

import com.vestia.catalog.dto.ProductImageRequest;
import com.vestia.catalog.dto.ProductImageResponse;
import com.vestia.catalog.dto.ProductRequest;
import com.vestia.catalog.dto.ProductResponse;
import com.vestia.catalog.dto.ProductVariantRequest;
import com.vestia.catalog.dto.ProductVariantResponse;
import com.vestia.catalog.entity.ProductDocument;
import com.vestia.catalog.entity.ProductImage;
import com.vestia.catalog.entity.ProductVariant;
import java.time.Instant;
import java.util.LinkedHashMap;
import org.springframework.stereotype.Component;

@Component
public class ProductMapper {

    public ProductDocument toDocument(ProductRequest request) {
        ProductDocument product = new ProductDocument();
        product.setProductId(request.idProduit());
        product.setCreatedAt(Instant.now());
        updateDocument(product, request);
        return product;
    }

    public void updateDocument(ProductDocument product, ProductRequest request) {
        product.setSlug(request.slug());
        product.setName(request.nom());
        product.setDescription(request.description());
        product.setCategory(request.categorie());
        product.setBrand(request.marque());
        product.setPriceCents(request.prixCentimes());
        product.setCurrency(request.devise());
        product.setStatus(request.statut());
        product.setAttributes(new LinkedHashMap<>(request.attributs()));
        product.setImages(request.images().stream().map(this::toImage).toList());
        product.setVariants(request.variantes().stream().map(this::toVariant).toList());
        product.setUpdatedAt(Instant.now());
    }

    public ProductResponse toResponse(ProductDocument product) {
        return new ProductResponse(
                product.getProductId(),
                product.getName(),
                product.getSlug(),
                product.getDescription(),
                product.getCategory(),
                product.getBrand(),
                product.getPriceCents(),
                product.getCurrency(),
                product.getStatus(),
                product.getAttributes(),
                product.getImages().stream()
                        .map(image -> new ProductImageResponse(
                                image.url(), image.altText(), image.order()))
                        .toList(),
                product.getVariants().stream()
                        .map(variant -> new ProductVariantResponse(
                                variant.sku(),
                                variant.taille(),
                                variant.couleur(),
                                variant.colorCode()))
                        .toList(),
                product.getCreatedAt(),
                product.getUpdatedAt());
    }

    private ProductImage toImage(ProductImageRequest image) {
        return new ProductImage(image.url(), image.texteAlternatif(), image.ordre());
    }

    private ProductVariant toVariant(ProductVariantRequest variant) {
        return new ProductVariant(
                variant.sku(), variant.taille(), variant.couleur(), variant.codeCouleur());
    }
}
