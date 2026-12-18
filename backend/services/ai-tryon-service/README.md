# Essayage virtuel

Depuis la racine du projet, ajouter `GEMINI_API_KEY` au fichier `.env`, puis lancer `docker compose up -d --build api-gateway`. Le modèle par défaut est `gemini-2.5-flash-image` et peut être changé avec `GEMINI_IMAGE_MODEL`.

Le front appelle `POST /api/v1/tryon` avec le JWT de la session et deux fichiers multipart, `photo` et `garment`. Chaque image peut peser jusqu’à 5 Mio (JPEG, PNG ou WebP). Après accord de la personne, les deux images sont transmises à Gemini. La réponse contient directement les octets de l’image générée et son type MIME. Le service ne conserve pas de copie.

La route interne `GET /health` permet de vérifier que le processus répond.
