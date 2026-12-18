# API : exposition, interopérabilité, authentification et droits

## 1. Exposition des données

Un **point d'entrée unique** : la gateway Nginx (`:8080`). Aucun service n'est joignable directement depuis l'extérieur (ils sont déclarés en `expose`, pas en `ports`).

| Préfixe | Service | Données exposées |
|---|---|---|
| `/api/v1/auth`, `/users`, `/roles` | auth (Spring) | comptes, connexion, rôles |
| `/api/v1/products` | catalog (Spring, MongoDB) | catalogue ; pagination `?page=&size=` (≤ 100) et total dans `X-Total-Count` |
| `/api/v1/inventory` | stock (Spring) | disponibilité, entrepôts |
| `/api/v1/cart`, `/orders`, `/staff/orders` | orders (FastAPI) | panier, commandes, file de préparation |
| `/api/v1/payments` | payment (FastAPI) | paiements, remboursements |
| `/api/v1/notifications` | notification (FastAPI) | notifications du client |
| `/api/v1/dashboard/*` | dashboard-api (FastAPI) | KPIs du Lakehouse (Gold) et rapports (Platinum), **lecture seule** |
| `/api/v1/events/clicks` | dashboard-api | ingestion des clics du navigateur vers Kafka |

Les opérations analytiques ne touchent **jamais** les bases transactionnelles : elles lisent le Lakehouse, alimenté par Kafka.

## 2. Interopérabilité

| Aspect | Choix |
|---|---|
| Style | REST, ressources nommées, verbes HTTP standard, codes de statut cohérents (201 création, 404, 409 conflit de stock, 503 dépendance indisponible) |
| Format | JSON UTF-8, dates ISO 8601 en UTC, montants en centimes entiers (`*_cents`), devise explicite |
| Versionnement | préfixe `/api/v1` : une `v2` peut coexister sans casser les clients |
| Description | **OpenAPI 3** généré à partir du code. FastAPI : `/docs` et `/openapi.json` de chaque service. Spring : `/swagger-ui` et `/v3/api-docs` (springdoc, via la gateway). |
| Langages | Java (Spring Boot) et Python (FastAPI) parlent le même contrat HTTP et JSON et la même enveloppe d'événements Kafka ([`../kafka`](../kafka/README.md)) |
| Évolution compatible | ajouts optionnels uniquement (exemple : la pagination du catalogue ne change pas la réponse sans paramètre, utilisée par le frontend) |

## 3. Authentification

```
navigateur ──login──► auth-service ──► JWT HS256 (15 min) { sub, roles[], iss=vestia-auth, exp }
navigateur ──Bearer JWT──► gateway ──auth_request /_auth──► auth-service /api/v1/auth/validate
                                │ 401 si invalide ou expiré
                                └──► service cible (revérifie le JWT : signature, iss, exp, rôles)
```

- **Double vérification** : la gateway rejette les jetons invalides avant tout routage, et chaque service revérifie la signature, l'émetteur et l'expiration (défense en profondeur : un service reste protégé même s'il est appelé depuis le réseau interne).
- Mots de passe hachés avec **bcrypt**. Jetons courts (15 min). Secret partagé `JWT_SECRET` fourni par l'environnement, jamais dans le code.
- **Rate limiting** à la gateway : 20 req/s par IP (rafale de 40 ; 4 sur l'essayage virtuel).
- **Routes internes** (`POST /inventory/reserve|release`, `POST /payments`, `POST /payments/{id}/refund`, `POST /notifications`) : **bloquées par la gateway** même avec un JWT valide. Seul orders-service les appelle, par le réseau Docker.

## 4. Droits (RBAC)

Rôles : `CUSTOMER`, `ADMIN`, `CATALOG_MANAGER`, `LOGISTICS`, `ANALYST`, `SERVICE_ACCOUNT`.

| Ressource | Public | CUSTOMER | CATALOG_MANAGER | LOGISTICS | ADMIN |
|---|---|---|---|---|---|
| Lire le catalogue et la disponibilité | ✅ | ✅ | ✅ | ✅ | ✅ |
| Créer, modifier ou désactiver un produit | | | ✅ | | ✅ |
| Modifier le stock, créer un entrepôt | | | | ✅ | ✅ |
| Panier, commander, annuler **ses** commandes | | ✅ | | | ✅ |
| **Ses** paiements, **ses** notifications | | ✅ (contrôle de propriété) | | | ✅ (tous) |
| File de préparation, expédier | | | | ✅ | ✅ |
| Dashboard : CA, paiements, Lakehouse, rapports Platinum | | | | | ✅ |
| Dashboard : logistique (volumes sans montants) | | | | ✅ | ✅ |
| Dashboard : catalogue (vues, conversion) | | | ✅ | | ✅ |
| Gérer les utilisateurs et les rôles | | | | | ✅ |

Le **contrôle de propriété** (`payment-service/app/security/ownership.py`, filtre par e-mail du JWT dans notifications et orders) garantit qu'un client ne voit que ses propres données, même s'il devine un identifiant.

Les règles sont testées : `data/dashboard-api/tests/test_dashboard_endpoints.py` vérifie la matrice rôle × route, et les tests de sécurité des services Spring et FastAPI vérifient les 401 et 403.
