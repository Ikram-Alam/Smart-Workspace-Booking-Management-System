from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./dev.db"
    SECRET_KEY: str = "local-development-secret"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
