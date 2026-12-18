"""Saga de commande : orders ↔ catalogue ↔ stock ↔ paiement, HTTP simulé avec respx."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
import respx

from app.core.config import settings
from app.exceptions.business import (
    DependencyUnavailableError,
    PaymentFailedError,
    ProductUnavailableError,
    RefundFailedError,
    StockReservationError,
)
from app.services.order_service import OrderService

TOKEN = "jwt-du-client"
CATALOG = settings.CATALOG_SERVICE_URL
STOCK = settings.STOCK_SERVICE_URL
PAYMENT = settings.PAYMENT_SERVICE_URL


class FakeCartRepo:
    def __init__(self, items):
        self.cart = SimpleNamespace(id=1, items=items)
        self.converted = False

    async def get_active_cart(self, customer_id):
        return self.cart

    async def mark_converted(self, cart):
        self.converted = True


class FakeOrderRepo:
    def __init__(self):
        self.order = None

    async def create_order(self, customer_id, items_data, shipping_address):
        self.items_data = items_data
        total = sum(d["unit_price_cents"] * d["quantity"] for d in items_data)
        self.order = SimpleNamespace(id=42, status="PENDING_PAYMENT", total_cents=total, items=[])
        return self.order

    async def get_order(self, order_id):
        return self.order

    async def update_status(self, order, status):
        order.status = status
        return order


def make_service(*cart_items):
    svc = OrderService(AsyncMock())
    svc.cart_repo = FakeCartRepo([SimpleNamespace(product_id=p, quantity=q, sku=None) for p, q in cart_items])
    svc.order_repo = FakeOrderRepo()
    return svc


def catalog_product(product_id, price):
    return httpx.Response(200, json={
        "id_produit": product_id, "nom": f"Produit {product_id}", "prix_centimes": price,
        "devise": "EUR", "attributs": {"taille": "M", "couleur": "Noir"},
    })


def bodies(route):
    return [json.loads(call.request.content) for call in route.calls]


@pytest.mark.asyncio
@respx.mock
async def test_successful_order_reserves_by_product_id_with_client_token():
    respx.get(f"{CATALOG}/api/v1/products/1").mock(return_value=catalog_product(1, 1000))
    respx.get(f"{CATALOG}/api/v1/products/2").mock(return_value=catalog_product(2, 2500))
    reserve = respx.post(f"{STOCK}/api/v1/inventory/reserve").mock(return_value=httpx.Response(200, json={}))
    release = respx.post(f"{STOCK}/api/v1/inventory/release").mock(return_value=httpx.Response(200, json={}))
    pay = respx.post(f"{PAYMENT}/api/v1/payments").mock(
        return_value=httpx.Response(201, json={"status": "SUCCEEDED"}))

    svc = make_service((1, 2), (2, 1))
    order = await svc.create_order(customer_id=7, access_token=TOKEN)

    assert order.status == "CONFIRMED"
    assert bodies(reserve) == [{"productId": 1, "quantity": 2}, {"productId": 2, "quantity": 1}]
    assert all(c.request.headers["Authorization"] == f"Bearer {TOKEN}" for c in reserve.calls)
    assert json.loads(pay.calls[0].request.content)["amount_cents"] == 4500
    assert not release.called
    assert svc.cart_repo.converted


@pytest.mark.asyncio
@respx.mock
async def test_insufficient_stock_releases_previous_reservations():
    respx.get(f"{CATALOG}/api/v1/products/1").mock(return_value=catalog_product(1, 1000))
    respx.get(f"{CATALOG}/api/v1/products/2").mock(return_value=catalog_product(2, 2500))
    respx.post(f"{STOCK}/api/v1/inventory/reserve").mock(side_effect=[
        httpx.Response(200, json={}),
        httpx.Response(409, json={"title": "Stock insuffisant"}),
    ])
    release = respx.post(f"{STOCK}/api/v1/inventory/release").mock(return_value=httpx.Response(200, json={}))
    pay = respx.post(f"{PAYMENT}/api/v1/payments")

    with pytest.raises(StockReservationError):
        await make_service((1, 2), (2, 1)).create_order(customer_id=7, access_token=TOKEN)

    assert bodies(release) == [{"productId": 1, "quantity": 2}]
    assert not pay.called


@pytest.mark.asyncio
@respx.mock
async def test_failed_payment_releases_stock_and_marks_order():
    respx.get(f"{CATALOG}/api/v1/products/1").mock(return_value=catalog_product(1, 1000))
    respx.post(f"{STOCK}/api/v1/inventory/reserve").mock(return_value=httpx.Response(200, json={}))
    release = respx.post(f"{STOCK}/api/v1/inventory/release").mock(return_value=httpx.Response(200, json={}))
    respx.post(f"{PAYMENT}/api/v1/payments").mock(return_value=httpx.Response(500, text="boom"))

    svc = make_service((1, 3))
    with pytest.raises(PaymentFailedError):
        await svc.create_order(customer_id=7, access_token=TOKEN)

    assert bodies(release) == [{"productId": 1, "quantity": 3}]
    assert svc.order_repo.order.status == "PAYMENT_FAILED"


@pytest.mark.asyncio
@respx.mock
async def test_unknown_product_blocks_order_instead_of_free_price():
    respx.get(f"{CATALOG}/api/v1/products/99").mock(return_value=httpx.Response(404))
    reserve = respx.post(f"{STOCK}/api/v1/inventory/reserve")

    with pytest.raises(ProductUnavailableError):
        await make_service((99, 1)).create_order(customer_id=7, access_token=TOKEN)

    assert not reserve.called


@pytest.mark.asyncio
@respx.mock
async def test_unreachable_stock_returns_503():
    respx.get(f"{CATALOG}/api/v1/products/1").mock(return_value=catalog_product(1, 1000))
    respx.post(f"{STOCK}/api/v1/inventory/reserve").mock(side_effect=httpx.ConnectError("down"))
    respx.post(f"{STOCK}/api/v1/inventory/release").mock(side_effect=httpx.ConnectError("down"))

    with pytest.raises(DependencyUnavailableError) as exc:
        await make_service((1, 1)).create_order(customer_id=7, access_token=TOKEN)

    assert exc.value.status_code == 503


NOTIF = settings.NOTIFICATION_SERVICE_URL


def confirmed_order_service(*items):
    svc = make_service()
    svc.order_repo.order = SimpleNamespace(
        id=42, customer_id=7, status="CONFIRMED", total_cents=3000,
        items=[SimpleNamespace(product_id=p, quantity=q, unit_price_cents=1000) for p, q in items],
    )
    return svc


@pytest.mark.asyncio
@respx.mock
async def test_confirmed_order_sends_notification():
    respx.get(f"{CATALOG}/api/v1/products/1").mock(return_value=catalog_product(1, 1000))
    respx.post(f"{STOCK}/api/v1/inventory/reserve").mock(return_value=httpx.Response(200, json={}))
    respx.post(f"{PAYMENT}/api/v1/payments").mock(return_value=httpx.Response(201, json={"status": "SUCCEEDED"}))
    notif = respx.post(f"{NOTIF}/api/v1/notifications").mock(return_value=httpx.Response(201, json={}))

    await make_service((1, 1)).create_order(customer_id=7, access_token=TOKEN, customer_email="c@vestia.local")

    body = json.loads(notif.calls[0].request.content)
    assert body["type"] == "ORDER_CONFIRMED" and body["customer_email"] == "c@vestia.local"
    assert body["order_id"] == 42


@pytest.mark.asyncio
@respx.mock
async def test_notification_outage_does_not_fail_order():
    respx.get(f"{CATALOG}/api/v1/products/1").mock(return_value=catalog_product(1, 1000))
    respx.post(f"{STOCK}/api/v1/inventory/reserve").mock(return_value=httpx.Response(200, json={}))
    respx.post(f"{PAYMENT}/api/v1/payments").mock(return_value=httpx.Response(201, json={"status": "SUCCEEDED"}))
    respx.post(f"{NOTIF}/api/v1/notifications").mock(side_effect=httpx.ConnectError("down"))

    order = await make_service((1, 1)).create_order(customer_id=7, access_token=TOKEN, customer_email="c@vestia.local")
    assert order.status == "CONFIRMED"


@pytest.mark.asyncio
@respx.mock
async def test_cancel_paid_order_refunds_then_releases_stock():
    respx.get(f"{PAYMENT}/api/v1/payments/order/42").mock(
        return_value=httpx.Response(200, json={"id": 5, "status": "SUCCEEDED"}))
    refund = respx.post(f"{PAYMENT}/api/v1/payments/5/refund").mock(return_value=httpx.Response(201, json={}))
    release = respx.post(f"{STOCK}/api/v1/inventory/release").mock(return_value=httpx.Response(200, json={}))
    notif = respx.post(f"{NOTIF}/api/v1/notifications").mock(return_value=httpx.Response(201, json={}))

    svc = confirmed_order_service((1, 2))
    order = await svc.cancel_order(order_id=42, customer_id=7, access_token=TOKEN, customer_email="c@vestia.local")

    assert order.status == "CANCELLED"
    assert refund.calls[0].request.headers["Authorization"] == f"Bearer {TOKEN}"
    assert bodies(release) == [{"productId": 1, "quantity": 2}]
    assert json.loads(notif.calls[0].request.content)["type"] == "ORDER_CANCELLED"


@pytest.mark.asyncio
@respx.mock
async def test_failed_refund_keeps_order_and_stock():
    respx.get(f"{PAYMENT}/api/v1/payments/order/42").mock(
        return_value=httpx.Response(200, json={"id": 5, "status": "SUCCEEDED"}))
    respx.post(f"{PAYMENT}/api/v1/payments/5/refund").mock(return_value=httpx.Response(500, text="boom"))
    release = respx.post(f"{STOCK}/api/v1/inventory/release")

    svc = confirmed_order_service((1, 2))
    with pytest.raises(RefundFailedError):
        await svc.cancel_order(order_id=42, customer_id=7, access_token=TOKEN)

    assert svc.order_repo.order.status == "CONFIRMED"
    assert not release.called


def variant_product(product_id, price):
    return httpx.Response(200, json={
        "id_produit": product_id, "nom": f"Produit {product_id}", "prix_centimes": price, "devise": "EUR",
        "attributs": {}, "variantes": [
            {"sku": "VST-001-BLA-S", "taille": "S", "couleur": "Black", "code_couleur": "#171717"},
            {"sku": "VST-001-CHA-L", "taille": "L", "couleur": "Champagne", "code_couleur": "#c9b196"},
        ],
    })


@pytest.mark.asyncio
@respx.mock
async def test_order_lines_keep_the_size_and_color_of_the_chosen_variant():
    respx.get(f"{CATALOG}/api/v1/products/1").mock(return_value=variant_product(1, 1000))
    respx.post(f"{STOCK}/api/v1/inventory/reserve").mock(return_value=httpx.Response(200, json={}))
    respx.post(f"{PAYMENT}/api/v1/payments").mock(return_value=httpx.Response(201, json={"status": "SUCCEEDED"}))

    svc = OrderService(AsyncMock())
    svc.cart_repo = FakeCartRepo([SimpleNamespace(product_id=1, quantity=1, sku="VST-001-CHA-L")])
    svc.order_repo = FakeOrderRepo()
    await svc.create_order(customer_id=7, access_token=TOKEN)

    line = svc.order_repo.items_data[0]
    assert (line["sku"], line["size"], line["color"]) == ("VST-001-CHA-L", "L", "Champagne")


@pytest.mark.asyncio
@respx.mock
async def test_cart_rejects_a_sku_that_is_not_a_variant_of_the_product():
    from app.exceptions.business import InvalidVariantError
    from app.services.cart_service import CartService

    respx.get(f"{CATALOG}/api/v1/products/1").mock(return_value=variant_product(1, 1000))
    stock = respx.get(f"{STOCK}/api/v1/inventory/products/1")

    with pytest.raises(InvalidVariantError):
        await CartService(AsyncMock()).add_item(customer_id=7, product_id=1, sku="VST-999-XXX-M", quantity=1)
    assert not stock.called


@pytest.mark.asyncio
@respx.mock
async def test_declined_card_is_forwarded_and_its_reason_reaches_the_client():
    respx.get(f"{CATALOG}/api/v1/products/1").mock(return_value=catalog_product(1, 1000))
    respx.post(f"{STOCK}/api/v1/inventory/reserve").mock(return_value=httpx.Response(200, json={}))
    release = respx.post(f"{STOCK}/api/v1/inventory/release").mock(return_value=httpx.Response(200, json={}))
    pay = respx.post(f"{PAYMENT}/api/v1/payments").mock(return_value=httpx.Response(
        201, json={"status": "FAILED", "failure_reason": "Your card was declined."}))

    svc = make_service((1, 1))
    with pytest.raises(PaymentFailedError) as error:
        await svc.create_order(customer_id=7, access_token=TOKEN, payment_method={"brand": "visa", "last4": "0002"})

    assert json.loads(pay.calls[0].request.content)["payment_method"] == {"brand": "visa", "last4": "0002"}
    assert error.value.message == "Your card was declined." and error.value.status_code == 402
    assert bodies(release) == [{"productId": 1, "quantity": 1}]
    assert svc.order_repo.order.status == "PAYMENT_FAILED"


# ── Paiement sans réponse (ex. premier appel après un redémarrage) ─────────────────────────

@pytest.fixture
def no_lookup_delay(monkeypatch):
    monkeypatch.setattr(settings, "PAYMENT_LOOKUP_DELAY_SECONDS", 0)


def mock_order_up_to_payment():
    respx.get(f"{CATALOG}/api/v1/products/1").mock(return_value=catalog_product(1, 1000))
    respx.post(f"{STOCK}/api/v1/inventory/reserve").mock(return_value=httpx.Response(200, json={}))
    return respx.post(f"{STOCK}/api/v1/inventory/release").mock(return_value=httpx.Response(200, json={}))


@pytest.mark.asyncio
@respx.mock
async def test_payment_timeout_but_payment_succeeded_confirms_the_order(no_lookup_delay):
    release = mock_order_up_to_payment()
    respx.post(f"{PAYMENT}/api/v1/payments").mock(side_effect=httpx.ReadTimeout("slow"))
    lookup = respx.get(f"{PAYMENT}/api/v1/payments/order/42").mock(side_effect=[
        httpx.Response(404, json={}),  # pas encore enregistré
        httpx.Response(200, json={"id": 5, "status": "SUCCEEDED"}),
    ])

    svc = make_service((1, 1))
    order = await svc.create_order(customer_id=7, access_token=TOKEN)

    assert order.status == "CONFIRMED"
    assert not release.called and svc.cart_repo.converted
    assert lookup.calls[0].request.headers["Authorization"] == f"Bearer {TOKEN}"


@pytest.mark.asyncio
@respx.mock
async def test_payment_timeout_with_a_declined_card_cancels_with_the_real_reason(no_lookup_delay):
    release = mock_order_up_to_payment()
    respx.post(f"{PAYMENT}/api/v1/payments").mock(side_effect=httpx.ReadTimeout("slow"))
    respx.get(f"{PAYMENT}/api/v1/payments/order/42").mock(
        return_value=httpx.Response(200, json={"id": 5, "status": "FAILED", "failure_reason": "Your card was declined."}))

    svc = make_service((1, 1))
    with pytest.raises(PaymentFailedError) as error:
        await svc.create_order(customer_id=7, access_token=TOKEN)

    assert error.value.message == "Your card was declined."
    assert svc.order_repo.order.status == "PAYMENT_FAILED"
    assert bodies(release) == [{"productId": 1, "quantity": 1}]


@pytest.mark.asyncio
@respx.mock
async def test_unknown_payment_status_keeps_the_order_pending_and_the_stock_reserved(no_lookup_delay):
    from app.exceptions.business import PaymentPendingError

    release = mock_order_up_to_payment()
    respx.post(f"{PAYMENT}/api/v1/payments").mock(side_effect=httpx.ReadTimeout("slow"))
    respx.get(f"{PAYMENT}/api/v1/payments/order/42").mock(return_value=httpx.Response(404, json={}))

    svc = make_service((1, 1))
    with pytest.raises(PaymentPendingError) as error:
        await svc.create_order(customer_id=7, access_token=TOKEN)

    assert error.value.status_code == 503
    assert svc.order_repo.order.status == "PENDING_PAYMENT"
    assert not release.called
    assert svc.cart_repo.converted  # pas de seconde commande identique par erreur


@pytest.mark.asyncio
@respx.mock
async def test_payment_service_down_fails_cleanly_without_lookup():
    release = mock_order_up_to_payment()
    respx.post(f"{PAYMENT}/api/v1/payments").mock(side_effect=httpx.ConnectError("refused"))
    lookup = respx.get(f"{PAYMENT}/api/v1/payments/order/42")

    svc = make_service((1, 1))
    with pytest.raises(PaymentFailedError):
        await svc.create_order(customer_id=7, access_token=TOKEN)

    assert not lookup.called
    assert bodies(release) == [{"productId": 1, "quantity": 1}]


def pending_order_service():
    svc = confirmed_order_service((1, 2))
    svc.order_repo.order.status = "PENDING_PAYMENT"
    return svc


@pytest.mark.asyncio
@respx.mock
async def test_cancel_pending_order_refunds_a_payment_that_finally_succeeded():
    respx.get(f"{PAYMENT}/api/v1/payments/order/42").mock(
        return_value=httpx.Response(200, json={"id": 5, "status": "SUCCEEDED"}))
    refund = respx.post(f"{PAYMENT}/api/v1/payments/5/refund").mock(return_value=httpx.Response(201, json={}))
    release = respx.post(f"{STOCK}/api/v1/inventory/release").mock(return_value=httpx.Response(200, json={}))

    svc = pending_order_service()
    order = await svc.cancel_order(order_id=42, customer_id=7, access_token=TOKEN)

    assert order.status == "CANCELLED" and refund.called
    assert bodies(release) == [{"productId": 1, "quantity": 2}]


@pytest.mark.asyncio
@respx.mock
async def test_cancel_pending_order_without_payment_just_releases_the_stock():
    respx.get(f"{PAYMENT}/api/v1/payments/order/42").mock(return_value=httpx.Response(404, json={}))
    refund = respx.post(url__regex=rf"{PAYMENT}/api/v1/payments/\d+/refund")
    release = respx.post(f"{STOCK}/api/v1/inventory/release").mock(return_value=httpx.Response(200, json={}))

    svc = pending_order_service()
    order = await svc.cancel_order(order_id=42, customer_id=7, access_token=TOKEN)

    assert order.status == "CANCELLED" and not refund.called
    assert bodies(release) == [{"productId": 1, "quantity": 2}]
