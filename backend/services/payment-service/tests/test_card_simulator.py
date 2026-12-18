"""Cartes de test : refus simulés selon la fin du numéro, sans jamais recevoir le numéro complet."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.schemas.payment import PaymentMethod
from app.services import card_simulator
from app.services.payment_service import PaymentService


def test_regular_card_is_accepted():
    assert card_simulator.authorize("4242") == ("SUCCEEDED", None)
    assert card_simulator.authorize(None) == ("SUCCEEDED", None)


@pytest.mark.parametrize("last4", ["0002", "9995", "0069", "0127"])
def test_test_cards_are_declined_with_a_reason(last4):
    status, reason = card_simulator.authorize(last4)
    assert status == "FAILED" and reason


def test_payment_method_accepts_only_the_last_four_digits():
    with pytest.raises(ValueError):
        PaymentMethod(brand="visa", last4="4242424242424242")


class FakeRepo:
    async def get_payment_by_order(self, order_id):
        return None

    async def create_payment(self, order_id, customer_id, amount_cents, customer_email, **card):
        self.card = card
        return SimpleNamespace(id=1, order_id=order_id, customer_id=customer_id, amount_cents=amount_cents,
                               status="PENDING", failure_reason=None, provider_ref=None)

    async def update_status(self, payment, status, provider_ref=None, failure_reason=None):
        payment.status, payment.failure_reason = status, failure_reason
        return payment


@pytest.mark.asyncio
async def test_declined_card_records_a_failed_payment_with_its_card():
    svc = PaymentService(AsyncMock())
    svc.repo = FakeRepo()
    with patch("app.services.payment_service._publish_payment", AsyncMock()):
        payment = await svc.process_payment(10, 3, 5000, "a@vestia.local", card_brand="visa", card_last4="0002")
    assert payment.status == "FAILED"
    assert payment.failure_reason == "Your card was declined."
    assert svc.repo.card == {"card_brand": "visa", "card_last4": "0002", "provider": "vestia_demo"}
