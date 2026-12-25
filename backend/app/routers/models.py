from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.adapters.base import AdapterError
from app.adapters.openrouter import SUGGESTED_MODELS, OpenRouterAdapter
from app.config import get_settings

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("/status")
async def get_config_status() -> dict[str, Any]:
    """Ritorna lo stato backend senza esporre mai il valore di OPENROUTER_API_KEY."""
    s = get_settings()
    return {
        "has_openrouter_key": s.has_openrouter_key,
        "openrouter_base_url": s.openrouter_base_url,
        "usd_to_eur_rate": s.usd_to_eur_rate,
        "local_adapters_configured": list(s.local_adapter_urls.keys()),
        "phase": "phase_1",
    }


@router.get("")
async def list_available_models(
    task: str | None = Query(default=None),
    refresh: bool = Query(default=False),
    include_live: bool = Query(default=False),
) -> dict[str, Any]:
    settings = get_settings()
    suggested: list[dict[str, Any]] = []
    for m in SUGGESTED_MODELS:
        item = dict(m)
        if item.get("is_local"):
            item["local_url_configured"] = item["id"] in settings.local_adapter_urls
        suggested.append(item)

    live_models: list[dict[str, Any]] = []
    live_error: str | None = None
    if include_live or refresh:
        try:
            adapter = OpenRouterAdapter(settings)
            live_models = await adapter.list_models(force_refresh=refresh)
        except AdapterError as exc:
            live_error = str(exc)

    seen = {m["id"] for m in suggested}
    merged = list(suggested)
    for lm in live_models:
        if lm["id"] not in seen:
            merged.append(lm)
            seen.add(lm["id"])

    if task:
        merged = [m for m in merged if task in (m.get("tasks") or [])]

    return {
        "models": merged,
        "live_synced": bool(live_models),
        "live_error": live_error,
        "has_openrouter_key": settings.has_openrouter_key,
    }
