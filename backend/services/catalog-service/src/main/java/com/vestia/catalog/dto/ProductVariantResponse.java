package com.vestia.catalog.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

public record ProductVariantResponse(
        String sku,
        String taille,
        String couleur,
        @JsonProperty("code_couleur") String codeCouleur) {
}
