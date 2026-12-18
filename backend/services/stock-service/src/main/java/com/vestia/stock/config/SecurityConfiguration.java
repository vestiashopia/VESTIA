package com.vestia.stock.config;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationConverter;
import org.springframework.security.web.SecurityFilterChain;

@Configuration
public class SecurityConfiguration {

    @Bean
    SecurityFilterChain securityFilterChain(
            HttpSecurity http,
            JwtAuthenticationConverter jwtAuthenticationConverter) throws Exception {
        return http
                .csrf(AbstractHttpConfigurer::disable)
                .sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .authorizeHttpRequests(authorize -> authorize
                        .requestMatchers(HttpMethod.GET,
                                "/api/v1/inventory/products",
                                "/api/v1/inventory/products/*",
                                "/api/v1/inventory/warehouses")
                        .permitAll()
                        .requestMatchers(HttpMethod.PUT, "/api/v1/inventory/products/*")
                        .hasAnyRole("ADMIN", "LOGISTICS")
                        // Appels internes du service commandes, avec le JWT du client.
                        // La gateway bloque ces routes depuis l'extérieur.
                        .requestMatchers(HttpMethod.POST,
                                "/api/v1/inventory/reserve",
                                "/api/v1/inventory/release")
                        .authenticated()
                        .requestMatchers(HttpMethod.POST, "/api/v1/inventory/warehouses")
                        .hasAnyRole("ADMIN", "LOGISTICS")
                        .requestMatchers(HttpMethod.GET, "/actuator/health", "/actuator/health/**", "/actuator/prometheus")
                        .permitAll()
                        .anyRequest()
                        .denyAll())
                .httpBasic(AbstractHttpConfigurer::disable)
                .formLogin(AbstractHttpConfigurer::disable)
                .oauth2ResourceServer(resourceServer -> resourceServer.jwt(
                        jwt -> jwt.jwtAuthenticationConverter(jwtAuthenticationConverter)))
                .build();
    }
}
