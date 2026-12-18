# VESTIA — Plateforme E-Commerce Mode

> Marketplace de mode basée sur une architecture microservices.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    Application Market (Frontend)                │
│                         React · 5 onglets                       │
└──────────────────────────────┬──────────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────────┐
│              API Gateway (Nginx) — port 8080                    │
│           vérifie le JWT · limite les appels (rate limit)       │
└──┬──────┬──────┬──────┬──────┬──────┬───────────────────────────┘
   │      │      │      │      │      │
   ▼      ▼      ▼      ▼      ▼      ▼
┌──────┐┌──────┐┌──────┐┌──────┐┌──────┐┌──────┐
│ Auth ││Catal.││Stock ││Orders││Paiem.││Notif.│
│ 8081 ││ 8082 ││ 8083 ││ 8084 ││ 8085 ││ 8087 │
│Spring││Spring││Spring││Fast  ││Fast  ││Fast  │
│ Boot ││ Boot ││ Boot ││ API  ││ API  ││ API  │
└──┬───┘└──┬───┘└──┬───┘└──┬───┘└──┬───┘└──┬───┘
   │       │       │       │       │       │
   ▼       ▼       ▼       ▼       ▼       ▼
  PG    MongoDB    PG      PG      PG      PG
                               │
                    ┌──────────▼──────────┐
                    │      Kafka          │
                    │  (événements)       │
                    └──┬──────────┬───────┘
                       │          │
                       ▼          ▼
                   Lakehouse   Spark
                   (MinIO S3)  Streaming
                   4 zones     fenêtres
                       │       alertes
                       ▼
                   Dashboard API
                   (lecture seule)
