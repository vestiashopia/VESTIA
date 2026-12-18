package com.vestia.catalog.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

public record ProductVariantRequest(
        @NotBlank(message = "Le SKU est obligatoire.")
                @Size(max = 80, message = "Le SKU est trop long.")
                String sku,
        @NotBlank(message = "La taille est obligatoire.")
                @Size(max = 20, message = "La taille est trop longue.")
                String taille,
        @NotBlank(message = "La couleur est obligatoire.")
                @Size(max = 80, message = "La couleur est trop longue.")
                String couleur,
        @JsonProperty("code_couleur")
                @NotBlank(message = "Le code couleur est obligatoire.")
                @Pattern(regexp = "^#[0-9A-Fa-f]{6}$", message = "Le code couleur doit être au format #RRGGBB.")
                String codeCouleur) {
}
