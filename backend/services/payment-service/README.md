# Payment Service

Microservice de gestion des paiements pour la plateforme e-commerce **VESTIA**.  
Construit avec **Python / FastAPI** + **SQLAlchemy 2.0 async** + **PostgreSQL** (Neon).

---

## Role dans la Saga

Le Payment Service est appele par l'**Orders Service** lors de la creation d'une commande :

```
Orders Service ──POST /api/v1/payments──> Payment Service
                                              │
                                    Enregistre le paiement
                                    Contacte le provider (mock)
                                              │
                                    Retourne {status, provider_ref}
```

- **Paiement reussi** : `status = SUCCEEDED` → Orders confirme la commande
- **Paiement echoue** : `status = FAILED` → Orders libere le stock (compensation Saga)
- **Remboursement** : quand le client annule → Orders demande un refund

---

## Structure du projet

```
payment-service/
├── app/
│   ├── main.py                  # Point d'entree FastAPI
│   ├── core/
│   │   ├── config.py            # Configuration (Settings / .env)
│   │   └── database.py          # Engine async SQLAlchemy + session
│   ├── models/
│   │   ├── payment.py           # Modele Payment
│   │   └── refund.py            # Modele Refund
│   ├── schemas/
│   │   └── payment.py           # Pydantic DTOs
│   ├── repositories/
│   │   └── payment_repository.py # Acces DB Payment / Refund
│   ├── services/
│   │   └── payment_service.py   # Logique metier paiement + remboursement
│   ├── routers/
│   │   └── payments.py          # Endpoints REST
│   ├── security/
│   │   └── jwt_bearer.py        # Validation JWT (compatible auth-service)
│   └── exceptions/
│       └── business.py          # Exceptions metier
├── alembic/
│   ├── env.py                   # Configuration Alembic (async, schema payments)
│   └── script.py.mako           # Template de migration
├── tests/
│   ├── conftest.py              # Fixtures pytest
│   ├── test_health.py           # Test endpoint /health
│   └── test_payment_endpoints.py # Tests authentification
├── alembic.ini
├── Dockerfile
├── requirements.txt
├── .env.example
└── README.md
```

---

## Endpoints

### Health

| Methode | Route     | Auth | Description             |
|---------|-----------|------|-------------------------|
| GET     | `/health` | Non  | Verification du service |

### Payments

| Methode | Route                              | Auth    | Description                   |
|---------|------------------------------------|---------|-------------------------------|
| POST    | `/api/v1/payments`                 | Non (1) | Traiter un paiement           |
| GET     | `/api/v1/payments`                 | Oui     | Lister ses paiements          |
| GET     | `/api/v1/payments/{id}`            | Oui     | Detail d'un paiement          |
| GET     | `/api/v1/payments/order/{order_id}`| Oui     | Paiement par commande         |
| POST    | `/api/v1/payments/{id}/refund`     | Oui     | Rembourser un paiement        |

> (1) Appel service-to-service depuis Orders Service, pas de JWT requis.

---

## Authentification JWT

Compatible avec le **auth-service** (Spring Boot) :

- **Algorithme** : HS256
- **Secret** : encode en Base64
- **Issuer** : `vestia-auth`
- **Roles** : `ADMIN`, `CUSTOMER`, etc.

---

## Base de donnees

- **PostgreSQL** (Neon cloud) avec driver **asyncpg**
- **Schema** : `payments` (isole des autres services)
- **Migrations** : Alembic (async)

### Tables

| Table      | Description                                     |
|------------|-------------------------------------------------|
| `payments` | Paiements (order_id, montant, statut, provider) |
| `refunds`  | Remboursements lies a un paiement               |

### Statuts de paiement

| Statut      | Description                        |
|-------------|------------------------------------|
| `PENDING`   | Paiement en cours de traitement    |
| `SUCCEEDED` | Paiement reussi                    |
| `FAILED`    | Paiement echoue                    |
| `REFUNDED`  | Paiement rembourse                 |

### Prix

Tous les montants sont en **centimes** (entiers). Exemple : `12900` = 129,00 EUR.

---

## Installation

### Setup local

```bash
cd backend/services/payment-service

python -m venv venv
source venv/bin/activate      # Linux/Mac
venv\Scripts\activate         # Windows

pip install -r requirements.txt

cp .env.example .env
# Modifier .env avec vos credentials

uvicorn app.main:app --host 0.0.0.0 --port 8085 --reload
```

### Docker

```bash
docker build -t vestia-payment-service .
docker run -p 8085:8085 --env-file .env vestia-payment-service
```

### Migrations Alembic

```bash
alembic revision --autogenerate -m "description"
alembic upgrade head
```

---

## Tests

```bash
pytest tests/ -v
```

---

## Variables d'environnement

| Variable             | Description               | Exemple                                  |
|----------------------|---------------------------|------------------------------------------|
| `DATABASE_URL`       | URL PostgreSQL async      | `postgresql+asyncpg://user:pass@host/db` |
| `JWT_SECRET`         | Cle secrete JWT (Base64)  | `ZGV2X3NlY3JldF92ZXN0aWFf...`           |
| `JWT_ALGORITHM`      | Algorithme JWT            | `HS256`                                  |
| `JWT_ISSUER`         | Emetteur du token         | `vestia-auth`                            |
| `ORDERS_SERVICE_URL` | URL du Orders Service     | `http://orders-service:8084`             |

---

## Swagger UI

Accessible en local : `http://localhost:8085/docs`

Via le gateway : `http://localhost/payment-service/docs`
