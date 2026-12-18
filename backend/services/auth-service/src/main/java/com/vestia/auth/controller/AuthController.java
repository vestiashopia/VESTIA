package com.vestia.auth.controller;

import com.vestia.auth.dto.LoginErrorResponse;
import com.vestia.auth.dto.LoginRequest;
import com.vestia.auth.dto.PasswordChangeRequest;
import com.vestia.auth.dto.TokenResponse;
import com.vestia.auth.service.PasswordChangeService;
import com.vestia.auth.service.TokenService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.AuthenticationException;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/auth")
@Tag(name = "Authentification")
public class AuthController {

    private final AuthenticationManager authenticationManager;
    private final TokenService tokenService;
    private final PasswordChangeService passwordChangeService;

    public AuthController(
            AuthenticationManager authenticationManager,
            TokenService tokenService,
            PasswordChangeService passwordChangeService) {
        this.authenticationManager = authenticationManager;
        this.tokenService = tokenService;
        this.passwordChangeService = passwordChangeService;
    }

    @PostMapping("/login")
    public ResponseEntity<?> login(@Valid @RequestBody LoginRequest request) {
        try {
            Authentication authentication = authenticationManager.authenticate(
                    new UsernamePasswordAuthenticationToken(request.email(), request.password()));
            return ResponseEntity.ok(tokenService.issue(authentication));
        } catch (AuthenticationException exception) {
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED)
                    .body(new LoginErrorResponse("invalid_credentials", "Email ou mot de passe invalide."));
        }
    }

    @GetMapping("/validate")
    public ResponseEntity<Void> validateToken() {
        return ResponseEntity.noContent().build();
    }

    @PostMapping("/change-password")
    @Operation(security = @SecurityRequirement(name = "bearerAuth"))
    public ResponseEntity<?> changePassword(
            Authentication authentication,
            @Valid @RequestBody PasswordChangeRequest request) {
        try {
            passwordChangeService.changePassword(
                    authentication.getName(),
                    request.currentPassword(),
                    request.newPassword());
            return ResponseEntity.noContent().build();
        } catch (AuthenticationException exception) {
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED)
                    .body(new LoginErrorResponse("invalid_credentials", "Mot de passe actuel incorrect."));
        }
    }
}
