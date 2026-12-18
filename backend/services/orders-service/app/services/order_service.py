import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.catalog_client import catalog_client, find_variant
from app.clients.notification_client import notification_client
from app.clients.payment_client import RefundError, payment_client, refund_order_payment
from app.clients.stock_client import stock_client
from app.events.kafka_producer import publish_event
from app.exceptions.business import (
    EmptyCartError,
    OrderCancellationError,
    OrderShippingError,
    OrderNotFoundError,
    PaymentFailedError,
    PaymentPendingError,
    ProductUnavailableError,
    RefundFailedError,
    StockReservationError,
)
from app.models.order import Order
from app.repositories.cart_repository import CartRepository
from app.repositories.order_repository import OrderRepository

logger = logging.getLogger(__name__)


class OrderService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.cart_repo = CartRepository(db)
        self.order_repo = OrderRepository(db)

    async def create_order(
        self,
        customer_id: int,
        access_token: str,
        shipping_address: dict | None = None,
        customer_email: str | None = None,
        payment_method: dict | None = None,
    ) -> Order:
        """Saga: get cart → get prices → reserve stock → create order → pay → confirm (or rollback)."""
        # 1. Get active cart
        cart = await self.cart_repo.get_active_cart(customer_id)
        if cart is None or not cart.items:
            raise EmptyCartError()

        # 2. Get product details from Catalogue for each item
        items_data = []
        reserved: list[tuple[int, int]] = []  # (product_id, quantity)
        images: dict[int, str | None] = {}  # photo principale de chaque produit, pour l'e-mail

        for cart_item in cart.items:
            product = await catalog_client.get_product(cart_item.product_id)
            if product is None or product.get("price_cents") is None:
                # Jamais de prix inventé : un produit inconnu bloque la commande.
                raise ProductUnavailableError(cart_item.product_id)

            images[cart_item.product_id] = product.get("image")
            sku = cart_item.sku or product.get("sku", "")
            variant = find_variant(product, cart_item.sku) or {}
            items_data.append({
                "product_id": cart_item.product_id,
                "quantity": cart_item.quantity,
                "unit_price_cents": product["price_cents"],
                "sku": sku,
                "product_name": product.get("name"),
                "size": variant.get("size") or product.get("size"),
                "color": variant.get("color") or product.get("color"),
            })

        # 3. Reserve stock for each item
        try:
            for d in items_data:
                if not await stock_client.reserve_stock(d["product_id"], d["quantity"], access_token):
                    raise StockReservationError(d["product_id"])
                reserved.append((d["product_id"], d["quantity"]))
        except Exception:
            # Saga rollback : on libère ce qui a déjà été réservé
            await self._release_all(reserved, access_token)
            raise

        # 4. Create order in PENDING_PAYMENT
        order = await self.order_repo.create_order(
            customer_id=customer_id,
            items_data=items_data,
            shipping_address=shipping_address,
        )
        await self.db.commit()
        order = await self.order_repo.get_order(order.id)
        await self._publish_order("ORDER_CREATED", order, customer_id)

        # 5. Call Payment service
        pay_result = await payment_client.process_payment(
            order_id=order.id,
            amount_cents=order.total_cents,
            customer_id=customer_id,
            customer_email=customer_email,
            payment_method=payment_method,
            access_token=access_token,
        )

        # 6a. Statut inconnu (pas de réponse, rien de vérifiable) : on ne libère rien et on ne
        # rembourse rien à l'aveugle ; la commande reste en attente, le client peut l'annuler.
        if pay_result.get("status") == "UNKNOWN":
            # Les pièces sont dans la commande en attente : le panier est clos pour éviter
            # qu'une seconde commande identique soit passée par erreur.
            await self.cart_repo.mark_converted(cart)
            await self.db.commit()
            raise PaymentPendingError(order.id)

        # 6. If payment failed → Saga rollback (release stock, mark PAYMENT_FAILED)
        if pay_result.get("status") != "SUCCEEDED":
            await self._release_all(reserved, access_token)
            await self.order_repo.update_status(order, "PAYMENT_FAILED")
            await self.db.commit()
            await self._publish_order("ORDER_CANCELLED", order, customer_id)
            await self._notify(
                customer_email, "PAYMENT_FAILED", order.id,
                f"Paiement refusé pour la commande #{order.id}",
                f"Le paiement de votre commande #{order.id} a échoué. Aucun montant n'a été débité.",
                details=self._order_details(order, images, payment_method),
            )
            raise PaymentFailedError(order.id, pay_result.get("failure_reason"))

        # 7. Payment succeeded → CONFIRMED, mark cart as converted
        await self.order_repo.update_status(order, "CONFIRMED")
        await self.cart_repo.mark_converted(cart)
        await self.db.commit()
        await self._publish_order("ORDER_CONFIRMED", order, customer_id)

        await self._notify(
            customer_email, "ORDER_CONFIRMED", order.id,
            f"Commande #{order.id} confirmée",
            f"Merci pour votre commande #{order.id} d'un montant de {order.total_cents / 100:.2f} €.",
            details=self._order_details(order, images, payment_method),
        )
        return await self.order_repo.get_order(order.id)

    async def get_order(self, order_id: int, customer_id: int) -> Order:
        order = await self.order_repo.get_order(order_id)
        if order is None or order.customer_id != customer_id:
            raise OrderNotFoundError(order_id)
        return order

    async def cancel_order(
        self,
        order_id: int,
        customer_id: int,
        access_token: str,
        customer_email: str | None = None,
    ) -> Order:
        order = await self.order_repo.get_order(order_id)
        if order is None or order.customer_id != customer_id:
            raise OrderNotFoundError(order_id)

        if order.status not in ("CONFIRMED", "PENDING_PAYMENT"):
            raise OrderCancellationError(order_id, f"status is {order.status}")

        refunded = False
        # Commande payée (ou en attente dont le paiement a peut-être réussi) : on rembourse
        # d'abord ; si ça échoue, on n'annule pas.
        try:
            refund = await refund_order_payment(
                order.id, access_token, reason="Order cancelled by customer",
                only_if_paid=order.status == "PENDING_PAYMENT",
            )
            refunded = refund is not None
        except RefundError as exc:
            logger.error("Refund failed for order %s: %s", order.id, exc)
            raise RefundFailedError(order.id) from exc

        await self._release_all([(item.product_id, item.quantity) for item in order.items], access_token)

        await self.order_repo.update_status(order, "CANCELLED")
        await self.db.commit()
        await self._publish_order("ORDER_CANCELLED", order, customer_id)

        await self._notify(
            customer_email, "ORDER_CANCELLED", order.id,
            f"Commande #{order.id} annulée",
            f"Votre commande #{order.id} a bien été annulée."
            + (f" Le remboursement de {order.total_cents / 100:.2f} € a été effectué." if refunded else ""),
            details={**self._order_details(order, await self._product_images(order)), "refunded": refunded},
        )
        return await self.order_repo.get_order(order.id)

    # ── Préparation des commandes (staff) ──────────────────────────────────────
    async def list_all_orders(self, status: str | None = None, limit: int = 100):
        rows = await self.order_repo.list_all_orders(status, limit)
        counts = await self.order_repo.count_by_status()
        return rows, counts

    async def ship_order(self, order_id: int, tracking_number: str | None = None) -> tuple[Order, str | None]:
        """CONFIRMED → SHIPPED. Le client est prévenu ; une commande expédiée ne peut plus être annulée."""
        from datetime import datetime, timezone

        from app.models.customer import Customer

        order = await self.order_repo.get_order(order_id)
        if order is None:
            raise OrderNotFoundError(order_id)
        if order.status != "CONFIRMED":
            raise OrderShippingError(order_id, order.status)

        order.tracking_number = tracking_number or None
        order.shipped_at = datetime.now(timezone.utc)
        await self.order_repo.update_status(order, "SHIPPED")
        await self.db.commit()
        customer = await self.db.get(Customer, order.customer_id)
        email = customer.email if customer else None

        await self._publish_order("ORDER_SHIPPED", order, order.customer_id)
        await self._notify(
            email, "ORDER_SHIPPED", order.id,
            f"Commande #{order.id} expédiée",
            f"Votre commande #{order.id} a été expédiée."
            + (f" Numéro de suivi : {order.tracking_number}." if order.tracking_number else ""),
            details=self._order_details(order, await self._product_images(order)),
        )
        return await self.order_repo.get_order(order.id), email

    async def list_orders(self, customer_id: int) -> list[Order]:
        return await self.order_repo.list_orders(customer_id)

    @staticmethod
    async def _release_all(items: list[tuple[int, int]], access_token: str) -> None:
        for product_id, quantity in items:
            await stock_client.release_stock(product_id, quantity, access_token)

    @staticmethod
    async def _notify(
        customer_email: str | None, type: str, order_id: int, subject: str, body: str, details: dict | None = None,
    ) -> None:
        if customer_email:
            await notification_client.notify(customer_email, type, subject, body, order_id, details)

    @staticmethod
    async def _product_images(order) -> dict[int, str | None]:
        """Photo de chaque produit de la commande (best effort : sans catalogue, l'e-mail part sans photo)."""
        images: dict[int, str | None] = {}
        for item in order.items or []:
            if item.product_id in images:
                continue
            try:
                product = await catalog_client.get_product(item.product_id)
            except Exception as exc:  # noqa: BLE001 — une photo d'e-mail ne bloque jamais une commande
                logger.warning("No email photo for product %s: %s", item.product_id, exc)
                product = None
            images[item.product_id] = (product or {}).get("image")
        return images

    @staticmethod
    def _order_details(order, images: dict[int, str | None], payment_method: dict | None = None) -> dict:
        """Contenu de l'e-mail de commande (articles, adresse, totaux) envoyé à notification-service."""
        def iso(value):
            return value.isoformat() if hasattr(value, "isoformat") else value

        return {
            "order_id": order.id,
            "status": order.status,
            "created_at": iso(getattr(order, "created_at", None)),
            "shipped_at": iso(getattr(order, "shipped_at", None)),
            "tracking_number": getattr(order, "tracking_number", None),
            "currency": getattr(order, "currency", None) or "EUR",
            "subtotal_cents": getattr(order, "subtotal_cents", None),
            "shipping_cents": getattr(order, "shipping_cents", None),
            "total_cents": order.total_cents,
            "shipping_address": getattr(order, "shipping_address", None),
            "payment": {"brand": payment_method.get("brand"), "last4": payment_method.get("last4")}
            if payment_method else None,
            "items": [
                {
                    "product_id": item.product_id,
                    "name": getattr(item, "product_name_snapshot", None),
                    "color": getattr(item, "color_snapshot", None),
                    "size": getattr(item, "size_snapshot", None),
                    "quantity": item.quantity,
                    "line_total_cents": getattr(item, "line_total_cents", None)
                    or item.unit_price_cents * item.quantity,
                    "image": images.get(item.product_id),
                }
                for item in (order.items or [])
            ],
        }

    @staticmethod
    async def _publish_order(event_type: str, order, customer_id: int) -> None:
        """Format attendu par data/spark/jobs/stream_orders.py."""
        await publish_event(
            "orders",
            event_type,
            {
                "order_id": order.id,
                "customer_id": customer_id,
                "total_cents": order.total_cents,
                "item_count": sum(item.quantity for item in (order.items or [])),
                "status": order.status,
                # Détail par produit : ventes et taux de conversion calculés par Spark
                "items": [
                    {
                        "product_id": item.product_id,
                        "quantity": item.quantity,
                        "line_total_cents": item.unit_price_cents * item.quantity,
                    }
                    for item in (order.items or [])
                ],
            },
            key=order.id,
        )
