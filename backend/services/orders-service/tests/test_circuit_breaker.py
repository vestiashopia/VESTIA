import httpx
import pytest

from app.clients import catalog_client as catalog_module
from app.clients.breakers import catalog_breaker
from app.core.circuit_breaker import CLOSED, HALF_OPEN, OPEN, CircuitBreaker
from app.exceptions.business import DependencyUnavailableError


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_opens_after_threshold_and_half_opens_after_timeout():
    clock = FakeClock()
    breaker = CircuitBreaker("test", failure_threshold=3, reset_timeout=30, clock=clock)
    for _ in range(2):
        breaker.record_failure()
    assert breaker.state == CLOSED and breaker.allow_request()

    breaker.record_failure()
    assert breaker.state == OPEN
    assert not breaker.allow_request()

    clock.now += 30
    assert breaker.state == HALF_OPEN
    assert breaker.allow_request()          # une requête d'essai
    assert not breaker.allow_request()      # pas deux en parallèle


def test_half_open_success_closes_and_failure_reopens():
    clock = FakeClock()
    breaker = CircuitBreaker("test", failure_threshold=1, reset_timeout=10, clock=clock)
    breaker.record_failure()
    clock.now += 10
    assert breaker.allow_request()
    breaker.record_failure()                # l'essai échoue : réouvert pour 10 s
    assert breaker.state == OPEN

    clock.now += 10
    assert breaker.allow_request()
    breaker.record_success()
    assert breaker.state == CLOSED and breaker.snapshot()["consecutive_failures"] == 0


@pytest.mark.asyncio
async def test_catalog_client_fails_fast_when_circuit_is_open(monkeypatch):
    calls = 0

    async def down(self, product_id):
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("catalog down")

    monkeypatch.setattr(catalog_module.CatalogClient, "_fetch", down)
    catalog_breaker.record_success()  # état initial propre
    client = catalog_module.CatalogClient()
    try:
        for _ in range(catalog_breaker.failure_threshold):
            with pytest.raises(DependencyUnavailableError):
                await client.get_product(1)
        assert catalog_breaker.state == OPEN
        assert calls == catalog_breaker.failure_threshold

        # Circuit ouvert : 503 immédiat, le catalogue n'est plus appelé
        with pytest.raises(DependencyUnavailableError):
            await client.get_product(1)
        assert calls == catalog_breaker.failure_threshold
    finally:
        catalog_breaker.record_success()


@pytest.mark.asyncio
async def test_health_exposes_circuit_states():
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/health")
    assert set(r.json()["circuits"]) == {"catalog", "stock", "payment"}
