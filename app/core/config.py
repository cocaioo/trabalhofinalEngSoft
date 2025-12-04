import os
from functools import lru_cache


class Settings:
    secret_key: str = os.getenv("SECRET_KEY", "super-secret-change-me")
    algorithm: str = "HS256"
    access_token_expire_minutes: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "480"))

    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./votacao.db")
    database_apuracao_url: str | None = os.getenv("DATABASE_APURACAO_URL")

    rabbitmq_url: str | None = os.getenv("RABBITMQ_URL")
    vote_queue_name: str = os.getenv("VOTE_QUEUE_NAME", "fila_intencoes_voto")


@lru_cache
def get_settings() -> Settings:
    return Settings()
