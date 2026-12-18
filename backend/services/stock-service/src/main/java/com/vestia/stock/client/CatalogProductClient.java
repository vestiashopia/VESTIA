package com.vestia.stock.client;

import com.vestia.stock.exception.CatalogProductNotFoundException;
import com.vestia.stock.exception.CatalogUnavailableException;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

@Component
public class CatalogProductClient {

    private final RestClient restClient;

    public CatalogProductClient(
            @Value("${catalog.base-url}") String catalogBaseUrl) {
        this.restClient = RestClient.builder().baseUrl(catalogBaseUrl).build();
    }

    public void verifyProductExists(Integer productId) {
        try {
            restClient.get()
                    .uri("/api/v1/products/{productId}", productId)
                    .retrieve()
                    .toBodilessEntity();
        } catch (HttpClientErrorException.NotFound exception) {
            throw new CatalogProductNotFoundException(productId);
        } catch (RestClientException exception) {
            throw new CatalogUnavailableException(exception);
        }
    }
}
