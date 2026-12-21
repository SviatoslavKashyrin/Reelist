from functools import lru_cache
from typing import Literal, Self

from pydantic import PostgresDsn, computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-secret-key-change-me-in-production"


class Settings(BaseSettings):
    """App settings, read from environment variables and the .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Reelist"
    environment: Literal["local", "test", "production"] = "local"
    debug: bool = False

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "reelist"
    postgres_password: str = "reelist"
    postgres_db: str = "reelist"

    jwt_secret_key: str = DEV_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    tmdb_api_key: str = ""  # empty: work without TMDB

    google_client_id: str = ""  # empty: no Google sign-in

    @model_validator(mode="after")
    def _forbid_dev_secret_in_production(self) -> Self:
        if self.environment == "production" and self.jwt_secret_key == DEV_SECRET:
            raise ValueError("Set JWT_SECRET_KEY for production")
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        return str(
            PostgresDsn.build(
                scheme="postgresql+asyncpg",
                username=self.postgres_user,
                password=self.postgres_password,
                host=self.postgres_host,
                port=self.postgres_port,
                path=self.postgres_db,
            )
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
