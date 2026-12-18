package com.vestia.auth.dto;

import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.Size;
import java.util.Set;

public record CreateUserRequest(
        @NotBlank(message = "L’adresse email est obligatoire.")
                @Email(message = "L’adresse email n’est pas valide.")
                @Size(max = 255, message = "L’adresse email est trop longue.")
                String email,
        @NotBlank(message = "Le mot de passe est obligatoire.")
                @Size(min = 12, max = 72, message = "Le mot de passe doit contenir de 12 à 72 caractères.")
                String password,
        @NotEmpty(message = "Au moins un rôle existant doit être assigné.")
                Set<@NotBlank(message = "Le nom du rôle est obligatoire.") String> roles) {
}
