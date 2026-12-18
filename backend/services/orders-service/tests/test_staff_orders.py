"""Préparation des commandes par l'équipe : droits d'accès et passage CONFIRMED → SHIPPED."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import get_db
from app.exceptions.business import OrderShippingError
from app.main import app
from app.security.jwt_bearer import get_current_user
from app.services import order_service as order_service_module
from app.services.order_service import OrderService


def as_user(*roles):
    async def fake_user():
        return {"sub": "staff@vestia.local", "roles": list(roles), "customer_id": 1, "access_token": "t"}
    return fake_user


async def fake_db():
    yield AsyncMock()


@pytest.fixture
def client_as():
    clients = []

    def make(*roles):
        app.dependency_overrides[get_current_user] = as_user(*roles)
        app.dependency_overrides[get_db] = fake_db
        client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        clients.append(client)
        return client

    yield make
    app.dependency_overrides.clear()


@pytest.mark.asyncio
@pytest.mark.parametrize("roles", [("CUSTOMER",), ("CATALOG_MANAGER",), ("ANALYST",)])
async def test_staff_orders_are_refused_to_other_roles(client_as, roles):
    async with client_as(*roles) as client:
        assert (await client.get("/api/v1/staff/orders")).status_code == 403
        assert (await client.post("/api/v1/staff/orders/1/ship", json={})).status_code == 403


@pytest.mark.asyncio
async def test_staff_orders_require_a_token():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/api/v1/staff/orders")).status_code == 401


@pytest.mark.asyncio
async def test_logistics_lists_orders_to_prepare(client_as, monkeypatch):
    order = SimpleNamespace(
        id=9, customer_id=3, status="CONFIRMED", subtotal_cents=1000, shipping_cents=800, total_cents=1800,
        currency="EUR", shipping_address={"city": "Lyon"}, items=[], created_at="2026-12-16T10:00:00",
        updated_at=None, shipped_at=None, tracking_number=None,
    )
    calls = {}

    async def fake_list(self, status=None, limit=100):
        calls.update(status=status, limit=limit)
        return [(order, "client@example.com")], {"CONFIRMED": 1, "SHIPPED": 4}

    monkeypatch.setattr(OrderService, "list_all_orders", fake_list)
    async with client_as("LOGISTICS") as client:
        r = await client.get("/api/v1/staff/orders", params={"status": "CONFIRMED"})
    assert r.status_code == 200
    body = r.json()
    assert calls == {"status": "CONFIRMED", "limit": 100}
    assert body["counts"] == {"CONFIRMED": 1, "SHIPPED": 4}
    assert body["orders"][0]["customer_email"] == "client@example.com"


@pytest.mark.asyncio
async def test_unknown_status_filter_is_rejected(client_as):
    async with client_as("ADMIN") as client:
        assert (await client.get("/api/v1/staff/orders", params={"status": "LOST"})).status_code == 422


# ── Service : expédition ────────────────────────────────────────────────────

class FakeOrderRepo:
    def __init__(self, status):
        self.order = SimpleNamespace(
            id=42, customer_id=7, status=status, total_cents=3000, shipped_at=None, tracking_number=None,
            items=[SimpleNamespace(product_id=1, quantity=2, unit_price_cents=1500)],
        )

    async def get_order(self, order_id):
        return self.order

    async def update_status(self, order, status):
        order.status = status
        return order


def ship_service(status, monkeypatch):
    db = AsyncMock()
    db.get.return_value = SimpleNamespace(email="client@example.com")
    svc = OrderService(db)
    svc.order_repo = FakeOrderRepo(status)
    events, notes = [], []

    async def fake_publish(topic, event_type, data, key=None):
        events.append((event_type, data))

    async def fake_notify(email, type, subject, body, order_id, details=None):
        notes.append((email, type, body, details))

    async def fake_product(product_id):
        return {"image": f"/produits-photos/p{product_id}.jpg"}

    monkeypatch.setattr(order_service_module, "publish_event", fake_publish)
    monkeypatch.setattr(order_service_module.notification_client, "notify", fake_notify)
    monkeypatch.setattr(order_service_module.catalog_client, "get_product", fake_product)
    return svc, events, notes


@pytest.mark.asyncio
async def test_ship_confirmed_order(monkeypatch):
    svc, events, notes = ship_service("CONFIRMED", monkeypatch)
    order, email = await svc.ship_order(42, tracking_number="COL123")

    assert order.status == "SHIPPED" and order.shipped_at is not None and order.tracking_number == "COL123"
    assert email == "client@example.com"
    assert events[0][0] == "ORDER_SHIPPED"
    assert events[0][1]["items"] == [{"product_id": 1, "quantity": 2, "line_total_cents": 3000}]
    assert notes[0][1] == "ORDER_SHIPPED" and "COL123" in notes[0][2]
    details = notes[0][3]
    assert details["tracking_number"] == "COL123" and details["total_cents"] == 3000
    assert details["items"] == [{"product_id": 1, "name": None, "color": None, "size": None, "quantity": 2,
                                 "line_total_cents": 3000, "image": "/produits-photos/p1.jpg"}]


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["PENDING_PAYMENT", "CANCELLED", "PAYMENT_FAILED", "SHIPPED"])
async def test_only_paid_orders_can_be_shipped(monkeypatch, status):
    svc, events, _ = ship_service(status, monkeypatch)
    with pytest.raises(OrderShippingError):
        await svc.ship_order(42)
    assert svc.order_repo.order.status == status and events == []
