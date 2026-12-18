package com.vestia.stock.event;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.BDDMockito.given;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.kafka.core.KafkaTemplate;

@ExtendWith(MockitoExtension.class)
class StockEventPublisherTest {

    @Mock
    private KafkaTemplate<String, String> kafkaTemplate;

    @Test
    void buildsTheSharedEventFormat() {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("product_id", 3);
        data.put("remaining", 4);

        String json = StockEventPublisher.toJson("STOCK_LOW", data);

        assertThat(json)
                .contains("\"event_type\":\"STOCK_LOW\"")
                .contains("\"service\":\"stock-service\"")
                .contains("\"data\":{\"product_id\":3,\"remaining\":4}}");
    }

    @Test
    void lowStockTriggersAnAlertEvent() {
        given(kafkaTemplate.send(eq(StockEventPublisher.TOPIC), anyString(), anyString()))
                .willReturn(new CompletableFuture<>());

        new StockEventPublisher(kafkaTemplate, 5, Runnable::run).reserved(1, 2, 3);

        verify(kafkaTemplate, times(2)).send(eq(StockEventPublisher.TOPIC), eq("1"), anyString());
    }

    @Test
    void healthyStockSendsOnlyTheReservation() {
        given(kafkaTemplate.send(eq(StockEventPublisher.TOPIC), anyString(), anyString()))
                .willReturn(new CompletableFuture<>());

        new StockEventPublisher(kafkaTemplate, 5, Runnable::run).reserved(1, 2, 10);

        verify(kafkaTemplate, times(1)).send(eq(StockEventPublisher.TOPIC), eq("1"), anyString());
    }

    @Test
    void kafkaFailureNeverPropagates() {
        given(kafkaTemplate.send(eq(StockEventPublisher.TOPIC), anyString(), anyString()))
                .willThrow(new RuntimeException("broker down"));

        new StockEventPublisher(kafkaTemplate, 5, Runnable::run).released(1, 2, 12);

        verify(kafkaTemplate, never()).flush();
    }

    @Test
    void sendingNeverRunsOnTheCallerThread() {
        java.util.List<Runnable> queued = new java.util.ArrayList<>();

        new StockEventPublisher(kafkaTemplate, 5, queued::add).released(1, 2, 12);

        verify(kafkaTemplate, never()).send(anyString(), anyString(), anyString());
        assertThat(queued).hasSize(1);
    }
}
