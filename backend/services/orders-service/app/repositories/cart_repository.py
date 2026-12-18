from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.cart import Cart
from app.models.cart_item import CartItem


class CartRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_active_cart(self, customer_id: int) -> Cart | None:
        result = await self.db.execute(
            select(Cart)
            .options(selectinload(Cart.items))
            .where(Cart.customer_id == customer_id, Cart.status == "ACTIVE")
        )
        return result.scalar_one_or_none()

    async def create_cart(self, customer_id: int) -> Cart:
        cart = Cart(customer_id=customer_id, status="ACTIVE")
        self.db.add(cart)
        await self.db.flush()
        return cart

    async def get_or_create_active_cart(self, customer_id: int) -> Cart:
        cart = await self.get_active_cart(customer_id)
        if cart is None:
            cart = await self.create_cart(customer_id)
            await self.db.refresh(cart)
            result = await self.db.execute(
                select(Cart)
                .options(selectinload(Cart.items))
                .where(Cart.id == cart.id)
            )
            cart = result.scalar_one()
        return cart

    async def add_item(self, cart: Cart, product_id: int, sku: str | None, quantity: int) -> CartItem:
        for item in cart.items:
            if item.product_id == product_id and item.sku == sku:
                item.quantity += quantity
                await self.db.flush()
                await self.db.refresh(item)
                return item
        item = CartItem(cart_id=cart.id, product_id=product_id, sku=sku, quantity=quantity)
        self.db.add(item)
        await self.db.flush()
        await self.db.refresh(item)
        cart.items.append(item)
        return item

    async def get_item(self, item_id: int) -> CartItem | None:
        return await self.db.get(CartItem, item_id)

    async def update_item_quantity(self, item: CartItem, quantity: int) -> CartItem:
        item.quantity = quantity
        await self.db.flush()
        await self.db.refresh(item)
        return item

    async def remove_item(self, item: CartItem) -> None:
        await self.db.delete(item)
        await self.db.flush()

    async def mark_converted(self, cart: Cart) -> None:
        cart.status = "CONVERTED"
        await self.db.flush()
