"""Un client ne voit et ne rembourse que ses propres paiements ; l'admin voit tout."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.exceptions.business import PaymentNotFoundError
from app.services.payment_service import PaymentService

ALICE = {"sub": "alice@vestia.local", "roles": ["CUSTOMER"]}
BOB = {"sub": "bob@vestia.local", "roles": ["CUSTOMER"]}
ADMIN = {"sub": "admin@vestia.local", "roles": ["ADMIN"]}


class FakeRepo:
    def __init__(self):
        self.payment = SimpleNamespace(id=1, order_id=10, customer_id=3, customer_email="alice@vestia.local",
                                       amount_cents=5000, status="SUCCEEDED")
        self.listed_for = "unset"
        self.refunded = False

    async def get_payment(self, payment_id):
        return self.payment if payment_id == 1 else None

    async def get_payment_by_order(self, order_id):
        return self.payment if order_id == 10 else None

    async def list_payments(self, customer_email=None):
        self.listed_for = customer_email
        return [self.payment]

    async def create_refund(self, payment_id, amount_cents, reason):
        return SimpleNamespace(id=1)

    async def update_refund_status(self, refund, status, provider_ref):
        self.refunded = True
        return refund

    async def update_status(self, payment, status, *args):
        payment.status = status
        return payment


def service():
    svc = PaymentService(AsyncMock())
    svc.repo = FakeRepo()
    return svc


@pytest.mark.asyncio
async def test_owner_can_read_payment():
    assert (await service().get_payment(1, ALICE)).id == 1
    assert (await service().get_payment_by_order(10, ALICE)).id == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("call", ["get_payment", "get_payment_by_order"])
async def test_other_customer_gets_404(call):
    arg = 1 if call == "get_payment" else 10
    with pytest.raises(PaymentNotFoundError):
        await getattr(service(), call)(arg, BOB)


@pytest.mark.asyncio
async def test_admin_can_read_any_payment():
    assert (await service().get_payment(1, ADMIN)).id == 1


@pytest.mark.asyncio
async def test_list_is_filtered_by_email_except_for_admin():
    svc = service()
    await svc.list_payments(BOB)
    assert svc.repo.listed_for == "bob@vestia.local"
    await svc.list_payments(ADMIN)
    assert svc.repo.listed_for is None


@pytest.mark.asyncio
async def test_other_customer_cannot_refund():
    svc = service()
    with pytest.raises(PaymentNotFoundError):
        await svc.refund_payment(1, BOB)
    assert not svc.repo.refunded and svc.repo.payment.status == "SUCCEEDED"


@pytest.mark.asyncio
async def test_owner_can_refund():
    svc = service()
    await svc.refund_payment(1, ALICE, "test")
    assert svc.repo.payment.status == "REFUNDED"


@pytest.mark.asyncio
async def test_payment_without_email_is_hidden_from_customers():
    svc = service()
    svc.repo.payment.customer_email = None
    with pytest.raises(PaymentNotFoundError):
        await svc.get_payment(1, ALICE)
