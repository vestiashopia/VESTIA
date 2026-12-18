# Catalog service

Service Spring Boot qui possède les fiches produits, images et variantes.
Les quantités de stock appartiennent au service Stock et ne sont pas stockées
ici.

## API

- `GET /api/v1/products` — liste les produits actifs.
- `GET /api/v1/products/{id}` — lit un produit actif par `id_produit`.
- `POST /api/v1/products` — crée un produit; `id_produit` est fourni dans
  le corps.
- `PUT /api/v1/products/{id}` — modifie un produit.
- `DELETE /api/v1/products/{id}` — désactive un produit sans l'effacer.
- `GET /actuator/health` — service health.

Les lectures sont publiques, y compris pour les clients non connectés. La
création, la modification et la désactivation exigent un JWT valide avec le
rôle `ADMIN` ou `CATALOG_MANAGER`, émis par le service Auth. Les autres rôles,
y compris `CUSTOMER`, n'autorisent pas la gestion du catalogue.

## Données MongoDB

La collection `products` utilise les champs `id_produit`, `nom`, `categorie`,
`prix_centimes`, `statut`, `attributs`, `images` et `variantes`. MongoDB crée
la base, la collection et les index à la première insertion. Les images et
variantes sont intégrées au document produit; aucune collection supplémentaire
n'est utilisée.

Un jeu de trois produits de démonstration est disponible dans
[`data/products.json`](./data/products.json). Pour l'importer avec MongoDB
Compass, ouvre la collection `vestia_catalog.products`, choisis **ADD DATA** >
**Import JSON or CSV**, puis sélectionne ce fichier. Le fichier contient des
variantes de démonstration en taille M; elles ne représentent pas un stock réel.

## Démarrage

Depuis `backend/`:

```sh
docker compose up --build -d
```

Configure d'abord `ADMIN_USERNAME`, `ADMIN_PASSWORD` et `JWT_SECRET` dans
`backend/.env`; génère `JWT_SECRET` avec `openssl rand -base64 32`.
Par défaut, le conteneur utilise MongoDB local sur le Mac:
`mongodb://host.docker.internal:27017/vestia_catalog`. Configure `MONGODB_URI`
dans `.env` si nécessaire. L'API est disponible via la gateway à
`http://localhost:8080/api/v1/products`.

Pour se connecter et créer un produit, appelle
`POST http://localhost:8080/api/v1/auth/login` avec les identifiants ADMIN,
puis envoie `Authorization: Bearer <access_token>` à `POST /api/v1/products`.
Les tokens expirent après 15 minutes.
