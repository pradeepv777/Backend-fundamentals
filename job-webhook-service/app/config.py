from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5435/job_service"
    TEST_DATABASE_URL: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5435/job_service_test"
    )
    REDIS_URL: str = "redis://localhost:6380/0"
    TEST_REDIS_URL: str = "redis://localhost:6380/1"
    WEBHOOK_SECRET: str = "dev-webhook-secret-change-in-production"


settings = Settings()
