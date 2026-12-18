from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.notification import MarkReadRequest, NotificationResponse, SendNotificationRequest
from app.security.jwt_bearer import get_current_user
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/api/v1/notifications", tags=["Notifications"])


@router.post("", response_model=NotificationResponse, status_code=201)
async def send_notification(
    body: SendNotificationRequest,
    db: AsyncSession = Depends(get_db),
):
    svc = NotificationService(db)
    return await svc.send_notification(
        customer_email=body.customer_email,
        type=body.type,
        subject=body.subject,
        body=body.body,
        order_id=body.order_id,
        channel=body.channel,
        details=body.details,
    )


@router.get("", response_model=list[NotificationResponse])
async def list_notifications(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = NotificationService(db)
    return await svc.list_notifications(customer_email=user["sub"])


@router.get("/unread/count")
async def unread_count(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = NotificationService(db)
    count = await svc.count_unread(customer_email=user["sub"])
    return {"unread_count": count}


@router.patch("/read")
async def mark_read(
    body: MarkReadRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = NotificationService(db)
    updated = await svc.mark_read(body.notification_ids, customer_email=user["sub"])
    return {"updated": updated}