```

## Structure du Projet

```
VESTIA/
├── backend/                          ← Microservices
│   ├── docker-compose.yml            ← Orchestre les 6 services
│   ├── .env.example                  ← Template de configuration
│   ├── gateway/
│   │   └── nginx.conf                ← API Gateway (routage, auth, rate limit)
│   └── services/
│       ├── auth-service/             ← Authentification JWT (Spring Boot)
│       ├── catalog-service/          ← Catalogue produits (Spring Boot + MongoDB)
│       ├── stock-service/            ← Gestion des stocks (Spring Boot)
│       ├── orders-service/           ← Commandes + Saga (FastAPI)
│       ├── payment-service/          ← Paiements (FastAPI)
│       └── notification-service/     ← Notifications email (FastAPI)
│
├── data/                             ← Couche Données
│   ├── docker-compose.yml            ← Kafka + MinIO + Spark + Dashboard
│   ├── kafka/producers/              ← Module producteur d'événements
│   ├── spark/jobs/                   ← Jobs Spark Streaming
│   ├── lakehouse/                    ← Configuration MinIO (4 zones)
│   └── dashboard-api/               ← API lecture seule (FastAPI)
│
└── frontend/                         ← Application React / Vite
```

## Services

| Service | Port | Techno | Base de données |
|---------|------|--------|-----------------|
| **Auth** | 8081 | Spring Boot | PostgreSQL |
| **Catalogue** | 8082 | Spring Boot | MongoDB |
| **Stock** | 8083 | Spring Boot | PostgreSQL |
| **Orders** | 8084 | FastAPI | PostgreSQL (Neon) |
| **Payment** | 8085 | FastAPI | PostgreSQL (Neon) |
| **Notification** | 8087 | FastAPI | PostgreSQL (Neon) |

## Routes API

Toutes les requêtes passent par le Gateway (port 8080) :

| Route | Service | Auth |
|-------|---------|------|
| `POST /api/v1/auth/login` | Auth | Non |
| `POST /api/v1/auth/register` | Auth | Non |
| `GET /api/v1/products/**` | Catalogue | Non |
| `GET /api/v1/inventory/**` | Stock | Non (lecture) |
| `POST /api/v1/cart/**` | Orders | Oui |
| `POST /api/v1/orders/**` | Orders | Oui |
| `POST /api/v1/payments/**` | Payment | Oui |
| `GET /api/v1/notifications/**` | Notification | Oui |

## Lancement

```bash
cp .env.example .env         # Remplir les valeurs
docker-compose up -d         # Lance TOUT : services + gateway + Kafka + MinIO + Spark + Dashboard
```

Une seule commande démarre toute la plateforme (services, gateway, Kafka, MinIO, Spark streaming et batch, Dashboard).

### Frontend local

Dans un second terminal, depuis `frontend/`:

```bash
cp .env.example .env
pnpm install
pnpm dev
```

Le frontend utilise le proxy Vite vers `http://localhost:8080` pour appeler
`/api/v1/products`; le catalogue doit donc être démarré avec le gateway. Pour
un gateway sur un autre hôte/port, change `VITE_API_PROXY_TARGET` dans
`frontend/.env`.

### Accès

| Service | URL |
|---------|-----|
| API Gateway | http://localhost:8080 |
| MinIO Console | http://localhost:9001 |
| Grafana (métriques, logs, traces) | http://localhost:3000 |
| Jaeger (traces) | http://localhost:16686 |
| Prometheus | http://localhost:9090 |
| Spark UI | http://localhost:8088 |
| Dashboard API | http://localhost:8090/docs |

### Modes de déploiement

```bash
docker compose up -d                                              # standard, observabilité incluse
docker compose -f docker-compose.yml -f docker-compose.ha.yml up -d   # haute disponibilité (≈ 8 Go)
```

## Points indispensables : où les trouver

| Exigence | Mise en œuvre | Documentation / preuve |
|---|---|---|
| **Base relationnelle** | PostgreSQL, un schéma par service, 3NF, PK/FK/CHECK/UNIQUE, migrations Alembic et Flyway, index alignés sur les requêtes | [`backend/docs/database`](backend/docs/database/README.md) |
| **Base NoSQL** | MongoDB pour le catalogue (attributs variables, agrégat produit, lecture intensive), index composés, pagination | [`backend/docs/database` §2](backend/docs/database/README.md#2-base-nosql-mongodb--le-catalogue) |
| **Data Lake** | MinIO Bronze/Silver/Gold/Platinum, 6 sources (5 flux Kafka + catalogue MongoDB), Parquet partitionné, chiffrement SSE, comptes à moindre privilège, pseudonymisation, rétention | [`data/lakehouse`](data/lakehouse/README.md) |
| **Scalable et résiliente** | services sans état répliqués, Kafka 3 brokers RF 3, 2 workers Spark, healthchecks, circuit breaker, saga, idempotence, Prometheus et Grafana avec alertes | [`backend/docs/architecture`](backend/docs/architecture/README.md), test de bascule [`benchmarks/resilience`](benchmarks/resilience/kafka_failover.sh) |
| **Monitoring (observabilité)** | OpenTelemetry (SDK Python + agent Java) → Collector → **Prometheus** (métriques), **Loki** (logs), **Jaeger** (traces) → **Grafana** (2 tableaux de bord, liens trace ↔ logs), alertes Prometheus | [`backend/observability`](backend/observability/README.md) |
| **API** | Gateway unique, REST versionné, OpenAPI, JWT vérifié deux fois, RBAC, rate limiting, routes internes bloquées | [`backend/contracts/openapi`](backend/contracts/openapi/README.md), [`backend/contracts/kafka`](backend/contracts/kafka/README.md) |
| **Streaming et batch** | Spark Structured Streaming (`run_pipeline.py`, 15 s) + job batch quotidien planifié (`batch_daily.py`, service `spark-batch`) | [`data/README.md`](data/README.md) |
| **Transformation des données** | Bronze → Silver (dédoublonnage, validation, quarantaine, pseudonymisation, compaction) → Gold/Platinum (KPIs, enrichissement catalogue), rapport qualité | [`data/spark/jobs/batch_daily.py`](data/spark/jobs/batch_daily.py) |
| **Optimisation mesurée** | index PostgreSQL (jusqu'à ×59), index + pagination MongoDB, compaction et réglages Spark, mesurés avant et après | [`benchmarks/README.md`](benchmarks/README.md) |

## Principe Clé

**Un seul service orchestre : Orders (Commandes).**

Orders appelle Stock (réserver), Catalogue (prix/fiche), Payment (encaisser). Les autres services ne s'appellent pas entre eux. C'est le pattern **Saga**.

