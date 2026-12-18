# API Gateway

`nginx.conf` expose une entrée publique unique, limite les uploads à 10 Mo et
route les chemins `/api/v1/` vers les services internes. Les upstreams sont
résolus par le DNS Docker à la requête, ce qui permet de démarrer la gateway
avant les services métier. Les appels API protégés sont validés par le service
Auth avec `auth_request`; un jeton manquant, invalide ou expiré renvoie `401`
avant le transfert au service métier.

La route `GET /health` vérifie que Nginx répond. Les services restent
responsables de l'autorisation par rôle et doivent également valider le JWT.
Seuls `POST /api/v1/auth/login` et les lectures `GET /api/v1/products` sont
accessibles sans jeton. L'endpoint technique
`GET /api/v1/auth/validate` n'est accessible qu'à la sous-requête interne de
la gateway.
