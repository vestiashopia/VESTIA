from datetime import datetime

from pydantic import BaseModel


class SendNotificationRequest(BaseModel):
    customer_email: str
    type: str
    subject: str
    body: str
    order_id: int | None = None
    channel: str = "EMAIL"
    # Détail de la commande (articles, adresse, totaux) pour l'e-mail HTML ; jamais stocké en base
    details: dict | None = None


class NotificationResponse(BaseModel):
    id: int
    customer_email: str
    channel: str
    type: str
    subject: str
    body: str
    order_id: int | None
    is_read: bool
    sent: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class MarkReadRequest(BaseModel):
    notification_ids: list[int]
