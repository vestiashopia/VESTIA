from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://localhost/neondb"
    JWT_SECRET: str = "change_me_in_production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "vestia-auth"
    ORDERS_SERVICE_URL: str = "http://localhost:8084"

    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:29092"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
