from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    hospital_api_base_url: str = "https://hospital-directory.onrender.com"
    max_csv_rows: int = 20
    request_timeout_seconds: float = 30.0
    max_concurrent_requests: int = 5
    retry_max_attempts: int = 3
    retry_base_delay_seconds: float = 1.0


settings = Settings()
