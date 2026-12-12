from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BASE_DIR / ".env"), extra="ignore")

    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'app.db'}"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    jwt_secret: str = "change-me-in-production"
    jwt_expire_hours: int = 168


settings = Settings()
