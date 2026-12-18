package com.vestia.catalog.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.time.Instant;
import java.util.Map;

public record ApiErrorResponse(
        Instant horodatage,
        @JsonProperty("statut_http") int statutHttp,
        String erreur,
        String message,
        String chemin,
        Map<String, String> champs) {
}
