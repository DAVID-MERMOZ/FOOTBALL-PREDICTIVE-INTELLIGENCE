from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    timezone: str = "UTC"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    database_url: str = ""
    football_collector_provider: str = ""
    football_collector_api_key: str = ""
    odds_provider: str = ""
    odds_api_key: str = ""
    system_provider: str = ""
    system_api_url: str = ""
    system_api_key: str = ""
    api_football_key: str = ""
    fpi_live_poll_seconds: int = 1200
    fpi_result_check_interval_seconds: int = 43200
    football_data_token: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""


settings = Settings()
