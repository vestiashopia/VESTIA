from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification


class NotificationRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, customer_email: str, channel: str, type: str, subject: str, body: str, order_id: int | None = None) -> Notification:
        notif = Notification(
            customer_email=customer_email,
            channel=channel,
            type=type,
            subject=subject,
            body=body,
            order_id=order_id,
        )
        self.db.add(notif)
        await self.db.flush()
        await self.db.refresh(notif)
        return notif

    async def get(self, notification_id: int) -> Notification | None:
        result = await self.db.execute(select(Notification).where(Notification.id == notification_id))
        return result.scalar_one_or_none()

    async def list_by_email(self, customer_email: str) -> list[Notification]:
        result = await self.db.execute(
            select(Notification).where(Notification.customer_email == customer_email).order_by(Notification.created_at.desc())
        )
        return list(result.scalars().all())

    async def count_unread(self, customer_email: str) -> int:
        # COUNT(*) côté base (index partiel idx_notifications_unread) au lieu de charger les lignes
        result = await self.db.execute(
            select(func.count())
            .select_from(Notification)
            .where(Notification.customer_email == customer_email, Notification.is_read.is_(False))
        )
        return result.scalar_one()

    async def mark_read(self, notification_ids: list[int], customer_email: str) -> int:
        result = await self.db.execute(
            update(Notification)
            .where(Notification.id.in_(notification_ids), Notification.customer_email == customer_email)
            .values(is_read=True)
        )
        return result.rowcount

    async def mark_sent(self, notification: Notification) -> Notification:
        notification.sent = True
        await self.db.flush()
        await self.db.refresh(notification)
        return notification
