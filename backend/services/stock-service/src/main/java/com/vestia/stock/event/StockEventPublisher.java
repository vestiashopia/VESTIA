package com.vestia.stock.event;

import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Executor;
import java.util.concurrent.Executors;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

/**
 * Publie les événements de stock dans Kafka (topic vestia.stock.events), au format
 * {event_id, event_type, timestamp, service, data} défini dans data/kafka/producers/event_schema.py.
 *
 * <p>Best effort : l'envoi a lieu après le commit de la transaction, sur un thread dédié.
 * La requête HTTP n'attend jamais Kafka (création du producteur, métadonnées, broker en
 * panne) et une panne Kafka n'annule jamais une réservation.
 */
@Component
public class StockEventPublisher {

    public static final String TOPIC = "vestia.stock.events";
    private static final Logger log = LoggerFactory.getLogger(StockEventPublisher.class);

    private final KafkaTemplate<String, String> kafkaTemplate;
    private final int lowStockThreshold;
    private final Executor executor;

    @org.springframework.beans.factory.annotation.Autowired
    public StockEventPublisher(
            KafkaTemplate<String, String> kafkaTemplate,
            @Value("${stock.low-threshold:5}") int lowStockThreshold) {
        // Un seul thread : les événements d'un même produit restent dans l'ordre
        this(kafkaTemplate, lowStockThreshold, Executors.newSingleThreadExecutor(runnable -> {
            Thread thread = new Thread(runnable, "stock-kafka-publisher");
            thread.setDaemon(true);
            return thread;
        }));
    }

    StockEventPublisher(KafkaTemplate<String, String> kafkaTemplate, int lowStockThreshold, Executor executor) {
        this.kafkaTemplate = kafkaTemplate;
        this.lowStockThreshold = lowStockThreshold;
        this.executor = executor;
    }

    public void reserved(int productId, int quantity, int remaining) {
        publish("STOCK_RESERVED", productId, quantity, remaining);
        publishLowStockIfNeeded(productId, remaining);
    }

    public void released(int productId, int quantity, int remaining) {
        publish("STOCK_RELEASED", productId, quantity, remaining);
    }

    public void replenished(int productId, int remaining) {
        publish("STOCK_REPLENISHED", productId, remaining, remaining);
        publishLowStockIfNeeded(productId, remaining);
    }

    private void publishLowStockIfNeeded(int productId, int remaining) {
        if (remaining <= lowStockThreshold) {
            publish("STOCK_LOW", productId, 0, remaining);
        }
    }

    private void publish(String eventType, int productId, int quantity, int remaining) {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("product_id", productId);
        data.put("quantity", quantity);
        data.put("remaining", remaining);
        data.put("threshold", lowStockThreshold);
        String payload = toJson(eventType, data);
        String key = Integer.toString(productId);

        Runnable send = () -> executor.execute(() -> {
            try {
                kafkaTemplate.send(TOPIC, key, payload).whenComplete((result, error) -> {
                    if (error != null) {
                        log.warn("Kafka publish failed for {} (product {}): {}", eventType, productId, error.getMessage());
                    }
                });
            } catch (RuntimeException exception) {
                log.warn("Kafka unavailable, {} dropped (product {}): {}", eventType, productId, exception.getMessage());
            }
        });

        if (TransactionSynchronizationManager.isSynchronizationActive()) {
            TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
                @Override
                public void afterCommit() {
                    send.run();
                }
            });
        } else {
            send.run();
        }
    }

    /** JSON minimal (valeurs numériques uniquement dans data), sans dépendre de la version de Jackson. */
    static String toJson(String eventType, Map<String, Object> data) {
        StringBuilder json = new StringBuilder("{")
                .append("\"event_id\":\"").append(UUID.randomUUID()).append("\",")
                .append("\"event_type\":\"").append(eventType).append("\",")
                .append("\"timestamp\":\"").append(Instant.now()).append("\",")
                .append("\"service\":\"stock-service\",")
                .append("\"data\":{");
        boolean first = true;
        for (Map.Entry<String, Object> entry : data.entrySet()) {
            if (!first) {
                json.append(',');
            }
            json.append('"').append(entry.getKey()).append("\":").append(entry.getValue());
            first = false;
        }
        return json.append("}}").toString();
    }
}
