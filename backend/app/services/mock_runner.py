from __future__ import annotations

import uuid
from typing import Any

from app.config import get_settings
from app.schemas.telemetry import OpenRouterTelemetry


def make_sim_telemetry(
    *,
    model_id: str,
    endpoint: str,
    prompt_tokens: int,
    completion_tokens: int,
    reasoning_tokens: int = 0,
    cached_tokens: int = 0,
    ttft_ms: float,
    total_latency_ms: float,
    cost_usd: float,
) -> OpenRouterTelemetry:
    rate = get_settings().usd_to_eur_rate
    cost_eur = round(cost_usd * rate, 8)
    return OpenRouterTelemetry(
        generation_id=f"sim-{uuid.uuid4().hex[:12]}",
        model_requested=model_id,
        model_actual=f"{model_id} (simulated)",
        provider_name="simulated_local",
        provider_attempts=[
            {
                "attempt": 1,
                "endpoint": endpoint,
                "status_code": 200,
                "latency_ms": total_latency_ms,
                "simulated": True,
            }
        ],
        ttft_ms=round(ttft_ms, 2),
        total_latency_ms=round(total_latency_ms, 2),
        tokens_prompt=prompt_tokens,
        tokens_completion=completion_tokens,
        tokens_reasoning=reasoning_tokens,
        tokens_cached=cached_tokens,
        tokens_total=prompt_tokens + completion_tokens,
        cost_usd=cost_usd,
        cost_eur=cost_eur,
        cost_per_1000_eur=round(cost_eur * 1000.0, 4),
        cache_discount_usd=round(cost_usd * 0.12, 8) if cached_tokens else 0.0,
        usd_to_eur_rate=rate,
        endpoint=endpoint,
        generation_lookup_ok=True,
        simulated=True,
    )


def sim_decisions_smoke(
    *,
    model_id: str,
    options: list[str],
) -> tuple[dict[str, Any], OpenRouterTelemetry]:
    winner = "ROUTE_VALIDATION" if "ROUTE_VALIDATION" in options else options[0]
    rem_options = [o for o in options if o != winner]
    win_p = 0.94
    each = round((1.0 - win_p) / len(rem_options), 4) if rem_options else 0.0
    probs = {o: (win_p if o == winner else each) for o in options}
    data = {
        "id": "sim-pending",
        "answers": {
            "route": {
                "type": "choice",
                "choice": winner,
                "probabilities": probs,
            },
            "is_invoice": {
                "type": "noul",
                "noul": 0.98,
            },
        },
    }
    tel = make_sim_telemetry(
        model_id=model_id,
        endpoint="/api/v1/decisions",
        prompt_tokens=295,
        completion_tokens=0,
        reasoning_tokens=0,
        cached_tokens=128,
        ttft_ms=142.0,
        total_latency_ms=142.0,
        cost_usd=0.00009,
    )
    data["id"] = tel.generation_id
    return data, tel


def sim_chat_smoke(
    *,
    model_id: str,
    prompt: str,
) -> tuple[str, OpenRouterTelemetry]:
    content = (
        f"[SIMULATED] Risposta di smoke test dal modello {model_id}. "
        f"Prompt ricevuto ({len(prompt)} caratteri). "
        "Imposta OPENROUTER_API_KEY in backend/.env per eseguire la chiamata streaming live con TTFT reale."
    )
    tel = make_sim_telemetry(
        model_id=model_id,
        endpoint="/api/v1/chat/completions",
        prompt_tokens=max(40, len(prompt) // 4 + 32),
        completion_tokens=68,
        reasoning_tokens=140,
        cached_tokens=64,
        ttft_ms=285.0,
        total_latency_ms=920.0,
        cost_usd=0.00062,
    )
    return content, tel
