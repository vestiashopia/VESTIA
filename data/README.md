# VESTIA — Couche Données

Pipeline de données temps réel pour la plateforme VESTIA.

## Architecture

```
Microservices ──publish──► Kafka ──► Spark Streaming ──► Lakehouse (MinIO)
                              │                              │
                              │                              ▼
                              │                        Dashboard API
                              │                        (lecture seule)
                              ▼
                         Lakehouse Bronze
                         (données brutes)
```

## Composants

| Composant | Techno | Port | Rôle |
|-----------|--------|------|------|
| **Kafka** | Confluent 7.6 | 9092 / 29092 | Broker d'événements |
| **Zookeeper** | Confluent 7.6 | 2181 | Coordination Kafka |
| **MinIO** | MinIO S3 | 9000 / 9001 | Lakehouse (stockage objet) |
| **Spark Master** | Bitnami Spark 3.5 | 8088 / 7077 | Traitement distribué |
| **Spark Worker** | Bitnami Spark 3.5 | — | Exécution des jobs |
| **Dashboard API** | FastAPI | 8090 | API lecture seule |

## Lakehouse — 4 Zones

| Zone | Contenu |
|------|---------|
| **Bronze** | Données brutes (événements Kafka en Parquet) |
| **Silver** | Données nettoyées et agrégées (fenêtres 5 min) |
| **Gold** | Données métier prêtes pour le dashboard |
| **Platinum** | Rapports et exports finaux (batch quotidien, sans donnée personnelle) |

## Topics Kafka

| Topic | Service | Événements |
|-------|---------|-----------|
| `vestia.orders.events` | orders-service | ORDER_CREATED, ORDER_CONFIRMED, ORDER_CANCELLED... |
| `vestia.payments.events` | payment-service | PAYMENT_SUCCEEDED, REFUND_ISSUED... |
| `vestia.stock.events` | stock-service | STOCK_RESERVED, STOCK_LOW... |
| `vestia.clicks.events` | frontend | PAGE_VIEW, ADD_TO_CART, SEARCH_QUERY... |
| `vestia.notifications.events` | notification-service | EMAIL_SENT... |

## Lancement

```bash
cd data/
docker-compose up -d
```

Accès :
- **Kafka** : `localhost:29092`
- **MinIO Console** : http://localhost:9001 (vestia-admin / vestia-secret-2024)
- **Spark UI** : http://localhost:8088
- **Dashboard API** : http://localhost:8090/docs

## Jobs Spark

| Job | Mode | Déclenchement | Rôle |
|---|---|---|---|
| `run_pipeline.py` (`stream_orders`, `stream_clicks`, `stream_operations`) | **streaming** | en continu, micro-batch de 15 s (service `spark-streaming`) | Kafka → Bronze → Gold (KPIs temps réel), Silver (fenêtres de 5 min) |
| `batch_daily.py` | **batch** | au démarrage + toutes les 24 h (service `spark-batch`, `batch_scheduler.sh`) | catalogue MongoDB → Bronze ; Bronze → Silver nettoyé, pseudonymisé et compacté ; Platinum (ventes par produit et catégorie, qualité, exports CSV) |

Lancer le batch à la demande :

```bash
docker exec vestia-spark-batch spark-submit --master spark://spark-master:7077 \
  --packages org.apache.hadoop:hadoop-aws:3.3.4 --conf spark.jars.ivy=/opt/ivy /opt/spark-jobs/batch_daily.py
```

Rapports : `GET /api/v1/dashboard/reports` (rôle ADMIN).


```bash
# Lancer le streaming des commandes
docker exec vestia-spark-master spark-submit \
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0,org.apache.hadoop:hadoop-aws:3.3.4 \
  /opt/spark-jobs/stream_orders.py

# Lancer le streaming des clics
docker exec vestia-spark-master spark-submit \
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0,org.apache.hadoop:hadoop-aws:3.3.4 \
  /opt/spark-jobs/stream_clicks.py
```
