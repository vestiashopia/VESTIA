import logging
from email.message import EmailMessage
from email.utils import formataddr

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.events.kafka_producer import publish_event
from app.exceptions.business import NotificationNotFoundError
from app.models.notification import Notification
from app.repositories.notification_repository import NotificationRepository
from app.services.email_templates import InlineImage, render_email, render_text

logger = logging.getLogger(__name__)


class NotificationService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = NotificationRepository(db)

    async def send_notification(
        self, customer_email: str, type: str, subject: str, body: str, order_id: int | None = None, channel: str = "EMAIL",
        details: dict | None = None,
    ) -> Notification:
        notif = await self.repo.create(
            customer_email=customer_email,
            channel=channel,
            type=type,
            subject=subject,
            body=body,
            order_id=order_id,
        )

        sent = await self._deliver(notif, details)
        if sent:
            await self.repo.mark_sent(notif)

        await self.db.commit()
        # Pas d'adresse email dans l'événement : le lakehouse ne stocke pas de données personnelles.
        await publish_event(
            "notifications",
            "EMAIL_SENT" if sent else "EMAIL_FAILED",
            {"notification_id": notif.id, "type": notif.type, "channel": notif.channel,
             "order_id": notif.order_id, "sent": sent},
            key=notif.order_id,
        )
        return notif

    async def list_notifications(self, customer_email: str) -> list[Notification]:
        return await self.repo.list_by_email(customer_email)

    async def count_unread(self, customer_email: str) -> int:
        return await self.repo.count_unread(customer_email)

    async def mark_read(self, notification_ids: list[int], customer_email: str) -> int:
        count = await self.repo.mark_read(notification_ids, customer_email)
        await self.db.commit()
        return count

    async def _deliver(self, notif: Notification, details: dict | None = None) -> bool:
        if notif.channel == "EMAIL":
            return await self._send_email(notif, details)
        logger.warning(f"Unknown channel: {notif.channel}")
        return False

    async def _send_email(self, notif: Notification, details: dict | None = None) -> bool:
        if not settings.SMTP_HOST or settings.SMTP_HOST == "localhost":
            logger.info(f"[MOCK EMAIL] To: {notif.customer_email} | Subject: {notif.subject}")
            return True

        try:
            import aiosmtplib

            msg = await build_message(notif, details)
            await aiosmtplib.send(
                msg,
                hostname=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                username=settings.SMTP_USER,
                password=settings.SMTP_PASSWORD,
                start_tls=True,
            )
            return True
        except Exception as e:
            logger.error(f"Email send failed: {e}")
            return False


async def _fetch_images(images: list[InlineImage]) -> dict[str, tuple[bytes, str]]:
    """Photos produits lues sur la gateway ; une photo introuvable est simplement omise."""
    found: dict[str, tuple[bytes, str]] = {}
    if not images:
        return found
    async with httpx.AsyncClient(timeout=5.0) as client:
        for image in images:
            try:
                r = await client.get(f"{settings.ASSET_BASE_URL}{image.path}")
            except httpx.HTTPError as exc:
                logger.warning("Email image %s unavailable: %s", image.path, exc)
                continue
            content_type = r.headers.get("content-type", "").split(";")[0]
            if r.status_code == 200 and content_type.startswith("image/"):
                found[image.cid] = (r.content, content_type.split("/", 1)[1])
    return found


async def build_message(notif: Notification, details: dict | None = None) -> EmailMessage:
    """E-mail multipart : texte brut + HTML aux couleurs de VESTIA, photos jointes (cid)."""
    html, images = render_email(notif.type, notif.subject, notif.body, details, settings.FRONTEND_URL.rstrip("/"))
    photos = await _fetch_images(images)
    for image in images:
        if image.cid not in photos:  # photo absente : cadre vide plutôt qu'une image cassée
            html = html.replace(f'<img src="cid:{image.cid}"', f'<img src="" data-missing="{image.cid}"')

    msg = EmailMessage()
    msg["From"] = formataddr((settings.SMTP_FROM_NAME, settings.SMTP_FROM))
    msg["To"] = notif.customer_email
    msg["Subject"] = notif.subject
    msg.set_content(render_text(notif.body, details))
    msg.add_alternative(html, subtype="html")
    html_part = msg.get_payload()[1]
    for cid, (content, subtype) in photos.items():
        html_part.add_related(content, maintype="image", subtype=subtype, cid=f"<{cid}>")
    return msg
