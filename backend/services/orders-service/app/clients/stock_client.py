import logging

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_fixed

from app.clients.breakers import stock_breaker
from app.core.config import settings
from app.exceptions.business import DependencyUnavailableError

logger = logging.getLogger(__name__)

# Contrat du stock-service (Spring Boot) :
#   GET  /api/v1/inventory/products/{productId} -> {"productId", "warehouseId", "quantity"}
#   POST /api/v1/inventory/reserve  {"productId", "quantity"} -> 200 | 409 stock insuffisant | 404
#   POST /api/v1/inventory/release  {"productId", "quantity"} -> 200 | 404
# reserve/release exigent le JWT du client, transmis tel quel.


def _auth_headers(access_token: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"} if access_token else {}


class StockClient:
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_fixed(0.5),
        retry=retry_if_exception_type(httpx.TransportError),
        reraise=True,
    )
    async def _get_quantity(self, product_id: int) -> int | None:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{settings.STOCK_SERVICE_URL}/api/v1/inventory/products/{product_id}")
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return int(r.json().get("quantity", 0))

    async def check_availability(self, product_id: int, quantity: int) -> bool:
        if not stock_breaker.allow_request():
            raise DependencyUnavailableError("Stock")
        try:
            available = await self._get_quantity(product_id)
        except httpx.HTTPError as exc:
            stock_breaker.record_failure()
            logger.error("Stock lookup failed for product %s: %s", product_id, exc)
            raise DependencyUnavailableError("Stock") from exc
        stock_breaker.record_success()
        return available is not None and available >= quantity

    async def _move(self, action: str, product_id: int, quantity: int, access_token: str | None) -> httpx.Response:
        # Pas de retry : une réservation n'est pas idempotente.
        # La compensation (release) passe même circuit ouvert : un rollback de saga doit toujours être tenté.
        if action != "release" and not stock_breaker.allow_request():
            raise DependencyUnavailableError("Stock")
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.post(
                    f"{settings.STOCK_SERVICE_URL}/api/v1/inventory/{action}",
                    json={"productId": product_id, "quantity": quantity},
                    headers=_auth_headers(access_token),
                )
        except httpx.HTTPError as exc:
            stock_breaker.record_failure()
            logger.error("Stock %s failed for product %s: %s", action, product_id, exc)
            raise DependencyUnavailableError("Stock") from exc
        if r.status_code >= 500:
            stock_breaker.record_failure()
        else:
            stock_breaker.record_success()
        return r

    async def reserve_stock(self, product_id: int, quantity: int, access_token: str | None) -> bool:
        """True si réservé ; False si stock insuffisant ou produit sans stock."""
        r = await self._move("reserve", product_id, quantity, access_token)
        if r.status_code == 200:
            return True
        if r.status_code in (404, 409):
            return False
        logger.error("Unexpected stock reserve response %s: %s", r.status_code, r.text)
        raise DependencyUnavailableError("Stock")

    async def release_stock(self, product_id: int, quantity: int, access_token: str | None) -> bool:
        """Compensation : ne lève jamais, pour ne pas bloquer un rollback de saga."""
        try:
            r = await self._move("release", product_id, quantity, access_token)
        except DependencyUnavailableError:
            return False
        if r.status_code != 200:
            logger.error("Stock release failed for product %s: %s %s", product_id, r.status_code, r.text)
        return r.status_code == 200


stock_client = StockClient()
