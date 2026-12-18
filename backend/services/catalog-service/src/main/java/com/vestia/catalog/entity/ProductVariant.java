package com.vestia.catalog.entity;

import org.springframework.data.mongodb.core.mapping.Field;

public record ProductVariant(
        String sku,
        String taille,
        String couleur,
        @Field("code_couleur") String colorCode) {
}
