from __future__ import annotations

import time
from typing import Any

import httpx

from app.adapters.base import AdapterConfigError, AdapterError, BaseModelAdapter
from app.config import Settings, get_settings
from app.schemas.telemetry import OpenRouterTelemetry


class LocalHttpAdapter(BaseModelAdapter):
    """Fallback HTTP per modelli self-hosted (strands, MiniCPM, laya)."""

    adapter_type = "local_http"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _resolve_base_url(self, model: str) -> str:
        urls = self.settings.local_adapter_urls
        if model in urls:
            return urls[model].rstrip("/")
        lower = model.lower()
        for key, url in urls.items():
            if key.lower() == lower or key.lower() in lower:
                return url.rstrip("/")
        raise AdapterConfigError(
            f"Nessun URL locale configurato per '{model}'. Aggiungilo a LOCAL_ADAPTER_URLS in backend/.env."
        )

    async def decide(
        self,
        *,
        model: str,
        state: Any,
        questions: dict[str, Any],
        timeout: float | None = None,
    ) -> tuple[dict[str, Any], OpenRouterTelemetry]:
        base_url = self._resolve_base_url(model)
        url = f"{base_url}/decisions"
        t0 = time.perf_counter()
        async with httpx.AsyncClient() as client:
            try:
                resp = await client.post(
                    url,
                    json={"model": model, "state": state, "questions": questions},
                    timeout=timeout or self.settings.openrouter_timeout_seconds,
                )
            except httpx.HTTPError as exc:
                raise AdapterError(f"Errore connessione adapter locale {url}: {exc}") from exc
        total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if resp.status_code >= 400:
            raise AdapterError(f"Local HTTP /decisions {resp.status_code}: {resp.text[:400]}")
        data = resp.json()
        telemetry = OpenRouterTelemetry(
            generation_id=str(data.get("id") or f"local-{int(time.time() * 1000)}"),
            model_requested=model,
            model_actual=data.get("model") or model,
            provider_name="local_http",
            provider_attempts=[{"attempt": 1, "endpoint": url, "status_code": resp.status_code, "latency_ms": total_ms}],
            ttft_ms=total_ms,
            total_latency_ms=total_ms,
            usd_to_eur_rate=self.settings.usd_to_eur_rate,
            endpoint=url,
            generation_lookup_ok=True,
        )
        return data, telemetry

    async def chat_complete(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        json_schema: dict[str, Any] | None = None,
        stream: bool = False,
        temperature: float = 0.0,
        max_tokens: int = 2048,
        timeout: float | None = None,
    ) -> tuple[str, OpenRouterTelemetry]:
        base_url = self._resolve_base_url(model)
        url = f"{base_url}/v1/chat/completions"
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if json_schema:
            body["response_format"] = {"type": "json_schema", "json_schema": json_schema}
        t0 = time.perf_counter()
        async with httpx.AsyncClient() as client:
            try:
                resp = await client.post(
                    url,
                    json=body,
                    timeout=timeout or self.settings.openrouter_timeout_seconds,
                )
            except httpx.HTTPError as exc:
                raise AdapterError(f"Errore connessione adapter locale {url}: {exc}") from exc
        total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if resp.status_code >= 400:
            raise AdapterError(f"Local HTTP /chat/completions {resp.status_code}: {resp.text[:400]}")
        data = resp.json()
        choices = data.get("choices") or []
        content = (choices[0].get("message") or {}).get("content", "") if choices else data.get("text", "")
        usage = data.get("usage") or {}
        telemetry = OpenRouterTelemetry(
            generation_id=str(data.get("id") or f"local-{int(time.time() * 1000)}"),
            model_requested=model,
            model_actual=data.get("model") or model,
            provider_name="local_http",
            provider_attempts=[{"attempt": 1, "endpoint": url, "status_code": resp.status_code, "latency_ms": total_ms}],
            ttft_ms=total_ms,
            total_latency_ms=total_ms,
            tokens_prompt=int(usage.get("prompt_tokens") or 0),
            tokens_completion=int(usage.get("completion_tokens") or 0),
            tokens_total=int(usage.get("total_tokens") or 0),
            usd_to_eur_rate=self.settings.usd_to_eur_rate,
            endpoint=url,
            generation_lookup_ok=True,
        )
        return content, telemetry
