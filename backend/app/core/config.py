"""集中读取学习服务的运行配置，供本机开发和容器启动共用。"""

from typing import Literal
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "LinguaFlow API"
    database_url: str = "sqlite:///./data/linguaflow.db"
    library_base_url: str = "http://127.0.0.1:8765"
    default_user_id: str = "local-user"
    cookie_secure: bool = False
    monitor_credential: SecretStr = SecretStr("")
    monitor_database: str = "./data/reader-monitor.sqlite3"
    avatar_minio_endpoint: str = ""
    avatar_minio_user: str = ""
    avatar_minio_password: SecretStr = SecretStr("")
    avatar_minio_tls: bool = True
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: Literal["ssl", "starttls", "local"] = "starttls"
    smtp_from: str = ""
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    deepseek_timeout: float = 60
    deepseek_max_tool_rounds: int = 6
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
