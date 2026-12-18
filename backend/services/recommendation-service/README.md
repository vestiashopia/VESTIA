# Recommandations

La fiche produit appelle `GET /api/v1/recommendations/{product_id}?limit=4` via la gateway. La réponse reprend le format des produits du catalogue. La limite acceptée va de 1 à 20.

Le service interroge le catalogue à chaque requête. Il retient les autres articles actifs dans la même devise, puis privilégie la même catégorie, la même marque et enfin le prix le plus proche. Un identifiant inconnu renvoie 404 et un catalogue indisponible renvoie 503.

Le service démarre avec la gateway (`docker compose up -d --build api-gateway`). En développement hors Docker, définir `CATALOG_SERVICE_URL` avec l’adresse du catalogue. La route interne `GET /health` vérifie le processus.
