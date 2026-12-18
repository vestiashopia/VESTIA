# Backend VESTIA

Monorepo backend organisé en services Spring Boot derrière une gateway Nginx.
Le catalogue utilise MongoDB. Auth émet des JWT pour les comptes et rôles
stockés dans PostgreSQL.

## Démarrage local

Depuis ce dossier:

```sh
docker compose up --build -d
```

Avant le démarrage, configure `DATABASE_URL` et `JWT_SECRET` dans
`backend/.env`. Génère la clé de signature avec `openssl rand -base64 32`.
La même clé est utilisée par Auth pour signer les JWT et par le catalogue pour
les vérifier; ne la mets jamais dans Git. Les identifiants de connexion sont
lus depuis PostgreSQL et ne sont pas requis dans `.env`.
Pour une réinitialisation volontaire du mot de passe ADMIN, configure
temporairement `ADMIN_EMAIL`, `ADMIN_PASSWORD` et
`ADMIN_RESET_PASSWORD_ON_STARTUP=true`, puis redémarre Auth. Retire ensuite ces
variables et remets le drapeau à `false`; autrement le mot de passe sera
réinitialisé à chaque redémarrage.

La gateway répond sur `http://localhost:8080/health`; les produits sont
disponibles publiquement via `http://localhost:8080/api/v1/products` et les
quantités de stock par identifiant produit via
`http://localhost:8080/api/v1/inventory/products/{productId}`. Le client n'a
besoin d'un compte que pour les opérations
qui le nécessitent. Les autres routes API
exigent un JWT valide, vérifié par la gateway puis par le service métier. Pour obtenir un jeton, envoie
`POST http://localhost:8080/api/v1/auth/login` avec
`{"email":"<email dans auth.users>","password":"<mot de passe>"}`. Le token
retourné est un Bearer token valable 15 minutes. Les rôles connus sont
`ADMIN`, `CATALOG_MANAGER`, `ANALYST`, `LOGISTICS`, `SERVICE_ACCOUNT` et
`CUSTOMER`; seuls `ADMIN` et `CATALOG_MANAGER` peuvent gérer le catalogue.
`ADMIN` et `LOGISTICS` peuvent gérer les entrepôts et ajuster le stock. Le stock
est suivi par `product_id`, `warehouse_id` et `quantity` dans le schéma
PostgreSQL `inventory`, conformément à `BaseSql`.
La documentation interactive de l'API Auth est disponible sur
`http://localhost:8080/swagger-ui/index.html`.
Le catalogue se connecte par défaut à MongoDB local sur le Mac via
`host.docker.internal:27017`. Tu peux remplacer `MONGODB_URI` dans `.env`.
Ne mets jamais d’identifiants dans le code ou dans Git.

Les produits sont stockés dans l’unique collection MongoDB `products`.
MongoDB la crée à la première insertion. Les quantités de stock appartiendront
au service Stock.

Les routes `/api/v1/...` sont déclarées dans `gateway/nginx.conf`. Auth,
catalogue et stock sont démarrés dans Docker Compose. Stock ajoute des données
de démonstration pour les identifiants 1 à 8 du front via sa migration Flyway.
Stock utilise
`STOCK_DATABASE_URL` lorsqu'elle est définie; sinon il réutilise
`DATABASE_URL`. Il est recommandé de configurer une base PostgreSQL dédiée
avec `STOCK_DATABASE_URL`.
Le service de commandes n'est pas encore implémenté dans ce dépôt. Il devra
réserver la création de commandes au rôle `CUSTOMER` et vérifier que chaque
lecture de commande appartient au client authentifié.
Un ADMIN crée les comptes internes avec `POST /api/v1/users` et leur assigne
un ou plusieurs rôles existants, listés par `GET /api/v1/roles`. Les clients
peuvent s'inscrire avec `POST /api/v1/auth/register`; cette route attribue
automatiquement `CUSTOMER`.

Pour tester le service catalogue sans se connecter à MongoDB:

```sh
./services/catalog-service/mvnw -f services/catalog-service/pom.xml test
```