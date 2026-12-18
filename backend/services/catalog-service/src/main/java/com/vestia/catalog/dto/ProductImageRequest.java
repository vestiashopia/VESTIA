package com.vestia.catalog.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.PositiveOrZero;
import jakarta.validation.constraints.Size;

public record ProductImageRequest(
        @NotBlank(message = "L’URL de l’image est obligatoire.")
                @Size(max = 2048, message = "L’URL de l’image est trop longue.")
                String url,
        @JsonProperty("texte_alternatif")
                @NotBlank(message = "Le texte alternatif est obligatoire.")
                @Size(max = 255, message = "Le texte alternatif est trop long.")
                String texteAlternatif,
        @NotNull(message = "L’ordre d’affichage est obligatoire.")
                @PositiveOrZero(message = "L’ordre d’affichage doit être positif.")
                Integer ordre) {
}
