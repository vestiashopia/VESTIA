class PaymentServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class PaymentNotFoundError(PaymentServiceError):
    def __init__(self, payment_id: int):
        super().__init__(f"Payment {payment_id} not found", 404)


class PaymentAlreadyProcessedError(PaymentServiceError):
    def __init__(self, payment_id: int):
        super().__init__(f"Payment {payment_id} already processed", 409)


class RefundNotAllowedError(PaymentServiceError):
    def __init__(self, payment_id: int, reason: str):
        super().__init__(f"Refund not allowed for payment {payment_id}: {reason}", 422)
