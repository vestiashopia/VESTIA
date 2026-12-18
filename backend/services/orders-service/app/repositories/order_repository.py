from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.order import Order
from app.models.order_item import OrderItem


class OrderRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_order(
        self,
        customer_id: int,
        items_data: list[dict],
        shipping_address: dict | None = None,
    ) -> Order:
        subtotal = sum(d["unit_price_cents"] * d["quantity"] for d in items_data)
        shipping = 0 if subtotal >= 15000 else 800  # free above 150 EUR
        total = subtotal + shipping

        order = Order(
            customer_id=customer_id,
            status="PENDING_PAYMENT",
            subtotal_cents=subtotal,
            shipping_cents=shipping,
            total_cents=total,
            currency="EUR",
            shipping_address=shipping_address,
        )
        self.db.add(order)
        await self.db.flush()

        for d in items_data:
            item = OrderItem(
                order_id=order.id,
                product_id=d["product_id"],
                quantity=d["quantity"],
                unit_price_cents=d["unit_price_cents"],
                sku=d.get("sku"),
                product_name_snapshot=d.get("product_name"),
                size_snapshot=d.get("size"),
                color_snapshot=d.get("color"),
                line_total_cents=d["unit_price_cents"] * d["quantity"],
            )
            self.db.add(item)

        await self.db.flush()
        return order

    async def list_all_orders(self, status: str | None, limit: int) -> list[tuple[Order, str | None]]:
        """Toutes les commandes (vue staff), les plus anciennes d'abord : on prépare dans l'ordre d'arrivée."""
        from app.models.customer import Customer

        query = (
            select(Order, Customer.email)
            .options(selectinload(Order.items))
            .outerjoin(Customer, Customer.id == Order.customer_id)
        )
        if status:
            query = query.where(Order.status == status).order_by(Order.created_at.asc())
        else:
            query = query.order_by(Order.created_at.desc())
        result = await self.db.execute(query.limit(limit))
        return [(order, email) for order, email in result.all()]

    async def count_by_status(self) -> dict[str, int]:
        from sqlalchemy import func

        result = await self.db.execute(select(Order.status, func.count()).group_by(Order.status))
        return {status: count for status, count in result.all()}

    async def get_order(self, order_id: int) -> Order | None:
        result = await self.db.execute(
            select(Order).options(selectinload(Order.items)).where(Order.id == order_id)
        )
        return result.scalar_one_or_none()

    async def list_orders(self, customer_id: int) -> list[Order]:
        result = await self.db.execute(
            select(Order)
            .where(Order.customer_id == customer_id)
            .order_by(Order.created_at.desc())
        )
        return list(result.scalars().all())

    async def update_status(self, order: Order, status: str) -> Order:
        order.status = status
        await self.db.flush()
        return order
