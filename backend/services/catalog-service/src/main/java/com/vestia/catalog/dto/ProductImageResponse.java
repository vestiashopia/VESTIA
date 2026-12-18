package com.vestia.catalog.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

public record ProductImageResponse(
        String url,
        @JsonProperty("texte_alternatif") String texteAlternatif,
        Integer ordre) {
}
