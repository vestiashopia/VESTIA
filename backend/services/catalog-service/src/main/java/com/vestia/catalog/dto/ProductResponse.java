package com.vestia.catalog.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.time.Instant;
import java.util.List;
import java.util.Map;

public record ProductResponse(
        @JsonProperty("id_produit") Integer idProduit,
        String nom,
        String slug,
        String description,
        String categorie,
        String marque,
        @JsonProperty("prix_centimes") Integer prixCentimes,
        String devise,
        String statut,
        Map<String, String> attributs,
        List<ProductImageResponse> images,
        List<ProductVariantResponse> variantes,
        @JsonProperty("date_creation") Instant dateCreation,
        @JsonProperty("date_mise_a_jour") Instant dateMiseAJour) {
}
