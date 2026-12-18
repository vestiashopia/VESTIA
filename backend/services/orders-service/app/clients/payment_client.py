import asyncio
import logging

import httpx

from app.clients.breakers import payment_breaker
from app.core.config import settings

logger = logging.getLogger(__name__)


class PaymentClient:
    async def process_payment(
        self,
        order_id: int,
        amount_cents: int,
        customer_id: int,
        customer_email: str | None = None,
        payment_method: dict | None = None,
        access_token: str | None = None,
    ) -> dict:
        """Renvoie la réponse du payment-service (statut SUCCEEDED ou FAILED), ou UNKNOWN.

        Pas de nouvel essai du POST : un paiement n'est pas idempotent. Si la réponse n'arrive pas
        alors que la requête a pu être traitée (délai dépassé), on consulte le paiement enregistré
        pour cette commande au lieu de conclure à un échec : sinon un paiement réussi pourrait être
        suivi d'une commande annulée.
        """
        unavailable = {"status": "FAILED", "failure_reason": "The payment service is unavailable. Please try again."}
        if not payment_breaker.allow_request():
            # Circuit ouvert : la requête n'est pas envoyée, aucun paiement ne peut avoir eu lieu
            return unavailable
        try:
            async with httpx.AsyncClient(timeout=settings.PAYMENT_TIMEOUT_SECONDS) as client:
                r = await client.post(
                    f"{settings.PAYMENT_SERVICE_URL}/api/v1/payments",
                    json={
                        "order_id": order_id,
                        "amount_cents": amount_cents,
                        "customer_id": customer_id,
                        "customer_email": customer_email,
                        "payment_method": payment_method,
                    },
                )
        except httpx.ConnectError as exc:
            # La requête n'est jamais partie : aucun paiement n'a pu être enregistré
            payment_breaker.record_failure()
            logger.error("Payment service unreachable for order %s: %s", order_id, exc)
            return unavailable
        except httpx.HTTPError as exc:
            # Délai dépassé : le paiement a pu passer, ce n'est pas compté comme une panne
            logger.warning("No payment response for order %s (%s); checking the recorded payment", order_id, exc)
            return await self.lookup_payment(order_id, access_token)

        if r.status_code >= 500:
            payment_breaker.record_failure()
        else:
            payment_breaker.record_success()

        if r.status_code >= 400:
            logger.error("Payment rejected for order %s: %s %s", order_id, r.status_code, r.text)
            return {"status": "FAILED", "failure_reason": r.text}
        return r.json()

    async def lookup_payment(self, order_id: int, access_token: str | None) -> dict:
        """Statut du paiement enregistré pour la commande (SUCCEEDED / FAILED), ou UNKNOWN."""
        if not access_token:
            return {"status": "UNKNOWN"}
        headers = {"Authorization": f"Bearer {access_token}"}
        for attempt in range(settings.PAYMENT_LOOKUP_ATTEMPTS):
            if attempt:
                await asyncio.sleep(settings.PAYMENT_LOOKUP_DELAY_SECONDS)
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    r = await client.get(
                        f"{settings.PAYMENT_SERVICE_URL}/api/v1/payments/order/{order_id}", headers=headers
                    )
            except httpx.HTTPError as exc:
                logger.warning("Payment lookup failed for order %s: %s", order_id, exc)
                continue
            if r.status_code == 200 and r.json().get("status") in ("SUCCEEDED", "FAILED"):
                return r.json()
            if r.status_code not in (200, 404):
                logger.warning("Payment lookup for order %s returned %s", order_id, r.status_code)
        # Toujours rien d'enregistré après plusieurs essais : statut inconnu, rien n'est libéré à tort
        logger.error("Payment status of order %s could not be determined", order_id)
        return {"status": "UNKNOWN"}


payment_client = PaymentClient()


class RefundError(Exception):
    pass


async def refund_order_payment(
    order_id: int, access_token: str, reason: str, only_if_paid: bool = False
) -> dict | None:
    """Rembourse le paiement d'une commande (GET /payments/order/{id} puis POST /refund).

    Lève RefundError si le paiement est introuvable ou si le remboursement échoue.
    Avec only_if_paid (commande encore en attente), ne fait rien s'il n'y a pas de paiement réussi.
    """
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(f"{settings.PAYMENT_SERVICE_URL}/api/v1/payments/order/{order_id}", headers=headers)
            if only_if_paid and (r.status_code == 404 or (r.status_code == 200 and r.json().get("status") != "SUCCEEDED")):
                return None
            if r.status_code != 200:
                raise RefundError(f"payment lookup failed: {r.status_code} {r.text}")
            payment = r.json()
            if payment.get("status") == "REFUNDED":
                return payment  # déjà remboursé : idempotent
            r = await client.post(
                f"{settings.PAYMENT_SERVICE_URL}/api/v1/payments/{payment['id']}/refund",
                json={"reason": reason},
                headers=headers,
            )
            if r.status_code != 201:
                raise RefundError(f"refund failed: {r.status_code} {r.text}")
            return r.json()
    except httpx.HTTPError as exc:
        raise RefundError(f"payment service unreachable: {exc}") from exc
