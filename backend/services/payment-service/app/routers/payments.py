from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.payment import PaymentResponse, ProcessPaymentRequest, RefundRequest, RefundResponse
from app.security.jwt_bearer import get_current_user
from app.services.payment_service import PaymentService

router = APIRouter(prefix="/api/v1/payments", tags=["Payments"])


@router.post("", response_model=PaymentResponse, status_code=201)
async def process_payment(
    body: ProcessPaymentRequest,
    db: AsyncSession = Depends(get_db),
):
    svc = PaymentService(db)
    return await svc.process_payment(
        order_id=body.order_id,
        customer_id=body.customer_id,
        amount_cents=body.amount_cents,
        customer_email=body.customer_email,
        card_brand=body.payment_method.brand if body.payment_method else None,
        card_last4=body.payment_method.last4 if body.payment_method else None,
    )


@router.get("", response_model=list[PaymentResponse])
async def list_payments(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = PaymentService(db)
    return await svc.list_payments(user)


@router.get("/{payment_id}", response_model=PaymentResponse)
async def get_payment(
    payment_id: int,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = PaymentService(db)
    return await svc.get_payment(payment_id, user)


@router.get("/order/{order_id}", response_model=PaymentResponse)
async def get_payment_by_order(
    order_id: int,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = PaymentService(db)
    return await svc.get_payment_by_order(order_id, user)


@router.post("/{payment_id}/refund", response_model=RefundResponse, status_code=201)
async def refund_payment(
    payment_id: int,
    body: RefundRequest | None = None,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = PaymentService(db)
    reason = body.reason if body else None
    return await svc.refund_payment(payment_id, user, reason)
