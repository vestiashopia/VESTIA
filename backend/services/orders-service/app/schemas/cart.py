from datetime import datetime

from pydantic import BaseModel, Field


class AddCartItemRequest(BaseModel):
    product_id: int
    sku: str | None = None
    quantity: int = Field(default=1, gt=0)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(gt=0)


class CartItemResponse(BaseModel):
    id: int
    cart_id: int
    product_id: int
    sku: str | None
    quantity: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CartResponse(BaseModel):
    id: int
    customer_id: int
    status: str
    items: list[CartItemResponse]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
