FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Installe l'instrumentation OpenTelemetry de chaque bibliothèque présente
# (FastAPI, httpx, SQLAlchemy, asyncpg, aiokafka, logging…)
RUN opentelemetry-bootstrap -a install

COPY . .

EXPOSE 8087

# Applique les migrations Alembic puis démarre l'API
# RUN_MIGRATIONS=false : les migrations sont jouées une seule fois par un conteneur dédié
# (docker-compose.ha.yml), jamais en parallèle par plusieurs réplicas
CMD ["sh", "-c", "if [ \"${RUN_MIGRATIONS:-true}\" = true ]; then alembic upgrade head || exit 1; fi; exec opentelemetry-instrument uvicorn app.main:app --host 0.0.0.0 --port 8087"]
