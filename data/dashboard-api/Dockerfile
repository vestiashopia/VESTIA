FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Installe l'instrumentation OpenTelemetry de chaque bibliothèque présente
# (FastAPI, httpx, SQLAlchemy, asyncpg, aiokafka, logging…)
RUN opentelemetry-bootstrap -a install

COPY app/ ./app/

EXPOSE 8090

CMD ["opentelemetry-instrument", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8090"]
