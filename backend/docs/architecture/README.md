# Architecture : scalabilité et résilience

## 1. Vue d'ensemble

```mermaid
flowchart LR
    FE[Frontend React] --> GW[API Gateway Nginx<br/>JWT · rate limit · routage]
    GW --> AUTH[auth] & CAT[catalog] & STK[stock] & ORD[orders ×N] & PAY[payment ×N] & NOT[notification ×N] & DASH[dashboard-api]
    AUTH & STK --> PG[(PostgreSQL Neon<br/>1 schéma / service)]
    ORD & PAY & NOT --> PG
    CAT --> MG[(MongoDB)]
    ORD -- saga HTTP + circuit breaker --> CAT & STK & PAY
    ORD & PAY & NOT & STK -- acks=all --> K{{Kafka<br/>3 brokers · RF 3}}
    DASH -- clics --> K
    K --> SS[Spark Streaming<br/>15 s] --> LH[(Lakehouse MinIO<br/>bronze · silver · gold · platinum)]
    CAT -- REST --> SB[Spark Batch<br/>quotidien] --> LH
    LH --> DASH
    AUTH & CAT & STK & ORD & PAY & NOT & DASH -. OTLP .-> OTEL[OpenTelemetry Collector]
    OTEL --> PROM[Prometheus] & LOKI[Loki] & JAE[Jaeger]
    PROM & LOKI & JAE --> GRAF[Grafana]
```

Deux modes de déploiement, sur la même base de code :

| Mode | Commande | Usage |
|---|---|---|
| Standard | `docker compose up -d` | développement et démonstration ; tient dans 4 Go de RAM |
| **Haute disponibilité** | `docker compose -f docker-compose.yml -f docker-compose.ha.yml up -d` | 3 brokers Kafka, 2 workers Spark, 2 réplicas d'orders, payment et notification, limites mémoire (environ 8 Go) |

## 2. Tenir la charge (scalabilité)

| Choix | Effet |
|---|---|
| **Microservices sans état** : la session est dans le JWT, l'état en base | N'importe quel réplica peut traiter n'importe quelle requête. En mode HA, `deploy.replicas: 2`, et `docker compose up --scale orders-service=4` suffit pour ajouter des instances. |
| **Répartition par la gateway** | Nginx résout les services par le DNS Docker (`resolver 127.0.0.11 valid=10s`) et répartit les requêtes entre tous les réplicas, sans configuration supplémentaire. |
| **Rate limiting** (20 req/s par IP, rafale de 40) | Un client abusif ou un robot ne peut pas saturer les services. |
| **Asynchrone par Kafka** | Les services publient leurs événements sans attendre l'analytique. Une charge d'écriture sur le Lakehouse ne ralentit jamais une commande. |
| **Kafka : 3 partitions par topic** | Jusqu'à 3 consommateurs en parallèle par groupe ; l'ordre est garanti par clé (par commande). |
| **Spark** : workers ajoutables, `shuffle.partitions = 4`, Bronze partitionné par `event_type`, compaction quotidienne | Le calcul se répartit sur les workers. Les trois optimisations sont mesurées dans [`benchmarks/`](../../../benchmarks/README.md). |
| **Index alignés sur les requêtes** (PostgreSQL et MongoDB), **pagination** du catalogue | Le temps de réponse ne dépend plus de la taille des tables : file staff ×59 sur 1 million de commandes. |
| **Lakehouse objet (S3)** | La capacité de stockage croît indépendamment du calcul. |

## 3. Résister aux pannes (résilience)

### 3.1 Mécanismes

