"""Préparation des commandes, pour l'équipe (ADMIN, LOGISTICS).

GET  /api/v1/staff/orders?status=CONFIRMED   commandes à préparer (les plus anciennes d'abord)
POST /api/v1/staff/orders/{id}/ship           marquer une commande payée comme expédiée
"""
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.order import ShipOrderRequest, StaffOrderPage, StaffOrderResponse
from app.security.jwt_bearer import get_current_user
from app.services.order_service import OrderService

router = APIRouter(prefix="/api/v1/staff/orders", tags=["Staff orders"])

FULFILLMENT_ROLES = {"ADMIN", "LOGISTICS"}
OrderStatus = Literal["PENDING_PAYMENT", "CONFIRMED", "SHIPPED", "CANCELLED", "PAYMENT_FAILED"]


def require_fulfillment_role(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if not FULFILLMENT_ROLES.intersection(user.get("roles") or []):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Reserved to ADMIN or LOGISTICS")
    return user


def _with_email(order, email: str | None) -> StaffOrderResponse:
    return StaffOrderResponse.model_validate(order).model_copy(update={"customer_email": email})


@router.get("", response_model=StaffOrderPage)
async def list_orders(
    status_filter: OrderStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _: dict[str, Any] = Depends(require_fulfillment_role),
    db: AsyncSession = Depends(get_db),
):
    rows, counts = await OrderService(db).list_all_orders(status_filter, limit)
    return StaffOrderPage(orders=[_with_email(order, email) for order, email in rows], counts=counts)


@router.post("/{order_id}/ship", response_model=StaffOrderResponse)
async def ship_order(
    order_id: int,
    body: ShipOrderRequest | None = None,
    _: dict[str, Any] = Depends(require_fulfillment_role),
    db: AsyncSession = Depends(get_db),
):
    order, email = await OrderService(db).ship_order(order_id, body.tracking_number if body else None)
    return _with_email(order, email)
