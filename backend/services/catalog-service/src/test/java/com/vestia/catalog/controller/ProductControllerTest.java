package com.vestia.catalog.controller;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.BDDMockito.given;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.vestia.catalog.config.SecurityConfiguration;
import com.vestia.catalog.config.JwtConfiguration;
import com.vestia.catalog.dto.ProductImageResponse;
import com.vestia.catalog.dto.ProductResponse;
import com.vestia.catalog.dto.ProductVariantResponse;
import com.vestia.catalog.exception.ApiExceptionHandler;
import com.vestia.catalog.service.ProductService;
import com.nimbusds.jose.jwk.source.ImmutableSecret;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import javax.crypto.spec.SecretKeySpec;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.security.test.context.support.WithMockUser;

@WebMvcTest(ProductController.class)
@Import({SecurityConfiguration.class, JwtConfiguration.class, ApiExceptionHandler.class})
@TestPropertySource(properties = {
    "security.jwt.issuer=vestia-auth-test",
    "security.jwt.secret=MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
})
class ProductControllerTest {

    private static final String TEST_SECRET =
            "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=";

    @Autowired
    private MockMvc mockMvc;

    @MockitoBean
    private ProductService productService;

    @Test
    void listsProductsUsingFrenchPropertyNames() throws Exception {
        given(productService.getProducts()).willReturn(List.of(sampleProduct()));

        mockMvc.perform(get("/api/v1/products"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].id_produit").value(12))
                .andExpect(jsonPath("$[0].nom").value("Robe satin"))
                .andExpect(jsonPath("$[0].prix_centimes").value(12900))
                .andExpect(jsonPath("$[0].attributs.matiere").value("Satin"))
                .andExpect(jsonPath("$[0].variantes[0].taille").value("M"));
    }

    @Test
    void paginatesProductsWhenPageParametersAreGiven() throws Exception {
        given(productService.getProducts(2, 100)).willReturn(List.of(sampleProduct()));
        given(productService.countActiveProducts()).willReturn(250L);

        mockMvc.perform(get("/api/v1/products").param("page", "2").param("size", "500"))
                .andExpect(status().isOk())
                .andExpect(header().string("X-Total-Count", "250"))
                .andExpect(jsonPath("$[0].id_produit").value(12));
    }

    @Test
    void requiresCatalogManagementRoleToCreateProducts() throws Exception {
        mockMvc.perform(post("/api/v1/products")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{}"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @WithMockUser(roles = "USER")
    void rejectsAuthenticatedUserWithoutCatalogManagementRole() throws Exception {
        mockMvc.perform(post("/api/v1/products")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{}"))
                .andExpect(status().isForbidden());
    }

    @Test
    @WithMockUser(roles = "CUSTOMER")
    void allowsCustomerToReadThePublicCatalog() throws Exception {
        given(productService.getProducts()).willReturn(List.of(sampleProduct()));

        mockMvc.perform(get("/api/v1/products"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].id_produit").value(12));
    }

    @Test
    @WithMockUser(roles = "CATALOG_MANAGER")
    void allowsCatalogManagerToCreateProducts() throws Exception {
        given(productService.createProduct(any())).willReturn(sampleProduct());

        mockMvc.perform(post("/api/v1/products")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {
                                  "id_produit": 12,
                                  "nom": "Robe satin",
                                  "slug": "robe-satin",
                                  "description": "Robe en satin",
                                  "categorie": "Robes",
                                  "marque": "VESTIA",
                                  "prix_centimes": 12900,
                                  "devise": "EUR",
                                  "statut": "actif",
                                  "attributs": {},
                                  "images": [{
                                    "url": "https://images.example/robe.jpg",
                                    "texte_alternatif": "Vue de face",
                                    "ordre": 0
                                  }],
                                  "variantes": [{
                                    "sku": "VST-012-SATIN-M",
                                    "taille": "M",
                                    "couleur": "Champagne",
                                    "code_couleur": "#c9b196"
                                  }]
                                }
                                """))
                .andExpect(status().isCreated());
    }

    @Test
    void createsProductsFromFrenchRequestFields() throws Exception {
        given(productService.createProduct(any())).willReturn(sampleProduct());

        mockMvc.perform(post("/api/v1/products")
                        .header("Authorization", "Bearer " + adminToken())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {
                                  "id_produit": 12,
                                  "nom": "Robe satin",
                                  "slug": "robe-satin",
                                  "description": "Robe en satin",
                                  "categorie": "Robes",
                                  "marque": "VESTIA",
                                  "prix_centimes": 12900,
                                  "devise": "EUR",
                                  "statut": "actif",
                                  "attributs": {"matiere": "Satin", "coupe": "Droite"},
                                  "images": [{
                                    "url": "https://images.example/robe.jpg",
                                    "texte_alternatif": "Vue de face",
                                    "ordre": 0
                                  }],
                                  "variantes": [{
                                    "sku": "VST-012-SATIN-M",
                                    "taille": "M",
                                    "couleur": "Champagne",
                                    "code_couleur": "#c9b196"
                                  }]
                                }
                                """))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "/api/v1/products/12"))
                .andExpect(jsonPath("$.id_produit").value(12));
    }

    private String adminToken() {
        var key = new SecretKeySpec(Base64.getDecoder().decode(TEST_SECRET), "HmacSHA256");
        var encoder = new NimbusJwtEncoder(new ImmutableSecret<>(key));
        Instant issuedAt = Instant.now();
        JwtClaimsSet claims = JwtClaimsSet.builder()
                .issuer("vestia-auth-test")
                .issuedAt(issuedAt)
                .expiresAt(issuedAt.plus(Duration.ofMinutes(15)))
                .subject("test-admin")
                .claim("roles", List.of("ADMIN"))
                .build();
        return encoder.encode(JwtEncoderParameters.from(
                        JwsHeader.with(MacAlgorithm.HS256).build(),
                        claims))
                .getTokenValue();
    }

    @Test
    @WithMockUser(roles = "ADMIN")
    void deactivatesProductsInsteadOfDeletingThem() throws Exception {
        mockMvc.perform(delete("/api/v1/products/12"))
                .andExpect(status().isNoContent());
    }

    private ProductResponse sampleProduct() {
        return new ProductResponse(
                12,
                "Robe satin",
                "robe-satin",
                "Robe en satin",
                "Robes",
                "VESTIA",
                12900,
                "EUR",
                "actif",
                Map.of("matiere", "Satin", "coupe", "Droite"),
                List.of(new ProductImageResponse(
                        "https://images.example/robe.jpg", "Vue de face", 0)),
                List.of(new ProductVariantResponse(
                        "VST-012-SATIN-M", "M", "Champagne", "#c9b196")),
                Instant.parse("2026-12-04T15:00:00Z"),
                Instant.parse("2026-12-04T15:00:00Z"));
    }
}
