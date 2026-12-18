import uuid

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions.business import PaymentAlreadyProcessedError, PaymentNotFoundError, RefundNotAllowedError
from app.models.payment import Payment
from app.models.refund import Refund
from app.repositories.payment_repository import PaymentRepository
from app.events.kafka_producer import publish_event
from app.security.ownership import is_staff, owns
from app.services import card_simulator


class PaymentService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = PaymentRepository(db)

    async def process_payment(
        self,
        order_id: int,
        customer_id: int,
        amount_cents: int,
        customer_email: str | None = None,
        card_brand: str | None = None,
        card_last4: str | None = None,
    ) -> Payment:
        existing = await self.repo.get_payment_by_order(order_id)
        if existing and existing.status == "SUCCEEDED":
            raise PaymentAlreadyProcessedError(existing.id)

        payment = await self.repo.create_payment(
            order_id, customer_id, amount_cents, customer_email,
            card_brand=card_brand, card_last4=card_last4, provider=card_simulator.PROVIDER,
        )

        provider_ref = f"pi_{uuid.uuid4().hex[:24]}"
        status, failure_reason = card_simulator.authorize(card_last4)

        payment = await self.repo.update_status(payment, status, provider_ref, failure_reason)
        await self.db.commit()
        await _publish_payment("PAYMENT_SUCCEEDED" if status == "SUCCEEDED" else "PAYMENT_FAILED", payment)
        return payment

    # Un paiement d'un autre client renvoie 404 (et non 403) pour ne pas révéler qu'il existe.

    async def get_payment(self, payment_id: int, user: dict[str, Any]) -> Payment:
        payment = await self.repo.get_payment(payment_id)
        if payment is None or not owns(user, payment.customer_email):
            raise PaymentNotFoundError(payment_id)
        return payment

    async def get_payment_by_order(self, order_id: int, user: dict[str, Any]) -> Payment:
        payment = await self.repo.get_payment_by_order(order_id)
        if payment is None or not owns(user, payment.customer_email):
            raise PaymentNotFoundError(order_id)
        return payment

    async def list_payments(self, user: dict[str, Any]) -> list[Payment]:
        return await self.repo.list_payments(None if is_staff(user) else user.get("sub"))

    async def refund_payment(self, payment_id: int, user: dict[str, Any], reason: str | None = None) -> Refund:
        payment = await self.repo.get_payment(payment_id)
        if payment is None or not owns(user, payment.customer_email):
            raise PaymentNotFoundError(payment_id)
        if payment.status != "SUCCEEDED":
            raise RefundNotAllowedError(payment_id, f"status is {payment.status}")

        refund = await self.repo.create_refund(payment_id, payment.amount_cents, reason)

        provider_ref = f"re_{uuid.uuid4().hex[:24]}"
        refund = await self.repo.update_refund_status(refund, "SUCCEEDED", provider_ref)

        await self.repo.update_status(payment, "REFUNDED")
        await self.db.commit()
        await _publish_payment("REFUND_ISSUED", payment)
        return refund


async def _publish_payment(event_type: str, payment: Payment) -> None:
    await publish_event(
        "payments",
        event_type,
        {
            "payment_id": payment.id,
            "order_id": payment.order_id,
            "customer_id": payment.customer_id,
            "amount_cents": payment.amount_cents,
            "status": payment.status,
        },
        key=payment.order_id,
    )
