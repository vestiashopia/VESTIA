package com.vestia.auth.dto;

import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

public record RegisterRequest(
        @NotBlank(message = "L’adresse email est obligatoire.")
                @Email(message = "L’adresse email n’est pas valide.")
                @Size(max = 255, message = "L’adresse email est trop longue.")
                String email,
        @NotBlank(message = "Le mot de passe est obligatoire.")
                @Size(min = 12, max = 72, message = "Le mot de passe doit contenir de 12 à 72 caractères.")
                String password) {
}
