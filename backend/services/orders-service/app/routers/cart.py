from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.cart import AddCartItemRequest, CartItemResponse, CartResponse, UpdateCartItemRequest
from app.security.jwt_bearer import get_current_user
from app.services.cart_service import CartService

router = APIRouter(prefix="/api/v1/cart", tags=["Cart"])


@router.get("", response_model=CartResponse)
async def get_cart(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = CartService(db)
    return await svc.get_cart(customer_id=user["customer_id"])


@router.post("/items", response_model=CartItemResponse, status_code=201)
async def add_item(
    body: AddCartItemRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = CartService(db)
    item = await svc.add_item(
        customer_id=user["customer_id"],
        product_id=body.product_id,
        sku=body.sku,
        quantity=body.quantity,
    )
    await db.commit()
    return item


@router.patch("/items/{item_id}", response_model=CartItemResponse)
async def update_item(
    item_id: int,
    body: UpdateCartItemRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = CartService(db)
    item = await svc.update_item(customer_id=user["customer_id"], item_id=item_id, quantity=body.quantity)
    await db.commit()
    return item


@router.delete("/items/{item_id}", status_code=204)
async def remove_item(
    item_id: int,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = CartService(db)
    await svc.remove_item(customer_id=user["customer_id"], item_id=item_id)
    await db.commit()
