import logging

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_fixed

from app.clients.breakers import catalog_breaker
from app.core.config import settings
from app.exceptions.business import DependencyUnavailableError

logger = logging.getLogger(__name__)


def _normalize(raw: dict) -> dict:
    """Traduit la réponse du catalogue (clés en français) vers le format interne."""
    attributs = raw.get("attributs") or {}
    variants = [
        {"sku": v.get("sku"), "size": v.get("taille"), "color": v.get("couleur")}
        for v in raw.get("variantes") or []
        if v.get("sku")
    ]
    return {
        "id": raw.get("id_produit"),
        "name": raw.get("nom"),
        "price_cents": raw.get("prix_centimes"),
        "currency": raw.get("devise"),
        "sku": None,  # SKU par défaut ; la variante (taille/couleur) choisie est portée par la ligne de panier
        "size": attributs.get("taille"),
        "color": attributs.get("couleur"),
        "variants": variants,
        # Photo principale (ordre d'affichage du catalogue), utilisée dans les e-mails de commande
        "image": next(
            (img.get("url") for img in sorted(raw.get("images") or [], key=lambda img: img.get("ordre") or 0)
             if img.get("url")),
            None,
        ),
    }


def find_variant(product: dict, sku: str | None) -> dict | None:
    """Variante du produit correspondant au SKU (taille + couleur), ou None."""
    if not sku:
        return None
    return next((v for v in product.get("variants") or [] if v["sku"] == sku), None)


class CatalogClient:
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_fixed(0.5),
        retry=retry_if_exception_type(httpx.TransportError),
        reraise=True,
    )
    async def _fetch(self, product_id: int) -> httpx.Response:
        async with httpx.AsyncClient(timeout=5.0) as client:
            return await client.get(f"{settings.CATALOG_SERVICE_URL}/api/v1/products/{product_id}")

    async def get_product(self, product_id: int) -> dict | None:
        """Renvoie le produit, None s'il n'existe pas ; lève 503 si le catalogue est injoignable."""
        if not catalog_breaker.allow_request():
            raise DependencyUnavailableError("Catalog")
        try:
            r = await self._fetch(product_id)
        except httpx.HTTPError as exc:
            catalog_breaker.record_failure()
            logger.error("Catalog unreachable for product %s: %s", product_id, exc)
            raise DependencyUnavailableError("Catalog") from exc
        if r.status_code >= 500:
            catalog_breaker.record_failure()
        else:
            catalog_breaker.record_success()
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            logger.error("Unexpected catalog response %s: %s", r.status_code, r.text)
            raise DependencyUnavailableError("Catalog")
        return _normalize(r.json())


catalog_client = CatalogClient()
