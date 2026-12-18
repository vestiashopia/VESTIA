class OrdersServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code


class CartNotFoundError(OrdersServiceError):
    def __init__(self, cart_id: int):
        super().__init__(f"Cart {cart_id} not found", 404)


class CartItemNotFoundError(OrdersServiceError):
    def __init__(self, item_id: int):
        super().__init__(f"Cart item {item_id} not found", 404)


class EmptyCartError(OrdersServiceError):
    def __init__(self):
        super().__init__("Cannot create order from an empty cart")


class OrderNotFoundError(OrdersServiceError):
    def __init__(self, order_id: int):
        super().__init__(f"Order {order_id} not found", 404)


class ProductUnavailableError(OrdersServiceError):
    def __init__(self, product_id: int):
        super().__init__(f"Product {product_id} is currently unavailable", 409)


class InvalidVariantError(OrdersServiceError):
    def __init__(self, product_id: int, sku: str):
        super().__init__(f"Variant {sku} does not exist for product {product_id}", status_code=400)


class StockReservationError(OrdersServiceError):
    def __init__(self, product_id: int):
        super().__init__(f"Not enough stock for product {product_id}", 409)


class PaymentFailedError(OrdersServiceError):
    def __init__(self, order_id: int, reason: str | None = None):
        # Le motif du prestataire (ex. « Your card was declined. ») est montré au client
        super().__init__(reason or f"Payment failed for order {order_id}", 402)


class PaymentPendingError(OrdersServiceError):
    def __init__(self, order_id: int):
        super().__init__(
            f"We could not confirm your payment yet. Order #{order_id} is pending: "
            "check its status in your account before ordering again.",
            503,
        )


class OrderCancellationError(OrdersServiceError):
    def __init__(self, order_id: int, reason: str):
        super().__init__(f"Cannot cancel order {order_id}: {reason}", 409)


class OrderShippingError(OrdersServiceError):
    def __init__(self, order_id: int, status: str):
        super().__init__(f"Order {order_id} cannot be shipped: status is {status} (expected CONFIRMED)", 409)


class DependencyUnavailableError(OrdersServiceError):
    def __init__(self, service: str):
        super().__init__(f"{service} service is unavailable, please retry later", 503)


class RefundFailedError(OrdersServiceError):
    def __init__(self, order_id: int):
        super().__init__(f"Refund failed for order {order_id}; the order was not cancelled", 502)
