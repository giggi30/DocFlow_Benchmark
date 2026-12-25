from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class OpenRouterTelemetry(BaseModel):
    """Telemetria obbligatoria catturata a ogni chiamata OpenRouter (sezione 3.2 del piano)."""

    generation_id: str
    model_requested: str
    model_actual: str | None = None
    provider_name: str | None = None
    provider_attempts: list[dict[str, Any]] = Field(default_factory=list)

    # Latenze (ms)
    ttft_ms: float | None = None
    total_latency_ms: float

    # Token
    tokens_prompt: int = 0
    tokens_completion: int = 0
    tokens_reasoning: int = 0
    tokens_cached: int = 0
    tokens_total: int = 0

    # Costi
    cost_usd: float = 0.0
    cost_eur: float = 0.0
    cost_per_1000_eur: float = 0.0
    cache_discount_usd: float = 0.0

    # Audit & riproducibilità
    usd_to_eur_rate: float = 0.92
    endpoint: str | None = None
    generation_lookup_ok: bool = False
    simulated: bool = False
