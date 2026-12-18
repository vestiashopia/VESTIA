from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.catalog_client import catalog_client, find_variant
from app.clients.stock_client import stock_client
from app.events.kafka_producer import publish_event
from app.exceptions.business import (
    CartItemNotFoundError,
    CartNotFoundError,
    InvalidVariantError,
    ProductUnavailableError,
)
from app.models.cart import Cart
from app.models.cart_item import CartItem
from app.repositories.cart_repository import CartRepository


class CartService:
    def __init__(self, db: AsyncSession):
        self.repo = CartRepository(db)

    async def get_cart(self, customer_id: int) -> Cart:
        cart = await self.repo.get_or_create_active_cart(customer_id)
        return cart

    async def add_item(self, customer_id: int, product_id: int, sku: str | None, quantity: int) -> CartItem:
        if sku:
            # Le SKU désigne la variante choisie (taille + couleur) : il doit exister dans le catalogue
            product = await catalog_client.get_product(product_id)
            if product is None:
                raise ProductUnavailableError(product_id)
            if find_variant(product, sku) is None:
                raise InvalidVariantError(product_id, sku)
        if not await stock_client.check_availability(product_id, quantity):
            raise ProductUnavailableError(product_id)
        cart = await self.repo.get_or_create_active_cart(customer_id)
        item = await self.repo.add_item(cart, product_id, sku, quantity)
        await _publish_click("ADD_TO_CART", product_id, customer_id, quantity)
        return item

    async def update_item(self, customer_id: int, item_id: int, quantity: int) -> CartItem:
        cart = await self.repo.get_active_cart(customer_id)
        if cart is None:
            raise CartNotFoundError(0)
        item = await self.repo.get_item(item_id)
        if item is None or item.cart_id != cart.id:
            raise CartItemNotFoundError(item_id)
        if not await stock_client.check_availability(item.product_id, quantity):
            raise ProductUnavailableError(item.product_id)
        return await self.repo.update_item_quantity(item, quantity)

    async def remove_item(self, customer_id: int, item_id: int) -> None:
        cart = await self.repo.get_active_cart(customer_id)
        if cart is None:
            raise CartNotFoundError(0)
        item = await self.repo.get_item(item_id)
        if item is None or item.cart_id != cart.id:
            raise CartItemNotFoundError(item_id)
        await self.repo.remove_item(item)
        await _publish_click("REMOVE_FROM_CART", item.product_id, customer_id, item.quantity)


async def _publish_click(action: str, product_id: int, customer_id: int, quantity: int) -> None:
    """Format attendu par data/spark/jobs/stream_clicks.py (product_id en texte)."""
    await publish_event(
        "clicks",
        action,
        {"product_id": str(product_id), "customer_id": customer_id, "page": "cart", "action": action, "quantity": quantity},
        key=product_id,
    )
