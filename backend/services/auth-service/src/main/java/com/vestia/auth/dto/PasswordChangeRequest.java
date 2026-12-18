package com.vestia.auth.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

public record PasswordChangeRequest(
        @NotBlank(message = "Le mot de passe actuel est obligatoire.") String currentPassword,
        @NotBlank(message = "Le nouveau mot de passe est obligatoire.")
                @Size(min = 12, max = 72, message = "Le nouveau mot de passe doit contenir de 12 à 72 caractères.")
                String newPassword) {
}
