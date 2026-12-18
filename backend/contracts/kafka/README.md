# Contrat des événements Kafka

## Enveloppe commune (tous les topics)

```json
{
  "event_id":  "3f1c…-uuid",          // unique : clé de dédoublonnage dans Spark
  "event_type": "ORDER_CONFIRMED",
  "timestamp": "2026-12-17T10:15:00Z", // UTC, ISO 8601
  "service":   "orders-service",
  "data":      { … }                    // charge utile propre au topic
}
```

Clé du message : l'identifiant métier (`order_id`, `product_id`, etc.). Tous les événements d'une même commande vont dans la même partition, donc dans l'ordre.

## Topics

| Topic | Producteur | Événements | `data` |
|---|---|---|---|
| `vestia.orders.events` | orders-service | ORDER_CREATED, ORDER_CONFIRMED, ORDER_CANCELLED, ORDER_SHIPPED | `order_id, customer_id, total_cents, item_count, status, items[{product_id, quantity, line_total_cents}]` |
| `vestia.payments.events` | payment-service | PAYMENT_SUCCEEDED, PAYMENT_FAILED, REFUND_ISSUED | `payment_id, order_id, customer_id, amount_cents, status` |
| `vestia.stock.events` | stock-service (Java) | STOCK_RESERVED, STOCK_RELEASED, STOCK_LOW | `product_id, quantity, remaining, threshold` |
| `vestia.notifications.events` | notification-service | EMAIL_SENT, EMAIL_FAILED | `notification_id, type, channel, sent` |
| `vestia.clicks.events` | dashboard-api (frontend) | PAGE_VIEW, ADD_TO_CART, REMOVE_FROM_CART, SEARCH_QUERY | `product_id, customer_id, page, action, quantity, query` |

## Garanties

| Paramètre | Valeur | Raison |
|---|---|---|
| Partitions | 3 par topic | parallélisme de consommation |
| Réplication (mode HA) | 3, `min.insync.replicas=2` | tolère la perte d'un broker sans perte de données |
| Producteurs des événements métier | `acks=all`, `enable.idempotence=true` | pas de perte, pas de doublon lors d'un nouvel envoi |
| Producteur des clics | `acks=1` | volume élevé, perte d'un clic acceptable |
| Création automatique des topics | désactivée | les topics sont créés explicitement par `kafka-init` |
| Consommateur Spark | checkpoints, `startingOffsets=earliest` | reprise exacte après redémarrage ; doublons éventuels éliminés par `event_id` |

Évolution du schéma : uniquement des **ajouts de champs optionnels** (exemple : `items` ajouté aux commandes). Spark lit avec un schéma explicite et `mergeSchema`, donc les anciens événements restent lisibles.
