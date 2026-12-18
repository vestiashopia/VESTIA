# Bases de données : modélisation, intégrité, performance

VESTIA utilise **deux familles de bases**, chacune choisie pour la nature de ses données :

| Données | Base | Pourquoi |
|---|---|---|
| Comptes, rôles, stock, commandes, paiements, notifications | **PostgreSQL** (Neon) | Données transactionnelles et liées entre elles, où une erreur coûte de l'argent : il faut des transactions ACID, des contraintes et des jointures. |
| Catalogue produits | **MongoDB** | Fiches au contenu variable (attributs, variantes, images), lues bien plus souvent qu'écrites, toujours lues en entier. |
| Historique analytique | **Lakehouse MinIO** (Parquet) | Volumes croissants, lus en colonnes par Spark : voir [`data/lakehouse/README.md`](../../../data/lakehouse/README.md). |

---

## 1. Base relationnelle (PostgreSQL)

### 1.1 Un schéma par microservice

```
neondb
├── auth           ← auth-service          (users, roles, user_roles)
├── inventory      ← stock-service         (warehouses, stock)
├── orders         ← orders-service        (customers, carts, cart_items, orders, order_items)
├── payments       ← payment-service       (payments, refunds)
└── notifications  ← notification-service  (notifications)
```

**Pourquoi des schémas séparés dans une même base** plutôt qu'une base par service :

- **Isolation de propriété** : chaque service est seul à écrire dans son schéma, avec sa propre table de versions de migration (`alembic_version` ou `flyway_schema_history` dans le schéma du service). Un service ne lit jamais les tables d'un autre ; il passe par son API. Le découpage en microservices est ainsi respecté au niveau des données.
- **Coût et exploitation** : une seule instance Neon à sauvegarder, surveiller et dimensionner, ce qui convient au volume du projet.
- **Évolution** : comme aucun schéma n'en référence un autre, n'importe lequel peut être déplacé vers sa propre base en changeant seulement le `DATABASE_URL` du service. C'est le chemin prévu si un service devient un goulot d'étranglement.

### 1.2 Modèle entité-association

```mermaid
erDiagram
    %% auth
    USERS ||--o{ USER_ROLES : "possède"
    ROLES ||--o{ USER_ROLES : "attribué à"
    USERS {
        int id PK
        text email UK
        text password_hash
        bool is_active
        timestamptz created_at
    }
    ROLES {
        int id PK
        text name UK
        text description
    }
    USER_ROLES {
        int user_id PK,FK
        int role_id PK,FK
    }

    %% inventory
    WAREHOUSES ||--o{ STOCK : "stocke"
    WAREHOUSES {
        int id PK
        text name
        int capacity_units "CHECK >= 0"
    }
    STOCK {
        int product_id PK "réf. catalogue"
        int warehouse_id FK
        int quantity "CHECK >= 0"
    }

    %% orders
    CUSTOMERS ||--o{ ORDERS : "passe"
    CARTS ||--o{ CART_ITEMS : "contient"
    ORDERS ||--|{ ORDER_ITEMS : "contient"
    CUSTOMERS {
        int id PK
        text name
        text email UK
    }
    CARTS {
        int id PK
        int customer_id
        text status
        timestamptz created_at
    }
    CART_ITEMS {
        int id PK
        int cart_id FK "ON DELETE CASCADE"
        int product_id
        text sku
        int quantity "CHECK > 0"
    }
    ORDERS {
        int id PK
        int customer_id FK
        text status
        int total_cents "CHECK >= 0"
        jsonb shipping_address
        timestamptz created_at
        timestamptz shipped_at
        text tracking_number
    }
    ORDER_ITEMS {
        int id PK
        int order_id FK
        int product_id
        int quantity "CHECK > 0"
        int unit_price_cents "CHECK >= 0"
        text product_name_snapshot
        text size_snapshot
        text color_snapshot
        int line_total_cents
    }

    %% payments
    PAYMENTS ||--o{ REFUNDS : "remboursé par"
    PAYMENTS {
        int id PK
        int order_id "réf. orders"
        bigint amount_cents "CHECK >= 0"
        text status
        text idempotency_key UK
        varchar customer_email
        timestamptz created_at
    }
    REFUNDS {
        int id PK
        int payment_id FK
        bigint amount_cents "CHECK > 0"
        varchar status
    }

    %% notifications
    NOTIFICATIONS {
        int id PK
        varchar customer_email
        varchar type
        int order_id "réf. orders"
        bool is_read
        bool sent
        timestamptz created_at
    }
```

