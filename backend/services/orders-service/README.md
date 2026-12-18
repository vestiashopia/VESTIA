# Orders Service

Microservice de gestion des commandes pour la plateforme e-commerce **VESTIA**.  
Construit avec **Python / FastAPI** + **SQLAlchemy 2.0 async** + **PostgreSQL** (Neon).

---

## Architecture

Ce service est l'**orchestrateur du pattern Saga** :

```
Client  ──>  API Gateway (nginx :80)
                 │
       ┌─────────┼──────────┬──────────────┐
       v         v          v              v
  Auth-Service  Catalog   Orders-Service  Payment
  (Spring Boot) (Spring)  (FastAPI :8084) (FastAPI)
       │                    │
       │   JWT validation   │── Cart management
       └────────────────────│── Order creation (Saga)
                            │── Stock check / release
                            └── Payment orchestration
```

### Flux Saga (creation de commande)

1. **Panier** : le client ajoute des articles (stock verifie via Stock Service)
2. **Creation** : le panier est converti en commande (`PENDING_PAYMENT`)
3. **Reservation stock** : appel au Stock Service pour reserver les articles
4. **Paiement** : appel au Payment Service
5. **Confirmation** : statut `CONFIRMED` si paiement reussi
6. **Compensation** : si echec paiement -> liberation du stock -> `PAYMENT_FAILED`

### Annulation

- Le client peut annuler une commande `CONFIRMED` ou `PENDING_PAYMENT`
- Le stock est automatiquement libere via le Stock Service
- Statut final : `CANCELLED`

---

## Structure du projet

```
orders-service/
├── app/
│   ├── main.py                  # Point d'entree FastAPI
│   ├── core/
│   │   ├── config.py            # Configuration (Settings / .env)
│   │   └── database.py          # Engine async SQLAlchemy + session
│   ├── models/
│   │   ├── customer.py          # Modele Customer
│   │   ├── cart.py              # Modele Cart
│   │   ├── cart_item.py         # Modele CartItem
│   │   ├── order.py             # Modele Order
│   │   └── order_item.py        # Modele OrderItem
│   ├── schemas/
│   │   ├── cart.py              # Pydantic DTOs (Cart)
│   │   └── order.py             # Pydantic DTOs (Order)
│   ├── repositories/
│   │   ├── cart_repository.py   # Acces DB Cart / CartItem
│   │   └── order_repository.py  # Acces DB Order / OrderItem
│   ├── services/
│   │   ├── cart_service.py      # Logique metier panier
│   │   └── order_service.py     # Logique metier commande + Saga
│   ├── clients/
│   │   ├── catalog_client.py    # Appel HTTP vers Catalog Service
│   │   ├── stock_client.py      # Appel HTTP vers Stock Service
│   │   └── payment_client.py    # Appel HTTP vers Payment Service
│   ├── security/
│   │   └── jwt_bearer.py        # Validation JWT (compatible auth-service)
│   └── exceptions/
│       └── business.py          # Exceptions metier (HTTP mappees)
├── alembic/
│   ├── env.py                   # Configuration Alembic (async, schema orders)
│   └── script.py.mako           # Template de migration
├── tests/
│   ├── conftest.py              # Fixtures pytest (token, client HTTP)
│   ├── test_health.py           # Test endpoint /health
│   └── test_cart_endpoints.py   # Tests authentification cart
├── alembic.ini                  # Config Alembic
├── Dockerfile                   # Image Docker pour deploiement
├── requirements.txt             # Dependances Python
├── .env.example                 # Variables d'environnement (template)
└── README.md
```

---

## Endpoints

### Health

| Methode | Route     | Auth | Description             |
|---------|-----------|------|-------------------------|
| GET     | `/health` | Non  | Verification du service |

### Cart (panier)

| Methode | Route                     | Auth | Description                    |
|---------|---------------------------|------|--------------------------------|
| GET     | `/api/v1/cart`            | Oui  | Recuperer le panier actif      |
| POST    | `/api/v1/cart/items`      | Oui  | Ajouter un article au panier   |
| PATCH   | `/api/v1/cart/items/{id}` | Oui  | Modifier la quantite           |
| DELETE  | `/api/v1/cart/items/{id}` | Oui  | Supprimer un article du panier |

