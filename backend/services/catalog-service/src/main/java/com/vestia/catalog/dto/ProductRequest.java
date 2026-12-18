package com.vestia.catalog.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.PositiveOrZero;
import jakarta.validation.constraints.Size;
import java.util.List;
import java.util.Map;

public record ProductRequest(
        @JsonProperty("id_produit")
                @NotNull(message = "L’identifiant du produit est obligatoire.")
                @Positive(message = "L’identifiant doit être positif.")
                Integer idProduit,
        @NotBlank(message = "Le nom du produit est obligatoire.")
                @Size(max = 160, message = "Le nom du produit est trop long.")
                String nom,
        @NotBlank(message = "Le slug est obligatoire.")
                @Pattern(
                        regexp = "^[a-z0-9]+(?:-[a-z0-9]+)*$",
                        message = "Le slug doit contenir des minuscules, chiffres et tirets.")
                @Size(max = 180, message = "Le slug est trop long.")
                String slug,
        @Size(max = 5000, message = "La description est trop longue.")
                String description,
        @NotBlank(message = "La catégorie est obligatoire.")
                @Size(max = 80, message = "La catégorie est trop longue.")
                String categorie,
        @NotBlank(message = "La marque est obligatoire.")
                @Size(max = 100, message = "La marque est trop longue.")
                String marque,
        @JsonProperty("prix_centimes")
                @NotNull(message = "Le prix en centimes est obligatoire.")
                @PositiveOrZero(message = "Le prix doit être positif ou nul.")
                Integer prixCentimes,
        @NotBlank(message = "La devise est obligatoire.")
                @Pattern(regexp = "^[A-Z]{3}$", message = "La devise doit être un code ISO de trois lettres.")
                String devise,
        @NotBlank(message = "Le statut est obligatoire.")
                @Pattern(regexp = "actif|inactif", message = "Le statut doit être actif ou inactif.")
                String statut,
        @NotNull(message = "Les attributs sont obligatoires.")
                @Size(max = 30, message = "Un produit ne peut pas avoir plus de 30 attributs.")
                Map<String, String> attributs,
        @NotEmpty(message = "Ajoute au moins une image.")
                List<@Valid ProductImageRequest> images,
        @NotEmpty(message = "Ajoute au moins une variante.")
                List<@Valid ProductVariantRequest> variantes) {
}
