# Optimisations mesurées (avant → après)

Chaque optimisation est **justifiée par une requête ou un traitement réel** du projet, puis **mesurée** avec un script reproductible. Les scripts tournent dans des conteneurs jetables et ne touchent jamais les bases du projet. Les résultats bruts sont dans [`results/`](results).

| # | Script | Résultat brut |
|---|---|---|
| 1 | `python3 benchmarks/postgres/bench_postgres.py` | [`results/postgres.json`](results/postgres.json) |
| 2 | `sh benchmarks/mongo/bench_mongo.sh` | [`results/mongo.json`](results/mongo.json) |
| 3 | `sh benchmarks/spark/bench_spark.sh` | [`results/spark.json`](results/spark.json) |
| 4 | `sh benchmarks/resilience/kafka_failover.sh` | [`results/kafka_failover.json`](results/kafka_failover.json) |

Machine de mesure : MacBook, Docker Desktop avec 4 Go de RAM et 8 vCPU. Les valeurs absolues dépendent de la machine ; ce sont les **rapports avant/après** qui comptent.

---

## 1. PostgreSQL : index alignés sur les requêtes

**Problème** : les index existants ne portaient que sur la colonne filtrée (`customer_id`, `status`, `order_id`, `customer_email`). Pour toute requête avec `ORDER BY created_at`, PostgreSQL devait donc lire toutes les lignes correspondantes puis **les trier**. Pour la file staff (`status = 'CONFIRMED' … LIMIT 50`), cela voulait dire lire puis trier environ 16 000 commandes pour en garder 50. Le compteur de notifications non lues chargeait toutes les lignes en Python pour les compter avec `len()`.

**Optimisation** : des index composés `(filtre, created_at)`, des index partiels (paniers actifs, notifications non lues) et un `COUNT(*)` en SQL. Ils sont appliqués par les migrations `orders 0003`, `payments 0004` et `notifications 0003`, avec `CONCURRENTLY` pour ne pas bloquer la production.

**Protocole** : PostgreSQL 16, 200 000 clients, 1 million de commandes, de paiements, de paniers et de notifications. `EXPLAIN (ANALYZE, BUFFERS)` est lancé sur les requêtes copiées des repositories, avec 40 paramètres aléatoires identiques avant et après. Pour chaque paramètre, on garde le meilleur de 3 passes. Le cache est préchargé (`pg_prewarm`), pour mesurer le plan d'exécution plutôt que le disque de la VM Docker.

| Requête (repository) | Avant : plan | Après : plan | Médiane avant | Médiane après | Gain | Blocs lus |
|---|---|---|---|---|---|---|
| `list_all_orders` (file staff, LIMIT 50) | Bitmap scan + **Sort** de toutes les CONFIRMED | Index scan `idx_orders_status_created`, arrêt à 50 | **17,41 ms** | **0,29 ms** | **×59** | 462 → 205 |
| `get_active_cart` | Bitmap scan + filtre statut | Index scan partiel | 0,146 ms | 0,066 ms | ×2,2 | 8 → 2 |
| `get_payment_by_order` (LIMIT 1) | Index scan + **Sort** | Index scan déjà trié | 0,138 ms | 0,068 ms | ×2,0 | 4 → 4 |
| `list_payments` (client) | Bitmap scan + **Sort** | Index scan déjà trié | 0,213 ms | 0,100 ms | ×2,1 | 8 → 8 |
| `list_by_email` (notifications) | Index scan + **Sort** | Index scan déjà trié | 0,205 ms | 0,107 ms | ×1,9 | 8 → 8 |
| `count_unread` | lecture des lignes et `len()` en Python | `COUNT(*)` en lecture d'index seul (index-only scan, index partiel) | 0,166 ms | 0,113 ms | ×1,5 | 8 → 3 |
| `list_orders` (historique client) | Bitmap scan + Sort | inchangé : 5 lignes, le planificateur garde le tri | 0,174 ms | 0,130 ms | ×1,3 | 8 → 8 |

**Lecture** : le gain est massif quand la requête paginait sur beaucoup de lignes (file staff, ×59 ; le p95 passe de 21 ms à 0,4 ms). Il est d'environ ×2 sur les recherches ponctuelles, où l'on économise le tri. Il est négligeable quand le client n'a que quelques lignes (historique), et nous le signalons tel quel. L'écart grandit avec le volume : un tri est en O(n log n), un parcours d'index borné reste constant.

