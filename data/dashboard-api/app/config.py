from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "vestia-admin"
    MINIO_SECRET_KEY: str = "vestia-secret-2024"
    MINIO_SECURE: bool = False

    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:29092"

    JWT_SECRET: str = "change_me_in_production"
    JWT_ISSUER: str = "vestia-auth"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
