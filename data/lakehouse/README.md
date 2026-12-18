# Data Lake (Lakehouse MinIO)

## 1. Sources multiples

| Source | Nature | Mode d'ingestion | Arrivée en Bronze |
|---|---|---|---|
| orders-service (PostgreSQL) | événements de commande | **streaming** Kafka `vestia.orders.events` | `bronze/orders/` |
| payment-service (PostgreSQL) | paiements, remboursements | streaming `vestia.payments.events` | `bronze/payments/` |
| stock-service (PostgreSQL) | réservations, alertes de stock | streaming `vestia.stock.events` | `bronze/stock/` |
| notification-service | e-mails envoyés ou en échec | streaming `vestia.notifications.events` | `bronze/notifications/` |
| Frontend (navigateur) | vues, ajouts au panier, recherches | API `/api/v1/events/clicks` puis streaming `vestia.clicks.events` | `bronze/clicks/` |
| **catalog-service (MongoDB)** | référentiel produits | **batch** quotidien, API REST | `bronze/catalog/snapshot_date=J/` |

Les sources sont hétérogènes (PostgreSQL, MongoDB, navigateur), en Java et en Python, et arrivent en flux continu ou en lot. Elles convergent toutes vers un format commun : une enveloppe d'événement `event_id`, `event_type`, `timestamp`, `service`, `data`, documentée dans [`backend/contracts/kafka`](../../backend/contracts/kafka/README.md), stockée en Parquet.

## 2. Zones (architecture médaillon)

| Zone | Écrite par | Contenu | Format |
|---|---|---|---|
| **Bronze** | streaming (15 s) et batch (catalogue) | événements bruts, immuables, partitionnés par `event_type` | Parquet |
| **Silver** | streaming (fenêtres 5 min) et **batch** (`*_clean/`) | données dédoublonnées, validées, **pseudonymisées**, compactées (1 fichier par jour), partitionnées par `event_date` ; lignes rejetées dans `_quarantine/` | Parquet |
| **Gold** | streaming | KPIs prêts pour le dashboard (CA du jour, paiements, alertes stock, tendances) | JSON |
| **Platinum** | **batch quotidien** | rapports finaux sans aucune donnée personnelle : ventes par produit et par catégorie enrichies du catalogue, rapport qualité, exports CSV | JSON, CSV |

## 3. Performance

| Optimisation | Gain mesuré (`benchmarks/results/spark.json`) |
|---|---|
| Format **Parquet** en colonnes et compressé | Spark ne lit que les colonnes utiles |
| **Partitionnement** de Bronze par `event_type`, de Silver par `event_date` | les partitions inutiles ne sont pas lues (élagage) |
| **Compaction** par le batch : des milliers de petits fichiers de micro-batch regroupés en 1 fichier par jour | voir le benchmark A |
| `spark.sql.shuffle.partitions = 4` au lieu de 200 | voir le benchmark B |
| Calcul de Gold dans le même `foreachBatch` que l'écriture Bronze | une seule lecture Kafka par micro-batch |

## 4. Sécurité et protection des données

| Mesure | Mise en œuvre |
|---|---|
| **Moindre privilège** | Le compte root MinIO ne sert qu'à l'initialisation. Spark utilise `spark-writer` (lecture et écriture sur les 4 zones, sans administration). Le dashboard utilise `dashboard-reader`, qui peut lire seulement **gold et platinum** (et lister les zones pour les statistiques) : il **ne peut pas** lire les données brutes ni écrire. Politiques dans [`policies/`](policies). |
| **Chiffrement au repos** | SSE-S3 activé par défaut sur chaque bucket (`mc encrypt set sse-s3`), clé KMS `MINIO_KMS_SECRET_KEY` |
| **Pas d'accès anonyme** | `mc anonymous set none` sur chaque bucket |
| **Exposition réseau** | ports 9000 et 9001 liés à `127.0.0.1` seulement. Les services accèdent à MinIO par le réseau Docker interne. |
| **Minimisation (RGPD)** | Les schémas Spark (lecture avec schéma) ne retiennent que les champs utiles : e-mails, noms et adresses présents dans les messages Kafka **n'entrent jamais** dans le Lakehouse. |
| **Pseudonymisation** | En Silver, `customer_id` est remplacé par `customer_key = SHA-256(sel ‖ id)`. Les comptages de clients distincts restent exacts, mais l'identifiant réel ne sort pas de Bronze. Le sel (`LAKEHOUSE_PSEUDO_SALT`) est un secret. |
| **Rapports anonymes** | La zone Platinum ne contient aucun identifiant client. |
| **Rétention** | Règles ILM : les événements bruts de Bronze expirent après `LAKEHOUSE_BRONZE_RETENTION_DAYS` jours (365 par défaut). Les checkpoints Spark ne sont pas concernés. |
| **Accès applicatif** | La Dashboard API exige un JWT et un rôle (`ADMIN`, `LOGISTICS`, `CATALOG_MANAGER`) pour chaque vue, et ne fait que lire. |
| **Qualité** | dédoublonnage par `event_id`, rejet en quarantaine des lignes incomplètes, rapport `platinum/data_quality/` (taux de qualité par source) |

Vérification : après `docker compose up`, on peut contrôler ces règles :

```bash
docker exec vestia-minio-init mc admin user info vestia dashboard-reader   # politique dashboard-reader
docker exec vestia-minio-init mc encrypt info vestia/bronze                 # SSE-S3
docker exec vestia-minio-init mc ilm rule ls vestia/bronze                  # rétention
```

**À changer en production** : tous les secrets `LAKEHOUSE_*`, `MINIO_ROOT_*`, `MINIO_KMS_SECRET_KEY` (voir `.env.example`), et activer TLS sur MinIO. La clé KMS ne doit **jamais** changer une fois des données écrites.
