# Observabilité : métriques, logs, traces

La pile démarre avec la plateforme (`docker compose up -d`).

```
 services Python (FastAPI)  ── opentelemetry-instrument ─┐
 services Java (Spring)     ── agent OpenTelemetry ──────┤ OTLP (HTTP :4318)
                                                         ▼
                                     ┌──── OpenTelemetry Collector ────┐
                                     │ memory_limiter · filtre · batch │
                                     └──┬────────────┬──────────────┬──┘
                            métriques   │      logs  │      traces  │
                                        ▼            ▼              ▼
                                  Prometheus ◄─── Loki           Jaeger
                                  (+ /metrics                     (UI :16686)
                                   scrapé direct)
                                        └────────────┼──────────────┘
                                                     ▼
                                                  Grafana  (:3000)
```

| Outil | Rôle | Accès |
|---|---|---|
| **OpenTelemetry Collector** | Point d'entrée unique : reçoit l'OTLP des services et redistribue chaque signal vers son outil. Les services ne connaissent que lui, donc changer de backend ne touche pas au code. | interne (`otel-collector:4317/4318`) |
| **Prometheus** | Métriques : séries temporelles, alertes ([`prometheus/alerts.yml`](prometheus/alerts.yml)) | http://localhost:9090 |
| **Loki** | Logs de tous les services, avec `trace_id` et `span_id`, et rétention de 7 jours | via Grafana |
| **Jaeger** | Traces distribuées : le parcours d'une requête à travers les microservices | http://localhost:16686 |
| **Grafana** | Visualisation unifiée, avec navigation trace ↔ logs | http://localhost:3000 |

## Instrumentation des services : sans modifier le code métier

| Services | Méthode | Ce qui est capturé automatiquement |
|---|---|---|
| orders, payment, notification, dashboard-api, recommendation, ai-tryon (Python) | `opentelemetry-instrument uvicorn …` (paquets `opentelemetry-distro` et `opentelemetry-exporter-otlp`, instrumentations installées par `opentelemetry-bootstrap`) | requêtes FastAPI, appels `httpx` entre services, requêtes SQL (SQLAlchemy, asyncpg), envoi Kafka (aiokafka), logs Python avec `trace_id` |
| auth, catalog, stock (Java) | agent `opentelemetry-javaagent.jar` (v2.34.0) chargé par `JAVA_TOOL_OPTIONS` | Tomcat et Spring MVC, JDBC (PostgreSQL), MongoDB, Kafka, RestClient, métriques JVM (mémoire, GC, threads), logs Logback |

La configuration passe uniquement par des variables d'environnement (ancre `x-otel-env` du `docker-compose.yml`) : `OTEL_SERVICE_NAME`, `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318`, et des exporteurs OTLP pour les trois signaux.

**Propagation du contexte** : orders-service appelle catalog, stock et payment. L'en-tête W3C `traceparent` est ajouté automatiquement par l'instrumentation `httpx`, puis lu par l'agent Java ou par FastAPI de l'autre côté. Une commande apparaît ainsi comme **une seule trace** dans Jaeger, du panier jusqu'au paiement et à la notification.

## Grafana

Les sources de données sont provisionnées automatiquement ([`grafana/provisioning/datasources`](grafana/provisioning/datasources/prometheus.yml)) :

- **Prometheus**, **Loki** et **Jaeger** sont reliés entre eux :
  - Jaeger → Loki : sur un span, « Logs for this span » ouvre les logs de la même requête.
  - Loki → Jaeger : le champ `trace_id` d'un log ouvre la trace.

Tableaux de bord (dossier VESTIA) :

| Tableau de bord | Contenu |
|---|---|
| **VESTIA — Santé de la plateforme** | services en ligne, requêtes/s, latence p95, taux de 5xx, Kafka (retard des consommateurs, partitions sous-répliquées) |
| **VESTIA — Logs et traces** | requêtes et latence p95 par service (métriques OpenTelemetry), latence des appels entre services, volume de logs, erreurs et avertissements avec lien vers la trace, recherche de logs par service |

## Exemple d'investigation

1. Dans *Santé de la plateforme*, la latence p95 d'orders-service monte.
2. Dans *Logs et traces*, le panneau *Erreurs* montre « Catalog unreachable », avec un `trace_id`.
3. Un clic sur `trace_id` ouvre la trace dans Jaeger. On y voit `POST /api/v1/orders` → `GET catalog-service/api/v1/products/12`, en erreur après 5 s, puis le circuit breaker qui répond 503 immédiatement aux requêtes suivantes.

## Maîtrise des ressources

| Composant | Limite |
|---|---|
| Collector | 200 Mo (`memory_limiter` à 150 Mo : il refuse des données plutôt que de déborder) |
| Loki | 256 Mo, rétention 7 jours |
| Jaeger 2.20 | 256 Mo, 20 000 traces en mémoire (2.20 : dernière version qui sert l'API `/api/traces` utilisée par Grafana) |
| Prometheus | 300 Mo, rétention 15 jours |
| Grafana | 200 Mo |
| Services Java | 640 Mo par conteneur, heap plafonné à 224 Mo (`JDK_JAVA_OPTIONS`) : sans limite, chaque JVM avec l'agent réservait jusqu'à 1 Go et la VM Docker de 4 Go passait en swap |

Les traces des sondes de santé (`/health`, `/metrics`, `/actuator/*`) sont filtrées par le collector, et les services Python loguent en `INFO` (`LOG_LEVEL`). En production, Jaeger et Loki utiliseraient un stockage persistant et distribué (OpenSearch ou Cassandra pour Jaeger, S3 pour Loki).

## Métriques exposées directement

En plus de l'OTLP, les services exposent `/metrics` (FastAPI) et `/actuator/prometheus` (Spring), que Prometheus collecte par découverte DNS (y compris les réplicas du mode HA). Ces endpoints ne sont jamais routés par la gateway.
