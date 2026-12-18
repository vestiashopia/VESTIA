# Service Stock

Le service Stock utilise uniquement les tables `inventory.stock` et
`inventory.warehouses` déjà présentes dans `BaseSql`. Le stock est identifié
par le même `product_id` que les produits du front (1 à 8).

## API

- `GET /api/v1/inventory/products` — liste les stocks, accessible sans jeton.
- `GET /api/v1/inventory/products/{productId}` — lit le stock d'un produit,
  accessible sans jeton.
- `PUT /api/v1/inventory/products/{productId}` — crée ou modifie une quantité;
  rôle `ADMIN` ou `LOGISTICS`.
- `GET /api/v1/inventory/warehouses` — liste les entrepôts, accessible sans
  jeton.
- `POST /api/v1/inventory/warehouses` — ajoute un entrepôt; rôle `ADMIN` ou
  `LOGISTICS`.

### Modifier le stock d'un produit

```http
PUT /api/v1/inventory/products/1
Authorization: Bearer <token ADMIN ou LOGISTICS>
Content-Type: application/json

{
  "warehouseId": 1,
  "quantity": 12
}
```

Le corps de la réponse contient `productId`, `warehouseId` et `quantity`.
Le service ne gère pas les SKU, les réservations ou l'historique des mouvements.
Avant chaque modification, Stock vérifie auprès du Catalogue que le produit
existe. Les services gardent leurs propres bases; le lien est assuré par
`productId`, sans clé étrangère entre PostgreSQL et MongoDB.

## Données de démonstration

La migration Flyway ajoute un entrepôt principal et des quantités de
démonstration. La migration suivante retire les exemples dont l'identifiant ne
correspond pas à un produit du Catalogue actuel. Les migrations ne modifient
pas le schéma SQL.

Configure `STOCK_DATABASE_URL` dans `backend/.env` pour choisir une base
PostgreSQL dédiée. Sinon, Docker Compose utilise `DATABASE_URL`.

## Tests

Depuis `backend/`:

```sh
./services/stock-service/mvnw -f services/stock-service/pom.xml test
```
