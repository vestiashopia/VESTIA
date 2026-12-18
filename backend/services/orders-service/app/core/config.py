from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://localhost/neondb"
    JWT_SECRET: str = "change_me_in_production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "vestia-auth"
    CATALOG_SERVICE_URL: str = "http://localhost:8082"
    STOCK_SERVICE_URL: str = "http://localhost:8083"
    PAYMENT_SERVICE_URL: str = "http://localhost:8085"
    NOTIFICATION_SERVICE_URL: str = "http://localhost:8087"
    # Le premier paiement après un redémarrage peut être lent (réveil de la base Neon)
    PAYMENT_TIMEOUT_SECONDS: float = 30.0
    PAYMENT_LOOKUP_ATTEMPTS: int = 3
    PAYMENT_LOOKUP_DELAY_SECONDS: float = 2.0

    # Circuit breaker des appels vers catalogue, stock et paiement
    CIRCUIT_FAILURE_THRESHOLD: int = 5
    CIRCUIT_RESET_SECONDS: float = 30.0

    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:29092"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
