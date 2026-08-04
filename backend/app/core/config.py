"""Application settings for CardVault."""

from functools import lru_cache
from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CardVault"
    app_version: str = "0.1.0"
    app_description: str = (
        "CardVault is a sports card collection manager for tracking baseball, "
        "basketball, and future sports collections."
    )
    debug: bool = True

    database_url: str = "sqlite:///./cardvault.db"

    # Local Vite frontend origins
    cors_origins: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    default_page_limit: int = 50
    max_page_limit: int = 100

    # Provider selection — auto prefers CardSight when configured.
    catalog_provider: str = "auto"
    pricing_provider: str = "cardsight"

    # CardSight (never commit real keys)
    cardsight_api_key: Optional[str] = None
    cardsight_base_url: str = "https://api.cardsight.ai"
    cardsight_timeout_seconds: float = 15.0
    cardsight_monthly_call_budget: int = 650
    cardsight_search_cache_hours: int = 24
    cardsight_card_cache_days: int = 30
    cardsight_price_refresh_hours: int = 24
    cardsight_max_automatic_retries: int = 0
    # Release-card search cache: hits stay warm; empty results expire sooner.
    cardsight_release_card_cache_days: int = 60
    cardsight_release_card_empty_cache_hours: int = 24

    # Local media (card front images)
    media_root: str = "./data/uploads"
    media_url_prefix: str = "/media"
    max_image_upload_bytes: int = 10 * 1024 * 1024

    # Checklist file uploads (XLSX/CSV) — local-only, never CardSight
    checklist_upload_max_bytes: int = 10 * 1024 * 1024
    checklist_upload_max_rows: int = 50_000
    checklist_upload_max_columns: int = 100
    checklist_upload_max_sheets: int = 30
    checklist_upload_token_ttl_seconds: int = 3600
    checklist_upload_dir: str = "./data/checklist_uploads"

    # Master-list interpretation: deterministic | hybrid
    # AI is optional — when no provider/key is set, hybrid falls back to deterministic.
    master_list_interpreter: str = "deterministic"
    master_list_ai_provider: Optional[str] = None  # openai | openai_compatible | mock
    master_list_ai_model: Optional[str] = None
    master_list_ai_api_key: Optional[str] = None
    master_list_ai_base_url: str = "https://api.openai.com/v1"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
