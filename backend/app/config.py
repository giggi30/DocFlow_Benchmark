from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Configurazione centralizzata caricata esclusivamente dal backend."""

    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR / ".env"), str(ROOT_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    usd_to_eur_rate: float = 0.92
    local_adapter_urls: dict[str, str] = {}
    database_path: str = "./data/docflow_benchmark.db"
    upload_dir: str = "./data/uploads"
    openrouter_timeout_seconds: float = 60.0
    openrouter_generation_retries: int = 4
    openrouter_site_url: str = "http://localhost:5173"
    openrouter_app_name: str = "DocFlow Benchmark Suite"
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]

    @field_validator("local_adapter_urls", mode="before")
    @classmethod
    def parse_local_urls(cls, value: Any) -> dict[str, str]:
        if value is None or value == "":
            return {}
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                return parsed if isinstance(parsed, dict) else {}
            except json.JSONDecodeError:
                return {}
        return dict(value) if isinstance(value, dict) else {}

    @property
    def resolved_db_path(self) -> Path:
        p = Path(self.database_path)
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    @property
    def resolved_upload_dir(self) -> Path:
        p = Path(self.upload_dir)
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    @property
    def has_openrouter_key(self) -> bool:
        return bool(self.openrouter_api_key and self.openrouter_api_key.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