**Coût** : les index passent de 307 à 525 Mo, parce que les anciens index sont conservés (règle des migrations additives). Les anciens index mono-colonne, désormais redondants, sont listés dans [`backend/docs/database`](../backend/docs/database/README.md#15-performance--index) et peuvent être supprimés. Le surcoût d'écriture (7 index de plus à mettre à jour par insertion) **n'a pas pu être mesuré de façon fiable** sur cette machine : deux séries d'insertions donnent des écarts de ±40 % dans les deux sens, à cause du bruit de la VM Docker.

---

## 2. MongoDB : pagination et index `{statut, id_produit}`

**Problème** : `GET /api/v1/products` renvoie **tout** le catalogue actif à chaque appel (`findAllByStatusOrderByProductIdAsc`). C'est acceptable avec 11 produits, mais le temps et la taille de réponse croissent linéairement avec le catalogue.

**Optimisation** :
1. une **pagination** optionnelle `?page=&size=` (au plus 100) avec le total dans `X-Total-Count`. Sans paramètre, le comportement est inchangé, donc le frontend actuel n'est pas cassé ;
2. un index composé **`{statut: 1, id_produit: 1}`** : l'égalité sur le statut puis le tri par identifiant permettent de lire exactement la page demandée.

**Protocole** : MongoDB 7, 200 000 produits (90 % actifs) au format réel du catalogue, insérés dans un ordre aléatoire. Médiane de 15 exécutions côté client, plus `explain("executionStats")`.

| Requête | Index actuels | + `{statut, id_produit}` |
|---|---|---|
| Q1 liste complète (API actuelle) | 7 841 ms · 200 000 documents lus · **126 Mo** renvoyés | 5 838 ms · 180 151 documents lus · 126 Mo |
| **Q2 page 1 paginée (24 produits)** | 3 ms · 25 documents lus · **17 Ko** | 3 ms · 24 documents lus · 17 Ko |
| Q3 page 200 (`skip 4800`) | 19 ms · **5 339 documents lus** | **7 ms · 24 documents lus** (×2,7) |
| Q4 fiche produit | 1 ms · 1 document | 2 ms · 1 document (inchangé) |

**Lecture** :
- **Le gain principal vient de la pagination** : 5,8 s et 126 Mo → **3 ms et 17 Ko** par page, soit environ ×2 000 en temps et ×7 500 en volume transféré.
- L'index composé ne change presque rien sur la liste complète. Le temps côté serveur reste de 561 à 651 ms, du même ordre, et l'écart de temps total vient surtout de la désérialisation côté client. Avec les index existants, MongoDB évitait déjà le tri en mémoire en parcourant l'index `id_produit`, mais il devait **charger chaque document** pour vérifier son statut. Avec le nouvel index, seuls les documents de la page sont chargés : sur une page profonde, **24 documents lus au lieu de 5 339**, ×2,7 en temps.
- La fiche produit est déjà servie par l'index unique `id_produit` et ne change pas.

---

## 3. Spark : compaction, partitions de shuffle, partitionnement

**Protocole** : Spark 3.5 local[2] (2 cœurs, comme le worker), 500 000 événements commande. On mesure `compute_gold_kpis`, la requête que le streaming relance à chaque micro-batch. Médiane de 5 exécutions après une exécution d'échauffement.

| Optimisation | Avant | Après | Gain |
|---|---|---|---|
| **A. Compaction** (`batch_daily.py` : Bronze → Silver, 1 fichier par jour) | 8 000 petits fichiers Parquet (environ 8 h de micro-batches de 15 s × 4 types d'événement) : **11 495 ms** | 4 fichiers : **2 868 ms** | **×4,0** |
| B. `spark.sql.shuffle.partitions` | 200 (défaut) : 2 394 ms | 4 (docker-compose) : 2 238 ms | ×1,1 |
| C. Partitionnement Bronze par `event_type`, lecture d'un type | non partitionné : 494 ms | `partitionBy(event_type)` : 446 ms | ×1,1 |

**Lecture** :
- **A** est le gain qui compte. Avec des petits fichiers, Spark passe son temps à ouvrir des fichiers et à lire leurs métadonnées, pas à calculer. C'est la raison d'être de la compaction dans le batch quotidien. Le Bronze du streaming grossissant de milliers de fichiers par jour, le gain augmente avec le temps.
- **B** est faible parce que Spark 3.5 active par défaut l'*Adaptive Query Execution*, qui fusionne déjà automatiquement les partitions de shuffle vides. Le réglage reste utile pour les plans que l'AQE ne couvre pas (le streaming avec état), mais le gain mesuré ici est modeste et nous le présentons comme tel.
- **C** est faible à ce volume : 500 000 lignes compactées en un fichier se lisent vite même sans élagage, et Parquet saute déjà des blocs grâce à ses statistiques min/max. Le partitionnement prend son intérêt quand Bronze atteint plusieurs dizaines de Go.

---

## 4. Résilience mesurée : bascule Kafka

Voir [`benchmarks/resilience/kafka_failover.sh`](resilience/kafka_failover.sh). Cluster isolé de 3 brokers, configuré comme `docker-compose.ha.yml`.

| Mesure | Résultat |
|---|---|
| Messages envoyés pendant la panne (`acks=all`, producteur idempotent, 5 000 msg/s) | 150 000 |
| Messages stockés après l'arrêt brutal (`docker kill`) du broker 2 à t = 8 s | **150 000, soit 0 perte** |
| Débit moyen maintenu | 4 992 msg/s |
| Incidents côté producteur | 5 nouvelles tentatives automatiques (`NETWORK_EXCEPTION … retrying`), aucune erreur remontée |
| Partitions passées à 2 répliques synchronisées (ISR) après la panne | 3 / 3, toutes restent écrivables |
| Écriture avec **2 brokers tombés** | **refusée** (`NOT_ENOUGH_REPLICAS`) : Kafka préfère refuser plutôt que de risquer une perte |
| Retour à 3 répliques après redémarrage des brokers | 39 s |

Contrepartie observée : pendant la bascule, la latence des envois monte (p50 4,6 s, p95 16 s), le temps que le leader soit réélu et que la file du producteur se vide. Les services publient leurs événements de manière asynchrone et non bloquante, donc ce pic n'atteint pas les commandes des clients. Ce test arrête brutalement un broker sur 3 pendant une production continue en `acks=all`, puis vérifie trois choses : aucun message perdu, refus des écritures quand 2 brokers sont tombés (`min.insync.replicas=2`), et temps de retour à 3 répliques. Résultats bruts : [`results/kafka_failover.json`](results/kafka_failover.json).
