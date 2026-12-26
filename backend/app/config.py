import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "twiggy_genie.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    database_url: str = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"

    jwt_secret_key: str = "change-me-in-production-twiggy-genie-dev-secret-key-please-rotate"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    confirmation_ttl_seconds: int = 300
    high_value_threshold_inr: int = 2000

    mcp_server_url: str = f"http://127.0.0.1:{os.getenv('PORT', '8000')}/mcp"

    delivery_avg_speed_kmh: float = 22.0
    delivery_road_factor: float = 1.35
    delivery_pickup_buffer_minutes: int = 5
    delivery_base_fee_inr: int = 30
    delivery_free_above_inr: int = 499

    order_simulator_enabled: bool = True
    order_simulator_step_seconds: int = 12

    llm_provider: str = "gemini"
    llm_temperature: float = 0.2
    llm_timeout_seconds: int = 60

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"

    openrouter_api_key: str = ""
    openrouter_model: str = "google/gemini-2.5-flash"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    dataset_dir: str = str(PROJECT_ROOT / "twiggy_genie_v1")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
