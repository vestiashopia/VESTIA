class NotificationServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class NotificationNotFoundError(NotificationServiceError):
    def __init__(self, notification_id: int):
        super().__init__(f"Notification {notification_id} not found", 404)
