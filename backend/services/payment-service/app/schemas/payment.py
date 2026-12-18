from datetime import datetime

from pydantic import BaseModel, Field


class PaymentMethod(BaseModel):
    """Carte utilisée : seulement la marque et les 4 derniers chiffres, jamais le numéro complet."""
    brand: str = Field(max_length=20)
    last4: str = Field(pattern=r"^[0-9]{4}$")


class ProcessPaymentRequest(BaseModel):
    order_id: int
    amount_cents: int
    customer_id: int
    customer_email: str | None = None
    payment_method: PaymentMethod | None = None


class RefundRequest(BaseModel):
    reason: str | None = None


class PaymentResponse(BaseModel):
    id: int
    order_id: int
    customer_id: int
    amount_cents: int
    currency: str
    status: str
    provider: str
    provider_ref: str | None
    failure_reason: str | None
    card_brand: str | None = None
    card_last4: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class RefundResponse(BaseModel):
    id: int
    payment_id: int
    amount_cents: int
    status: str
    reason: str | None
    provider_ref: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
