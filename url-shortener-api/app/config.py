from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5434/url_shortener"
    TEST_DATABASE_URL: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5434/url_shortener_test"
    )
    REDIS_URL: str = "redis://localhost:6379/0"
    TEST_REDIS_URL: str = "redis://localhost:6379/1"
    RATE_LIMIT_REQUESTS: int = 10
    RATE_LIMIT_WINDOW_SECONDS: int = 60
    CACHE_TTL_SECONDS: int = 3600


settings = Settings()
