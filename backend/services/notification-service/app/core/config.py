from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://localhost/neondb"
    JWT_SECRET: str = "change_me_in_production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "vestia-auth"
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@vestia.com"
    SMTP_FROM_NAME: str = "VESTIA"
    # Liens des e-mails (boutique) et origine des photos produits jointes aux e-mails (gateway)
    FRONTEND_URL: str = "http://localhost:8443"
    ASSET_BASE_URL: str = "http://api-gateway"

    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:29092"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