### 1.3 Choix de modélisation

| Choix | Justification |
|---|---|
| **3ᵉ forme normale** dans chaque schéma (`users`/`roles` reliés par la table d'association `user_roles`, `orders`/`order_items`, `payments`/`refunds`) | Aucune information n'est stockée deux fois, donc aucune anomalie de mise à jour. Un rôle se renomme en un seul endroit. |
| **Dénormalisation volontaire** des lignes de commande : `product_name_snapshot`, `size_snapshot`, `color_snapshot`, `unit_price_cents`, `line_total_cents` | Une commande est un **document légal figé**. Si le prix ou le nom change plus tard dans le catalogue, la facture ne doit pas changer. On copie donc les valeurs au moment de l'achat. |
| **Montants en centimes entiers** (`*_cents INTEGER/BIGINT`) | Pas d'erreur d'arrondi des flottants : 0,1 + 0,2 ≠ 0,3. `BIGINT` pour les paiements, qui cumulent. |
| **`TIMESTAMPTZ`** partout | Dates absolues (UTC), sans ambiguïté au changement d'heure ni entre services. |
| **`shipping_address JSONB`** | Le format d'adresse varie selon le pays, on ne filtre jamais dessus, et c'est une copie figée comme les lignes de commande. |
| **Pas de clé étrangère entre services** (`stock.product_id` → MongoDB, `payments.order_id` → `orders`) | Une clé étrangère ne peut pas traverser deux bases ni deux propriétaires. La cohérence entre services est assurée par la **saga** d'orders-service (réserver le stock → payer → confirmer, avec compensation en cas d'échec) et par l'**idempotence** des paiements. |

### 1.4 Intégrité des données

| Mécanisme | Où | Ce qu'il empêche |
|---|---|---|
| `PRIMARY KEY` (séquence `SERIAL`) | toutes les tables | doublons, lignes impossibles à adresser |
| `FOREIGN KEY` | `user_roles`, `stock → warehouses`, `orders → customers`, `order_items → orders`, `cart_items → carts`, `refunds → payments` | lignes orphelines (ligne de commande sans commande, remboursement sans paiement) |
| `ON DELETE CASCADE` | `cart_items → carts` seulement | les lignes d'un panier supprimé disparaissent avec lui. Pas de cascade sur les commandes, qui ne se suppriment jamais. |
| `UNIQUE` | `users.email`, `roles.name`, `customers.email`, `payments.idempotency_key` | deux comptes pour un e-mail ; **deux paiements pour une même tentative** (rejeu réseau) |
| `CHECK` | `stock.quantity >= 0`, `quantity > 0`, montants `>= 0`, `refunds.amount_cents > 0` | **survente** : la base refuse un stock négatif même si deux réservations arrivent en même temps ; montants absurdes |
| `NOT NULL` | colonnes métier | données incomplètes |
| Transactions ACID | saga, réservation de stock | état partiel visible en cas de panne au milieu d'une opération |
| Migrations versionnées (Alembic, Flyway), **additives et idempotentes** (`IF NOT EXISTS`) | chaque service | dérive entre environnements ; perte de données lors d'une mise à jour |

### 1.5 Performance : index

Chaque index correspond à une requête réelle d'un repository. Il couvre le filtre (`WHERE`) **puis** le tri (`ORDER BY`), ce qui évite à PostgreSQL de trier en mémoire.

| Index (migration) | Requête servie | Médiane avant → après |
|---|---|---|
| `idx_orders_status_created (status, created_at)` — orders 0003 | file de préparation staff : `WHERE status = 'CONFIRMED' ORDER BY created_at LIMIT 50` | **17,41 ms → 0,29 ms (×59)** |
| `idx_carts_active_customer (customer_id) WHERE status = 'ACTIVE'` (partiel) — orders 0003 | panier actif d'un client | 0,146 → 0,066 ms (×2,2) |
| `idx_orders_customer_created (customer_id, created_at DESC)` — orders 0003 | historique des commandes d'un client | 0,174 → 0,130 ms (×1,3) |
| `idx_payments_order_created (order_id, created_at DESC)` — payments 0004 | dernier paiement d'une commande (`LIMIT 1`) | 0,138 → 0,068 ms (×2,0) |
| `idx_payments_email_created (customer_email, created_at DESC)` — payments 0004 | paiements d'un client | 0,213 → 0,100 ms (×2,1) |
| `idx_notifications_email_created (customer_email, created_at DESC)` — notifications 0003 | liste des notifications | 0,205 → 0,107 ms (×1,9) |
| `idx_notifications_unread (customer_email) WHERE is_read = false` (partiel) + `COUNT(*)` en SQL | badge « non lues » | 0,166 → 0,113 ms (×1,5), lecture d'index seul (index-only scan) |

