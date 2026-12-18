from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.order import CreateOrderRequest, OrderListResponse, OrderResponse
from app.security.jwt_bearer import get_current_user
from app.services.order_service import OrderService

router = APIRouter(prefix="/api/v1/orders", tags=["Orders"])


@router.post("", response_model=OrderResponse, status_code=201)
async def create_order(
    body: CreateOrderRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = OrderService(db)
    address = body.shipping_address.model_dump() if body.shipping_address else None
    return await svc.create_order(
        customer_id=user["customer_id"],
        access_token=user["access_token"],
        shipping_address=address,
        customer_email=user["sub"],
        payment_method=body.payment_method.model_dump() if body.payment_method else None,
    )


@router.get("", response_model=list[OrderListResponse])
async def list_orders(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = OrderService(db)
    return await svc.list_orders(customer_id=user["customer_id"])


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: int,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = OrderService(db)
    return await svc.get_order(order_id=order_id, customer_id=user["customer_id"])


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: int,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = OrderService(db)
    return await svc.cancel_order(
        order_id=order_id,
        customer_id=user["customer_id"],
        access_token=user["access_token"],
        customer_email=user["sub"],
    )
