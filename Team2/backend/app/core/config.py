from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "LinguaFlow API"
    database_url: str = "sqlite:///./data/linguaflow.db"
    default_user_id: str = "local-user"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    deepseek_timeout: float = 60
    deepseek_max_tool_rounds: int = 6
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