| Mécanisme | Où | Comportement |
|---|---|---|
| **Healthchecks** | tous les conteneurs (`/health`, `/actuator/health`, `kafka-broker-api-versions`, `/minio/health/live`) | Docker connaît l'état réel de chaque service. Les dépendances attendent `service_healthy` ou `service_completed_successfully` (Kafka et MinIO prêts avant Spark). |
| **Redémarrage automatique** | `restart: unless-stopped` | Un processus qui plante redémarre seul. |
| **Circuit breaker** | orders-service → catalog, stock, payment (`app/core/circuit_breaker.py`) | Après 5 échecs consécutifs, le circuit s'ouvre : réponse 503 **immédiate** pendant 30 s au lieu d'attendre les délais d'expiration, puis une requête d'essai. Cela évite l'épuisement des workers et la panne en cascade. L'état des circuits est visible sur `/health`. |
| **Retry avec délai** | lectures catalogue et stock (tenacity, 3 essais) | absorbe les erreurs réseau passagères |
| **Aucun retry des écritures non idempotentes** + **clé d'idempotence** | réservation de stock, paiement (`idempotency_key UNIQUE`) | Pas de double débit. Si une réponse de paiement se perd, on **consulte** le paiement enregistré au lieu de le refaire. |
| **Saga avec compensation** | orders-service | Si le paiement échoue après la réservation, le stock est libéré, y compris quand le circuit est ouvert : la compensation passe toujours. |
| **Dégradation contrôlée** | producteurs Kafka des services, notifications | Kafka ou SMTP indisponible ne bloque jamais une commande. L'événement ou l'e-mail est journalisé et la commande aboutit. |
| **Kafka répliqué** (mode HA) | RF 3, `min.insync.replicas=2`, `unclean.leader.election=false`, producteurs `acks=all` + idempotents | Un broker peut tomber **sans perte ni interruption**. Avec deux brokers tombés, Kafka **refuse** les écritures plutôt que de risquer une perte. |
| **Spark** | checkpoints dans MinIO, `failOnDataLoss=false`, 2 workers (HA), `task.maxFailures=8` | Au redémarrage, le streaming reprend exactement à l'offset Kafka suivant le dernier lot validé. Les tâches perdues avec un worker sont relancées sur l'autre. |
| **Batch** | `batch_scheduler.sh` | Un échec est journalisé et le job repart au créneau suivant. Écriture par partition (`partitionOverwriteMode=dynamic`) : un batch interrompu ne corrompt pas les autres jours. |
| **Migrations sûres** | `CREATE INDEX CONCURRENTLY` ; un seul conteneur `*-migrate` en mode HA (`RUN_MIGRATIONS=false` sur les réplicas) | Pas de verrou bloquant en production, pas de migrations jouées en parallèle. |
| **Limites mémoire** (mode HA) | services répliqués | Une fuite mémoire tue un seul conteneur, qui redémarre, au lieu d'affamer la machine entière. |
| **Observabilité et alertes** | OpenTelemetry → Prometheus (métriques), Loki (logs), Jaeger (traces distribuées), Grafana ; alertes Prometheus (`alerts.yml`) : service arrêté, taux de 5xx > 5 %, p95 > 1 s, retard des consommateurs Kafka, partitions sous-répliquées | Les pannes sont détectées avant que les utilisateurs les signalent, et une trace permet de retrouver le service fautif en un clic ([`backend/observability`](../../observability/README.md)). |

### 3.2 Scénarios de panne

| Panne | Effet observé |
|---|---|
| Un réplica d'orders-service tombe | La gateway envoie les requêtes vers l'autre réplica. Docker redémarre celui qui est tombé. |
| Le catalogue est arrêté | Les fiches produit renvoient 503. Après 5 échecs, orders-service répond 503 en moins d'1 ms au lieu de 15 s. Le reste de la boutique fonctionne (panier, suivi de commande). |
| Le service de paiement est injoignable | La commande passe en échec de paiement et **le stock réservé est libéré**. Aucun débit n'a lieu. |
| Un broker Kafka sur 3 tombe | **0 message perdu** sur 150 000 envoyés pendant la panne. Les partitions basculent sur un autre leader. Résultat mesuré : `benchmarks/results/kafka_failover.json`. |
| 2 brokers Kafka sur 3 tombent | Les écritures sont refusées (`min.insync.replicas`). Les services continuent de prendre des commandes, et seuls les événements analytiques sont perdus, ce qui est journalisé. |
| Le worker Spark tombe | Le second worker reprend les tâches. Si les deux tombent, le streaming reprend au checkpoint dès leur retour. |
| MinIO est indisponible | Le dashboard renvoie des listes vides (pas d'erreur 500). Spark redémarre et reprend au checkpoint. |
| Base Neon lente au réveil | Délai de paiement de 30 s, puis consultation du paiement enregistré. Aucune commande payée n'est annulée à tort. |

### 3.3 Limites connues (environnement de démonstration)

- **Zookeeper, MinIO et le Spark master sont des instances uniques.** En production, il faudrait passer Kafka en mode KRaft avec 3 contrôleurs, MinIO en mode distribué (4 nœuds ou plus, code d'effacement) et activer la haute disponibilité du Spark master via Zookeeper.
- La base PostgreSQL est un service managé (Neon) : sa haute disponibilité et ses sauvegardes relèvent du fournisseur.
- MongoDB tourne en instance unique ; un replica set de 3 nœuds serait nécessaire en production.
