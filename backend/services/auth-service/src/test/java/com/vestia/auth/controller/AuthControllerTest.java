package com.vestia.auth.controller;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.BDDMockito.given;
import static org.mockito.Mockito.verify;

import com.vestia.auth.dto.TokenResponse;
import com.vestia.auth.service.PasswordChangeService;
import com.vestia.auth.service.TokenService;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.security.authentication.BadCredentialsException;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(AuthController.class)
@AutoConfigureMockMvc(addFilters = false)
class AuthControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockitoBean
    private AuthenticationManager authenticationManager;

    @MockitoBean
    private TokenService tokenService;

    @MockitoBean
    private PasswordChangeService passwordChangeService;

    @Test
    void issuesBearerTokenForValidCredentials() throws Exception {
        Authentication authentication = UsernamePasswordAuthenticationToken.authenticated(
                "admin@vestia.local",
                "not-used",
                List.of(new SimpleGrantedAuthority("ROLE_ADMIN")));
        given(authenticationManager.authenticate(any(Authentication.class)))
                .willReturn(authentication);
        given(tokenService.issue(authentication))
                .willReturn(new TokenResponse("signed-test-token", "Bearer", 900));

        mockMvc.perform(post("/api/v1/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"email":"admin@vestia.local","password":"test-password"}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.accessToken").value("signed-test-token"))
                .andExpect(jsonPath("$.tokenType").value("Bearer"))
                .andExpect(jsonPath("$.expiresIn").value(900));
    }

    @Test
    void rejectsInvalidCredentialsWithoutDisclosingWhichFieldWasWrong() throws Exception {
        given(authenticationManager.authenticate(any(Authentication.class)))
                .willThrow(new BadCredentialsException("Invalid credentials."));

        mockMvc.perform(post("/api/v1/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"email":"admin@vestia.local","password":"wrong-password"}
                                """))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.error").value("invalid_credentials"));
    }

    @Test
    void confirmsValidTokensForTheGateway() throws Exception {
        mockMvc.perform(get("/api/v1/auth/validate"))
                .andExpect(status().isNoContent());
    }

    @Test
    void changesOnlyTheAuthenticatedUsersPassword() throws Exception {
        Authentication authentication = UsernamePasswordAuthenticationToken.authenticated(
                "admin@vestia.local",
                "not-used",
                List.of(new SimpleGrantedAuthority("ROLE_ADMIN")));

        mockMvc.perform(post("/api/v1/auth/change-password")
                        .principal(authentication)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {
                                  "currentPassword": "old-password",
                                  "newPassword": "a-strong-new-password"
                                }
                                """))
                .andExpect(status().isNoContent());

        verify(passwordChangeService).changePassword(
                eq("admin@vestia.local"),
                eq("old-password"),
                eq("a-strong-new-password"));
    }
}
