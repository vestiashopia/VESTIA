import os
import logging
import traceback

from prometheus_fastapi_instrumentator import Instrumentator
from fastapi import FastAPI, Request

from app.events.kafka_producer import close_producer
from fastapi.responses import JSONResponse

from app.exceptions.business import NotificationServiceError
from app.routers import notifications

# INFO par défaut : en DEBUG, chaque requête SQL et appel HTTP partirait dans Loki
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())

app = FastAPI(
    title="VESTIA Notification Service",
    version="1.0.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)

# Métriques Prometheus (débit, latence par route, codes HTTP) sur /metrics,
# non routé par la gateway : lisible seulement depuis le réseau interne
Instrumentator().instrument(app).expose(app, include_in_schema=False)

app.include_router(notifications.router)


@app.exception_handler(NotificationServiceError)
async def business_error_handler(request: Request, exc: NotificationServiceError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.exception_handler(Exception)
async def generic_error_handler(request: Request, exc: Exception):
    logging.error(f"Unhandled error: {exc}\n{traceback.format_exc()}")
    return JSONResponse(status_code=500, content={"detail": str(exc)})


@app.on_event("shutdown")
async def shutdown_kafka() -> None:
    await close_producer()


@app.get("/health")
async def health():
    return {"status": "ok", "service": "notification-service"}
