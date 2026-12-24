from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

APP_VERSION = "0.9.0"
DEFAULT_JWT_SECRET = "change-me-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BASE_DIR / ".env"), extra="ignore")

    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'app.db'}"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    # dev | production。production 下禁止使用默认 JWT 密钥（见 main.py 启动校验）
    app_env: str = "dev"
    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_expire_hours: int = 168
    # 是否开放自助注册；生产环境可设为 false
    allow_register: bool = True
    # 允许跨域的前端来源，逗号分隔；前端经 Vite 代理访问时同源，不依赖 CORS
    cors_origins: str = "http://127.0.0.1:5174,http://localhost:5174"
    # 登录失败限流：窗口内同一 登录名+IP 最多失败次数
    login_max_failures: int = 5
    login_window_seconds: int = 300

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()


def check_security_settings() -> None:
    """生产环境缺少安全配置时拒绝启动，避免带着可伪造令牌的默认密钥上线。"""
    if settings.app_env.lower() == "production" and settings.jwt_secret == DEFAULT_JWT_SECRET:
        raise RuntimeError("APP_ENV=production 时必须通过环境变量 JWT_SECRET 设置自定义密钥")
