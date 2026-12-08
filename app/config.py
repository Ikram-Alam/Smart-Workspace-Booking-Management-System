import os

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./dev.db"
    SECRET_KEY: str = "local-development-secret"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def validate_vercel_settings(self):
        if os.getenv("VERCEL") == "1":
            if not self.DATABASE_URL.startswith(("postgres://", "postgresql://")):
                raise ValueError("Set DATABASE_URL to a Postgres connection string in Vercel.")
            if self.SECRET_KEY == "local-development-secret":
                raise ValueError("Set SECRET_KEY to a strong, unique value in Vercel.")
        return self


settings = Settings()
