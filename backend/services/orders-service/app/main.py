import os
import logging
import traceback

from prometheus_fastapi_instrumentator import Instrumentator
from fastapi import FastAPI, Request

from app.clients.breakers import circuits_snapshot
from app.events.kafka_producer import close_producer
from fastapi.responses import JSONResponse

from app.exceptions.business import OrdersServiceError
from app.routers import cart, orders, staff_orders

# INFO par défaut : en DEBUG, chaque requête SQL et appel HTTP partirait dans Loki
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())

app = FastAPI(
    title="VESTIA Orders Service",
    version="1.0.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)

# Métriques Prometheus (débit, latence par route, codes HTTP) sur /metrics,
# non routé par la gateway : lisible seulement depuis le réseau interne
Instrumentator().instrument(app).expose(app, include_in_schema=False)

app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(staff_orders.router)


@app.exception_handler(OrdersServiceError)
async def business_error_handler(request: Request, exc: OrdersServiceError):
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
    return {"status": "ok", "service": "orders-service", "circuits": circuits_snapshot()}
