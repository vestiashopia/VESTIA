# Notification Service

Microservice de gestion des notifications pour la plateforme e-commerce **VESTIA**.  
Construit avec **Python / FastAPI** + **SQLAlchemy 2.0 async** + **PostgreSQL** (Neon).

---

## Role

Le Notification Service envoie des notifications aux clients :

- **Confirmation de commande** — email apres paiement reussi
- **Annulation** — email si commande annulee
- **Echec paiement** — email si paiement refuse
- **Expedition** — email quand la commande est expediee

Les autres services (Orders, Payment) appellent `POST /api/v1/notifications` pour declencher l'envoi.

---

## Structure du projet

```
notification-service/
├── app/
│   ├── main.py                          # Point d'entree FastAPI
│   ├── core/
│   │   ├── config.py                    # Configuration (Settings / .env)
│   │   └── database.py                  # Engine async SQLAlchemy + session
│   ├── models/
│   │   └── notification.py              # Modele Notification
│   ├── schemas/
│   │   └── notification.py              # Pydantic DTOs
│   ├── repositories/
│   │   └── notification_repository.py   # Acces DB
│   ├── services/
│   │   └── notification_service.py      # Logique metier + envoi email
│   ├── routers/
│   │   └── notifications.py             # Endpoints REST
│   ├── security/
│   │   └── jwt_bearer.py                # Validation JWT
│   └── exceptions/
│       └── business.py                  # Exceptions metier
├── alembic/
│   ├── env.py
│   └── script.py.mako
├── tests/
│   ├── conftest.py
│   ├── test_health.py
│   └── test_notification_endpoints.py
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

### Notifications

| Methode | Route                                 | Auth    | Description                   |
|---------|---------------------------------------|---------|-------------------------------|
| POST    | `/api/v1/notifications`               | Non (1) | Envoyer une notification      |
| GET     | `/api/v1/notifications`               | Oui     | Lister ses notifications      |
| GET     | `/api/v1/notifications/unread/count`  | Oui     | Nombre de non-lues            |
| PATCH   | `/api/v1/notifications/read`          | Oui     | Marquer comme lues            |

> (1) Appel service-to-service depuis Orders/Payment, pas de JWT requis.

---

## Types de notification

| Type               | Declencheur                    |
|--------------------|--------------------------------|
| `ORDER_CONFIRMED`  | Paiement reussi                |
| `ORDER_CANCELLED`  | Annulation par le client       |
| `PAYMENT_FAILED`   | Echec du paiement              |
| `ORDER_SHIPPED`    | Expedition de la commande      |

---

## Envoi d'email

- **Mode mock** (par defaut) : les emails sont logues dans la console, pas vraiment envoyes
- **Mode reel** : configurer `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD` dans `.env` pour envoyer via un serveur SMTP (Gmail, SendGrid, etc.)

---

## Base de donnees

- **Schema** : `notifications` (isole des autres services)
- **Table** : `notifications` (email, type, sujet, corps, lu/non-lu, envoye)

---

## Installation

### Setup local

```bash
cd backend/services/notification-service

python -m venv venv
source venv/bin/activate      # Linux/Mac
venv\Scripts\activate         # Windows

pip install -r requirements.txt

cp .env.example .env

uvicorn app.main:app --host 0.0.0.0 --port 8087 --reload
```

### Docker

```bash
docker build -t vestia-notification-service .
docker run -p 8087:8087 --env-file .env vestia-notification-service
```

---

## Tests

```bash
pytest tests/ -v
```

---

## Variables d'environnement

| Variable        | Description               | Exemple                                  |
|-----------------|---------------------------|------------------------------------------|
| `DATABASE_URL`  | URL PostgreSQL async      | `postgresql+asyncpg://user:pass@host/db` |
| `JWT_SECRET`    | Cle secrete JWT (Base64)  | `ZGV2X3NlY3JldF92ZXN0aWFf...`           |
| `JWT_ISSUER`    | Emetteur du token         | `vestia-auth`                            |
| `SMTP_HOST`     | Serveur SMTP              | `smtp.gmail.com`                         |
| `SMTP_PORT`     | Port SMTP                 | `587`                                    |
| `SMTP_USER`     | Utilisateur SMTP          | `vestia@gmail.com`                       |
| `SMTP_PASSWORD` | Mot de passe SMTP         | `app_password`                           |
| `SMTP_FROM`     | Adresse expediteur        | `noreply@vestia.com`                     |

---

## Swagger UI

Accessible en local : `http://localhost:8087/docs`
