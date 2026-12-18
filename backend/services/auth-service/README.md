# Auth service

Service Spring Boot qui émet des JWT pour les appels protégés des services
VESTIA.

## Connexion

Les connexions utilisent les comptes des tables `auth.users`, `auth.roles` et
`auth.user_roles` de PostgreSQL, configuré par `DATABASE_URL`. L’email vient de
`auth.users.email`; le mot de passe fourni est vérifié contre
`auth.users.password_hash` (BCrypt). Le compte ADMIN existant reste la source
de vérité. Un compte initial peut être créé au premier démarrage en fournissant
facultativement `ADMIN_EMAIL` et `ADMIN_PASSWORD`; ces variables ne sont pas
requises une fois le compte créé. La seule inscription publique est celle des
clients, qui reçoivent automatiquement le rôle `CUSTOMER`.

Pour réinitialiser volontairement le mot de passe d'un compte ADMIN existant,
configure temporairement `ADMIN_EMAIL`, `ADMIN_PASSWORD` et
`ADMIN_RESET_PASSWORD_ON_STARTUP=true`, puis redémarre le service Auth. Le
compte et ses rôles sont conservés; seul le hash BCrypt est remplacé. Retire
ensuite ces variables et remets le drapeau à `false` afin d'éviter une
réinitialisation à chaque redémarrage.

`POST /api/v1/auth/login` accepte `{"email":"...","password":"..."}` et
retourne un Bearer token signé en HS256, valable 15 minutes. Une erreur
d'identifiants renvoie `401` sans préciser quel champ est incorrect.
Au démarrage, Auth ajoute dans `auth.roles` les rôles RBAC manquants sans
modifier ceux qui existent déjà; les utilisateurs leur sont associés par
`auth.user_roles`. L'inscription publique n'est pas ouverte.
Un ADMIN authentifié peut consulter les rôles disponibles avec
`GET /api/v1/roles`, puis créer un compte et lui assigner un ou plusieurs de
ces rôles avec `POST /api/v1/users`, par exemple:

```json
{
  "email": "client@example.com",
  "password": "un-mot-de-passe-de-12-caracteres",
  "roles": ["CUSTOMER"]
}
```

Les clients peuvent aussi s'inscrire eux-mêmes avec
`POST /api/v1/auth/register` et le JSON `{"email":"...","password":"..."}`.
Cette route publique attribue toujours le rôle `CUSTOMER` et n'accepte aucun
rôle fourni par le client. Le mot de passe doit contenir de 12 à 72 caractères.
Le client se connecte ensuite avec
`POST /api/v1/auth/login` pour obtenir son JWT.

Le mot de passe est stocké uniquement sous forme de hash BCrypt. Les rôles
doivent déjà exister en base; la création d'utilisateur ne crée jamais de
nouveau rôle. Le modèle RBAC comprend `ADMIN`, `CATALOG_MANAGER`, `ANALYST`,
`LOGISTICS`, `SERVICE_ACCOUNT` et `CUSTOMER`.
`POST /api/v1/users` exige un JWT portant le rôle `ADMIN`; un token d'un autre
rôle renvoie `403`. Les mots de passe créés par l'admin doivent aussi compter
de 12 à 72 caractères.
La documentation interactive est disponible sur
`http://localhost:8080/swagger-ui/index.html` quand la stack Docker est lancée.

Pour changer son mot de passe, appelle
`POST /api/v1/auth/change-password` avec un Bearer token valide et le JSON
`{"currentPassword":"...","newPassword":"..."}`. Le nouveau mot de passe doit
contenir de 12 à 72 caractères; seul son hash BCrypt est écrit en base.

`JWT_SECRET` doit être une clé Base64 décodée d'au moins 32 octets. Génére-la
avec `openssl rand -base64 32`. Auth et catalogue doivent partager le même
`JWT_SECRET` et `JWT_ISSUER`. Hibernate est configuré avec `ddl-auto=none` :
le service utilise le schéma existant et ne crée ni ne modifie les tables.
La gateway valide chaque token via `GET /api/v1/auth/validate`, une route
réservée aux sous-requêtes internes; cette validation ne remplace pas le
contrôle des rôles effectué par les services métier.
