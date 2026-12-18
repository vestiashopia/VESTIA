from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.payment import Payment
from app.models.refund import Refund


class PaymentRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_payment(
        self,
        order_id: int,
        customer_id: int,
        amount_cents: int,
        customer_email: str | None = None,
        card_brand: str | None = None,
        card_last4: str | None = None,
        provider: str = "vestia_demo",
    ) -> Payment:
        payment = Payment(
            order_id=order_id,
            customer_id=customer_id,
            customer_email=customer_email,
            amount_cents=amount_cents,
            status="PENDING",
            provider=provider,
            card_brand=card_brand,
            card_last4=card_last4,
        )
        self.db.add(payment)
        await self.db.flush()
        await self.db.refresh(payment)
        return payment

    async def get_payment(self, payment_id: int) -> Payment | None:
        result = await self.db.execute(select(Payment).where(Payment.id == payment_id))
        return result.scalar_one_or_none()

    async def get_payment_by_order(self, order_id: int) -> Payment | None:
        result = await self.db.execute(
            select(Payment).where(Payment.order_id == order_id).order_by(Payment.created_at.desc()).limit(1)
        )
        return result.scalars().first()

    async def list_payments(self, customer_email: str | None = None) -> list[Payment]:
        """Paiements d'un client (par email), ou tous si customer_email est None (admin)."""
        query = select(Payment).order_by(Payment.created_at.desc())
        if customer_email is not None:
            query = query.where(Payment.customer_email == customer_email)
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def update_status(self, payment: Payment, status: str, provider_ref: str | None = None, failure_reason: str | None = None) -> Payment:
        payment.status = status
        if provider_ref:
            payment.provider_ref = provider_ref
        if failure_reason:
            payment.failure_reason = failure_reason
        await self.db.flush()
        await self.db.refresh(payment)
        return payment

    async def create_refund(self, payment_id: int, amount_cents: int, reason: str | None = None) -> Refund:
        refund = Refund(
            payment_id=payment_id,
            amount_cents=amount_cents,
            status="PENDING",
            reason=reason,
        )
        self.db.add(refund)
        await self.db.flush()
        await self.db.refresh(refund)
        return refund

    async def update_refund_status(self, refund: Refund, status: str, provider_ref: str | None = None) -> Refund:
        refund.status = status
        if provider_ref:
            refund.provider_ref = provider_ref
        await self.db.flush()
        await self.db.refresh(refund)
        return refund