Les mesures ont été faites sur 1 million de lignes par table. La méthode et les plans d'exécution complets sont dans [`benchmarks/README.md`](../../../benchmarks/README.md).

**Contrepartie** : les index occupent 307 Mo avant, 525 Mo après, sur 4,2 millions de lignes. Les nouveaux index composés **rendent redondants** `idx_orders_customer_id`, `idx_orders_status`, `idx_payments_order_id`, `idx_payments_customer_email` et `ix_notifications_notifications_customer_email`. Le dump Neon (`BaseSql`) contient en plus des doublons d'origine (`orders_customer_id_idx`, `order_items_order_id_idx`, `payments_order_id_idx`). Une fois les nouveaux index validés en production, on peut les supprimer (`DROP INDEX CONCURRENTLY`) pour récupérer l'espace et alléger les écritures. Ils sont conservés pour l'instant, parce que la règle du projet impose des migrations additives.

**Création sans interruption** : les migrations utilisent `CREATE INDEX CONCURRENTLY`. PostgreSQL construit l'index sans bloquer les écritures, et les commandes continuent d'être acceptées pendant la migration.

---

## 2. Base NoSQL (MongoDB) : le catalogue

### 2.1 Pourquoi MongoDB pour le catalogue

| Nature de la donnée / usage | Conséquence en relationnel | En document MongoDB |
|---|---|---|
| **Attributs variables** selon la catégorie (une robe a une matière et une longueur, une chaussure une pointure et un type de semelle…) | Une table d'attributs clé-valeur (EAV) ou des dizaines de colonnes souvent vides | Un sous-document `attributs` libre par produit |
| **Agrégat naturel** : produit, variantes (taille × couleur × SKU) et images ordonnées | 3 tables et 2 jointures à chaque affichage | **1 document = 1 fiche**, lu en une seule opération |
| **Lecture massive, écriture rare** : la vitrine lit le catalogue à chaque visite, le staff le modifie quelques fois par jour | | Lecture d'un document sans jointure ; réplication et répartition des lectures simples à mettre en place |
| **Schéma qui évolue** (nouveaux attributs, badges, contenus marketing) | Une migration `ALTER TABLE` par changement | Champ ajouté sans migration, les anciens documents restent valides |
| **Pas de transaction entre plusieurs produits** | | Une écriture sur un seul document est déjà atomique dans MongoDB |

Les données qui **demandent** des transactions et des contraintes (stock, commandes, paiements) restent en PostgreSQL. Le stock, en particulier, n'est **pas** dans le document produit : la contrainte `CHECK (quantity >= 0)` et les décréments atomiques empêchent la survente, ce qu'un champ de document mis à jour par plusieurs services ne garantirait pas.

### 2.2 Document type (`products`)

```json
{
  "id_produit": 12, "slug": "robe-satin", "nom": "Robe satin", "categorie": "robes",
  "marque": "VESTIA", "prix_centimes": 12900, "devise": "EUR", "statut": "actif",
  "attributs": { "matiere": "Satin", "taille": "M", "couleur": "noir" },
  "images":    [ { "url": "/produits-photos/12.jpg", "ordre": 0 } ],
  "variantes": [ { "sku": "RS-12-M-NOIR", "taille": "M", "couleur": "noir" } ]
}
```

### 2.3 Intégrité et index

| Index | Rôle |
|---|---|
| `id_produit` **unique** | identifiant métier référencé par les autres services (stock, lignes de commande) ; empêche deux produits avec le même identifiant |
| `slug` **unique** | URL de la fiche sans collision |
| `produits_statut_categorie_idx {statut, categorie}` | filtrage de la vitrine par catégorie |
| `produits_statut_id_idx {statut, id_produit}` (**nouveau**) | pagination `GET /api/v1/products?page=&size=` : seuls les documents de la page sont chargés (page 200 : 24 documents lus au lieu de 5 339). |

La **pagination** est l'optimisation décisive : 5,8 s et 126 Mo pour la liste complète de 200 000 produits, contre 3 ms et 17 Ko pour une page. La validation des données est faite par l'API (Bean Validation sur `ProductRequest`), et seuls les rôles `ADMIN` et `CATALOG_MANAGER` peuvent écrire. Les mesures avant et après l'index et la pagination sont dans [`benchmarks/README.md`](../../../benchmarks/README.md).
