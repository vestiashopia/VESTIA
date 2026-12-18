package com.vestia.catalog.entity;

import org.springframework.data.mongodb.core.mapping.Field;

public record ProductImage(
        String url,
        @Field("texte_alternatif") String altText,
        @Field("ordre") Integer order) {
}
