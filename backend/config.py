from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    dragoncode_base_url: str = Field(
        default="https://dragoncode.codes/gpt-image/v1",
        description="DragonCode GPT-Image API base URL.",
    )
    dragoncode_api_key: str = Field(
        default="",
        description="DragonCode API key with GPT-Image permission.",
    )
    request_timeout_seconds: float = Field(default=60.0, gt=0)
    poll_interval_seconds: float = Field(default=5.0, gt=0)
    wait_timeout_seconds: float = Field(default=300.0, gt=0)
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://127.0.0.1:5500",
            "http://localhost:5500",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ]
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()