### Orders (commandes)

| Methode | Route                        | Auth | Description          |
|---------|------------------------------|------|----------------------|
| POST    | `/api/v1/orders`             | Oui  | Creer une commande   |
| GET     | `/api/v1/orders`             | Oui  | Lister ses commandes |
| GET     | `/api/v1/orders/{id}`        | Oui  | Detail d'une commande|
| POST    | `/api/v1/orders/{id}/cancel` | Oui  | Annuler une commande |

---

## Authentification JWT

Compatible avec le **auth-service** (Spring Boot) :

- **Algorithme** : HS256
- **Secret** : encode en Base64 (partage entre tous les services)
- **Issuer** : `vestia-auth`
- **Subject (`sub`)** : email du client
- **Roles** : `ADMIN`, `CATALOG_MANAGER`, `ANALYST`, `LOGISTICS`, `SERVICE_ACCOUNT`, `CUSTOMER`

Le service resout automatiquement l'email du token vers un `customer_id` interne (auto-creation du customer si necessaire).

---

## Communication inter-services

| Service cible   | Base URL par defaut            | Utilisation                         |
|-----------------|--------------------------------|-------------------------------------|
| Catalog Service | `http://catalog-service:8082`  | Recuperer les details produit       |
| Stock Service   | `http://stock-service:8083`    | Verifier / reserver / liberer stock |
| Payment Service | `http://payment-service:8085`  | Traiter le paiement                 |

**Mode mock** : si un service externe n'est pas joignable (`ConnectError`), le client retourne une reponse mock pour permettre le developpement independant.

---

## Base de donnees

- **PostgreSQL** (Neon cloud) avec driver **asyncpg**
- **Schema** : `orders` (isole des autres services)
- **Migrations** : Alembic (async)

### Tables

| Table          | Description                           |
|----------------|---------------------------------------|
| `customers`    | Clients (auto-crees depuis le JWT)    |
| `carts`        | Paniers (un actif par client)         |
| `cart_items`   | Articles dans le panier               |
| `orders`       | Commandes avec statut                 |
| `order_items`  | Articles de la commande               |

### Prix

Tous les prix sont stockes en **centimes** (entiers). Exemple : `12900` = 129,00 EUR.

---

## Installation

### Prerequis

- Python 3.11+
- PostgreSQL (ou Neon)

### Setup local

```bash
cd backend/services/orders-service

# Environnement virtuel
python -m venv venv
source venv/bin/activate      # Linux/Mac
venv\Scripts\activate         # Windows

# Dependances
pip install -r requirements.txt

# Configuration
cp .env.example .env
# Modifier .env avec vos credentials

# Lancer le service
uvicorn app.main:app --host 0.0.0.0 --port 8084 --reload
```

### Docker

```bash
docker build -t vestia-orders-service .
docker run -p 8084:8084 --env-file .env vestia-orders-service
```

### Migrations Alembic

```bash
# Generer une migration
alembic revision --autogenerate -m "description"

# Appliquer les migrations
alembic upgrade head
```

---

## Tests

```bash
pytest tests/ -v
```

---

## Variables d'environnement

| Variable              | Description                  | Exemple                                  |
|-----------------------|------------------------------|------------------------------------------|
| `DATABASE_URL`        | URL PostgreSQL async         | `postgresql+asyncpg://user:pass@host/db` |
| `JWT_SECRET`          | Cle secrete JWT (Base64)     | `ZGV2X3NlY3JldF92ZXN0aWFf...`           |
| `JWT_ALGORITHM`       | Algorithme JWT               | `HS256`                                  |
| `JWT_ISSUER`          | Emetteur du token            | `vestia-auth`                            |
| `CATALOG_SERVICE_URL` | URL du Catalog Service       | `http://catalog-service:8082`            |
| `STOCK_SERVICE_URL`   | URL du Stock Service         | `http://stock-service:8083`              |
| `PAYMENT_SERVICE_URL` | URL du Payment Service       | `http://payment-service:8085`            |

---

## Swagger UI

Accessible en local : `http://localhost:8084/docs`

Via le gateway : `http://localhost/orders-service/docs`
