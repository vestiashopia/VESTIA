# PostgreSQL

Les services Auth, Orders, Payments et Stock utiliseront PostgreSQL/Neon,
avec un schéma distinct par service. Conserver l'URL de connexion dans
`backend/.env` sous `DATABASE_URL`; ce fichier est ignoré par Git. La gateway
n'accède pas directement aux bases.

Ne pas supprimer ni remplacer les schémas ou tables existants. Les changements
nécessaires au backend doivent être effectués par des migrations additives.

Le catalogue utilise MongoDB et possède sa collection `products`. En local,
MongoDB est accessible sur le port `27017`; la collection est créée à la
première insertion. Les autres services référencent `id_produit` sans clé
étrangère vers MongoDB.
