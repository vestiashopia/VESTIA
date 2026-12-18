package com.vestia.auth.controller;

import com.vestia.auth.dto.RegisterRequest;
import com.vestia.auth.dto.UserResponse;
import com.vestia.auth.service.UserManagementService;
import io.swagger.v3.oas.annotations.Operation;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/auth")
public class CustomerRegistrationController {

    private final UserManagementService userManagementService;

    public CustomerRegistrationController(UserManagementService userManagementService) {
        this.userManagementService = userManagementService;
    }

    @PostMapping("/register")
    @Operation(summary = "Inscription publique d'un client")
    public ResponseEntity<UserResponse> register(@Valid @RequestBody RegisterRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED)
                .body(userManagementService.registerCustomer(request));
    }
}
