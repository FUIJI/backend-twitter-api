from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "Twitter API Backend"
    APP_VERSION: str = "1.1.0"
    LOG_LEVEL: str = "INFO"

    TWITTER_BEARER_TOKEN: str = ""
    X_API_BASE_URL: str = "https://api.x.com/2"
    X_API_TIMEOUT: float = 10.0


settings = Settings()
