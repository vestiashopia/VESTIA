import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class NotificationClient:
    async def notify(
        self, customer_email: str, type: str, subject: str, body: str, order_id: int | None = None,
        details: dict | None = None,
    ) -> bool:
        """Best effort : une notification ratée ne doit jamais faire échouer une commande."""
        try:
            # L'e-mail HTML joint les photos : l'envoi SMTP prend quelques secondes
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(
                    f"{settings.NOTIFICATION_SERVICE_URL}/api/v1/notifications",
                    json={
                        "customer_email": customer_email,
                        "type": type,
                        "subject": subject,
                        "body": body,
                        "order_id": order_id,
                        "details": details,
                    },
                )
            if r.status_code >= 400:
                logger.warning("Notification %s rejected for order %s: %s %s", type, order_id, r.status_code, r.text)
            return r.status_code < 400
        except httpx.HTTPError as exc:
            logger.warning("Notification service unreachable (%s, order %s): %s", type, order_id, exc)
            return False


notification_client = NotificationClient()
