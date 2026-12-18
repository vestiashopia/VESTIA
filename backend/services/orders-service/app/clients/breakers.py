"""Un disjoncteur par service appelé (partagé par toutes les requêtes du processus)."""

from app.core.circuit_breaker import CircuitBreaker
from app.core.config import settings


def _breaker(name: str) -> CircuitBreaker:
    return CircuitBreaker(name, settings.CIRCUIT_FAILURE_THRESHOLD, settings.CIRCUIT_RESET_SECONDS)


catalog_breaker = _breaker("catalog")
stock_breaker = _breaker("stock")
payment_breaker = _breaker("payment")


def circuits_snapshot() -> dict:
    return {b.name: b.snapshot() for b in (catalog_breaker, stock_breaker, payment_breaker)}
