from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://ptm:ptm_dev@localhost:5432/ptm"
    secret_key: str = ""
    data_encryption_key: str = ""
    public_web_url: str = "http://localhost:5173"
    upload_dir: str = "./uploads"
    max_upload_mb: int = 5

    telegram_bot_token: str = ""
    telegram_bot_username: str = ""
    telegram_channel_id: str = ""
    telegram_admin_group_id: str = ""
    telegram_webhook_secret: str = ""
    telegram_webhook_url: str = ""
    admin_telegram_ids: str = ""

    access_token_hours: int = 12
    rate_limit_enabled: bool = True

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def admin_ids(self) -> set[int]:
        return {int(x) for x in self.admin_telegram_ids.replace(" ", "").split(",") if x}

    @property
    def telegram_configured(self) -> bool:
        return bool(self.telegram_bot_token)

    def validate_for_startup(self) -> None:
        if len(self.secret_key) < 32:
            raise RuntimeError("SECRET_KEY must be set (at least 32 characters)")
        if not self.data_encryption_key:
            raise RuntimeError("DATA_ENCRYPTION_KEY must be set (a Fernet key)")
        if self.is_production and not self.public_web_url.startswith("https://"):
            raise RuntimeError("PUBLIC_WEB_URL must use https in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
