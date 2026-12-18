from datetime import datetime

from pydantic import BaseModel, Field


class ShippingAddress(BaseModel):
    street: str
    city: str
    zip_code: str
    country: str = "FR"


class PaymentMethod(BaseModel):
    """Carte choisie : marque et 4 derniers chiffres seulement (le numéro reste dans le navigateur)."""
    brand: str = Field(max_length=20)
    last4: str = Field(pattern=r"^[0-9]{4}$")


class CreateOrderRequest(BaseModel):
    shipping_address: ShippingAddress | None = None
    payment_method: PaymentMethod | None = None


class OrderItemResponse(BaseModel):
    id: int
    product_id: int
    quantity: int
    unit_price_cents: int
    sku: str | None
    product_name_snapshot: str | None
    size_snapshot: str | None
    color_snapshot: str | None
    line_total_cents: int | None

    model_config = {"from_attributes": True}


class OrderResponse(BaseModel):
    id: int
    customer_id: int
    status: str
    subtotal_cents: int | None
    shipping_cents: int | None
    total_cents: int
    currency: str | None
    shipping_address: dict | None
    items: list[OrderItemResponse]
    created_at: datetime
    updated_at: datetime | None
    shipped_at: datetime | None = None
    tracking_number: str | None = None

    model_config = {"from_attributes": True}


class OrderListResponse(BaseModel):
    id: int
    customer_id: int
    status: str
    total_cents: int
    currency: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Préparation des commandes (staff : ADMIN, LOGISTICS) ──────────────────────

class StaffOrderResponse(OrderResponse):
    customer_email: str | None = None


class StaffOrderPage(BaseModel):
    orders: list[StaffOrderResponse]
    counts: dict[str, int]


class ShipOrderRequest(BaseModel):
    tracking_number: str | None = Field(default=None, max_length=64)
