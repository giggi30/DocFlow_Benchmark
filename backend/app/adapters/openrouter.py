from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx

from app.adapters.base import AdapterConfigError, AdapterError, BaseModelAdapter
from app.config import Settings, get_settings
from app.schemas.telemetry import OpenRouterTelemetry


SUGGESTED_MODELS: list[dict[str, Any]] = [
    {
        "id": "perplexity/guardian-1-decider",
        "name": "Perplexity Guardian 1 Decider",
        "category": "decision",
        "supports_vision": False,
        "is_free": False,
        "is_local": False,
        "tasks": ["supervisor", "fiscal_dm", "smoke_decisions"],
    },
    {
        "id": "cloudflare/clef-flash",
        "name": "Cloudflare Clef Flash",
        "category": "decision",
        "supports_vision": False,
        "is_free": False,
        "is_local": False,
        "tasks": ["supervisor", "fiscal_dm", "smoke_decisions"],
    },
    {
        "id": "qwen/qwen3.8-27b",
        "name": "Qwen 3.8 27B (VLM)",
        "category": "vision",
        "supports_vision": True,
        "is_free": False,
        "is_local": False,
        "tasks": ["vlm", "ocr", "smoke_chat"],
    },
    {
        "id": "google/gemma-4-31b-it",
        "name": "Gemma 4 31B IT (VLM)",
        "category": "vision",
        "supports_vision": True,
        "is_free": False,
        "is_local": False,
        "tasks": ["vlm", "ocr", "smoke_chat"],
    },
    {
        "id": "mistralai/NemoChonk-Nano-95B-A7B-Preview",
        "name": "Mistral NemoChonk Nano 95B-A7B Preview",
        "category": "vision",
        "supports_vision": True,
        "is_free": False,
        "is_local": False,
        "tasks": ["vlm", "smoke_chat"],
    },
    {
        "id": "google/gemini-2.5-flash",
        "name": "Gemini 2.5 Flash (Vision)",
        "category": "vision",
        "supports_vision": True,
        "is_free": False,
        "is_local": False,
        "tasks": ["ocr", "vlm", "supervisor", "smoke_chat"],
    },
    {
        "id": "openai/gpt-4o-mini",
        "name": "GPT-4o mini (Vision)",
        "category": "vision",
        "supports_vision": True,
        "is_free": False,
        "is_local": False,
        "tasks": ["ocr", "vlm", "supervisor", "smoke_chat"],
    },
    {
        "id": "minicpm-ocr",
        "name": "MiniCPM-OCR 1.0 (Local HTTP)",
        "category": "ocr",
        "supports_vision": True,
        "is_free": True,
        "is_local": True,
        "tasks": ["ocr"],
    },
    {
        "id": "minicpm-jev",
        "name": "MiniCPM-OCR Jev Quality Gate (Local HTTP)",
        "category": "quality_gate",
        "supports_vision": True,
        "is_free": True,
        "is_local": True,
        "tasks": ["ocr"],
    },
    {
        "id": "strands",
        "name": "Strands Decision (Local HTTP)",
        "category": "decision",
        "supports_vision": False,
        "is_free": True,
        "is_local": True,
        "tasks": ["supervisor", "fiscal_dm", "smoke_decisions"],
    },
    {
        "id": "laya",
        "name": "Laya (Local HTTP)",
        "category": "decision",
        "supports_vision": False,
        "is_free": True,
        "is_local": True,
        "tasks": ["supervisor", "fiscal_dm", "smoke_decisions"],
    },
]

_models_cache: dict[str, Any] = {"ts": 0.0, "models": []}
MODELS_CACHE_TTL_S = 300.0


class OpenRouterAdapter(BaseModelAdapter):
    """Client async OpenRouter con /decisions, /chat/completions streaming (TTFT) e /generation."""

    adapter_type = "openrouter"

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        retry_base_delay_s: float = 0.4,
    ) -> None:
        self.settings = settings or get_settings()
        self.base_url = self.settings.openrouter_base_url.rstrip("/")
        self._transport = transport
        self._retry_base_delay_s = retry_base_delay_s

    def _headers(self) -> dict[str, str]:
        if not self.settings.has_openrouter_key:
            raise AdapterConfigError(
                "OPENROUTER_API_KEY non configurata. Inseriscila in backend/.env oppure attiva la modalità simulata."
            )
        return {
            "Authorization": f"Bearer {self.settings.openrouter_api_key.strip()}",
            "Content-Type": "application/json",
            "HTTP-Referer": self.settings.openrouter_site_url,
            "X-Title": self.settings.openrouter_app_name,
        }

    def _finalize_costs(self, telemetry: OpenRouterTelemetry) -> OpenRouterTelemetry:
        rate = self.settings.usd_to_eur_rate
        telemetry.usd_to_eur_rate = rate
        telemetry.cost_eur = round(telemetry.cost_usd * rate, 8)
        telemetry.cost_per_1000_eur = round(telemetry.cost_eur * 1000.0, 4)
        if telemetry.tokens_total == 0:
            telemetry.tokens_total = telemetry.tokens_prompt + telemetry.tokens_completion
        return telemetry

    async def fetch_generation_metrics(
        self,
        client: httpx.AsyncClient,
        generation_id: str,
        telemetry: OpenRouterTelemetry,
    ) -> OpenRouterTelemetry:
        """Interroga GET /api/v1/generation?id={gen_id} con retry breve per indicizzazione."""
        if not generation_id or generation_id.startswith(("sim-", "unknown-")):
            return self._finalize_costs(telemetry)

        url = f"{self.base_url}/generation"
        retries = max(1, self.settings.openrouter_generation_retries)
        for attempt in range(retries):
            try:
                resp = await client.get(
                    url,
                    params={"id": generation_id},
                    headers=self._headers(),
                    timeout=10.0,
                )
                if resp.status_code == 200:
                    payload = resp.json()
                    data = payload.get("data") or payload
                    telemetry.model_actual = data.get("model") or telemetry.model_actual
                    telemetry.provider_name = data.get("provider_name") or telemetry.provider_name
                    telemetry.tokens_prompt = int(
                        data.get("native_tokens_prompt")
                        or data.get("tokens_prompt")
                        or telemetry.tokens_prompt
                        or 0
                    )
                    telemetry.tokens_completion = int(
                        data.get("native_tokens_completion")
                        or data.get("tokens_completion")
                        or telemetry.tokens_completion
                        or 0
                    )
                    telemetry.tokens_reasoning = int(
                        data.get("native_tokens_reasoning") or telemetry.tokens_reasoning or 0
                    )
                    telemetry.tokens_cached = int(
                        data.get("native_tokens_cached") or telemetry.tokens_cached or 0
                    )
                    telemetry.tokens_total = telemetry.tokens_prompt + telemetry.tokens_completion
                    if data.get("total_cost") is not None:
                        telemetry.cost_usd = float(data["total_cost"])
                    if data.get("cache_discount") is not None:
                        telemetry.cache_discount_usd = float(data["cache_discount"])
                    telemetry.generation_lookup_ok = True
                    return self._finalize_costs(telemetry)
                if resp.status_code in (404, 425, 429, 500, 502, 503):
                    if attempt + 1 < retries and self._retry_base_delay_s > 0:
                        await asyncio.sleep(self._retry_base_delay_s * (2**attempt))
                    continue
                break
            except httpx.HTTPError:
                if attempt + 1 < retries and self._retry_base_delay_s > 0:
                    await asyncio.sleep(self._retry_base_delay_s * (2**attempt))
        return self._finalize_costs(telemetry)

    async def _post_with_retry(
        self,
        client: httpx.AsyncClient,
        url: str,
        payload: dict[str, Any],
        timeout: float,
        max_attempts: int = 3,
    ) -> tuple[httpx.Response, list[dict[str, Any]]]:
        attempts: list[dict[str, Any]] = []
        last_error = ""
        for idx in range(max_attempts):
            t0 = time.perf_counter()
            try:
                resp = await client.post(url, json=payload, headers=self._headers(), timeout=timeout)
                latency = round((time.perf_counter() - t0) * 1000.0, 2)
                attempt_info: dict[str, Any] = {
                    "attempt": idx + 1,
                    "endpoint": url,
                    "status_code": resp.status_code,
                    "latency_ms": latency,
                }
                provider_hdr = resp.headers.get("x-openrouter-provider")
                if provider_hdr:
                    attempt_info["provider"] = provider_hdr
                attempts.append(attempt_info)
                if resp.status_code in (429, 500, 502, 503, 504) and idx + 1 < max_attempts:
                    if self._retry_base_delay_s > 0:
                        await asyncio.sleep(self._retry_base_delay_s * (2**idx))
                    continue
                return resp, attempts
            except httpx.HTTPError as exc:
                latency = round((time.perf_counter() - t0) * 1000.0, 2)
                last_error = str(exc)
                attempts.append(
                    {
                        "attempt": idx + 1,
                        "endpoint": url,
                        "status_code": None,
                        "latency_ms": latency,
                        "error": last_error,
                    }
                )
                if idx + 1 < max_attempts and self._retry_base_delay_s > 0:
                    await asyncio.sleep(self._retry_base_delay_s * (2**idx))
        raise AdapterError(f"Chiamata OpenRouter fallita dopo {max_attempts} tentativi: {last_error}")

    async def decide(
        self,
        *,
        model: str,
        state: Any,
        questions: dict[str, Any],
        timeout: float | None = None,
    ) -> tuple[dict[str, Any], OpenRouterTelemetry]:
        url = f"{self.base_url}/decisions"
        if isinstance(state, (str, list)):
            state_payload: Any = state
        else:
            state_payload = [{"role": "user", "content": json.dumps(state, ensure_ascii=False)}]

        body = {
            "model": model,
            "state": state_payload,
            "questions": questions,
        }
        req_timeout = timeout or self.settings.openrouter_timeout_seconds
        start = time.perf_counter()
        async with httpx.AsyncClient(transport=self._transport) as client:
            resp, attempts = await self._post_with_retry(client, url, body, timeout=req_timeout)
            total_ms = round((time.perf_counter() - start) * 1000.0, 2)
            if resp.status_code >= 400:
                raise AdapterError(
                    f"OpenRouter /decisions HTTP {resp.status_code}: {resp.text[:500]}"
                )
            data = resp.json()
            gen_id = str(data.get("id") or data.get("generation_id") or "")
            usage = data.get("usage") or {}
            input_details = usage.get("input_tokens_details") or {}
            telemetry = OpenRouterTelemetry(
                generation_id=gen_id or f"unknown-{int(time.time() * 1000)}",
                model_requested=model,
                model_actual=data.get("model") or model,
                provider_name=data.get("provider"),
                provider_attempts=attempts,
                ttft_ms=total_ms,
                total_latency_ms=total_ms,
                tokens_prompt=int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0),
                tokens_completion=int(usage.get("output_tokens") or usage.get("completion_tokens") or 0),
                tokens_cached=int(input_details.get("cached_tokens") or 0),
                tokens_total=int(usage.get("total_tokens") or 0),
                cost_usd=float(usage.get("cost") or 0.0),
                endpoint="/api/v1/decisions",
            )
            if gen_id:
                telemetry = await self.fetch_generation_metrics(client, gen_id, telemetry)
            else:
                telemetry = self._finalize_costs(telemetry)
            return data, telemetry

    async def chat_complete(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        json_schema: dict[str, Any] | None = None,
        stream: bool = True,
        temperature: float = 0.0,
        max_tokens: int = 2048,
        timeout: float | None = None,
    ) -> tuple[str, OpenRouterTelemetry]:
        url = f"{self.base_url}/chat/completions"
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }
        if json_schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": json_schema,
            }
        if stream:
            body["stream_options"] = {"include_usage": True}

        req_timeout = timeout or self.settings.openrouter_timeout_seconds
        start = time.perf_counter()
        ttft_ms: float | None = None
        gen_id = ""
        model_actual: str | None = None
        provider_name: str | None = None
        usage: dict[str, Any] = {}
        chunks: list[str] = []
        attempts: list[dict[str, Any]] = []

        async with httpx.AsyncClient(transport=self._transport) as client:
            if stream:
                try:
                    async with client.stream(
                        "POST",
                        url,
                        json=body,
                        headers=self._headers(),
                        timeout=req_timeout,
                    ) as resp:
                        attempts.append(
                            {
                                "attempt": 1,
                                "endpoint": url,
                                "status_code": resp.status_code,
                                "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
                            }
                        )
                        if resp.status_code >= 400:
                            raw_err = await resp.aread()
                            raise AdapterError(
                                f"OpenRouter /chat/completions HTTP {resp.status_code}: "
                                f"{raw_err.decode('utf-8', 'replace')[:500]}"
                            )
                        async for line in resp.aiter_lines():
                            if not line or not line.startswith("data:"):
                                continue
                            data_str = line[5:].strip()
                            if data_str == "[DONE]":
                                break
                            try:
                                event = json.loads(data_str)
                            except json.JSONDecodeError:
                                continue
                            if event.get("id") and not gen_id:
                                gen_id = str(event["id"])
                            if event.get("model"):
                                model_actual = event["model"]
                            if event.get("provider"):
                                provider_name = event["provider"]
                            if event.get("usage"):
                                usage = event["usage"]
                            choices = event.get("choices") or []
                            if choices:
                                delta = choices[0].get("delta") or {}
                                token_text = delta.get("content") or ""
                                if token_text:
                                    if ttft_ms is None:
                                        ttft_ms = round((time.perf_counter() - start) * 1000.0, 2)
                                    chunks.append(token_text)
                except AdapterError:
                    raise
                except httpx.HTTPError as exc:
                    raise AdapterError(f"Errore streaming OpenRouter: {exc}") from exc
                content = "".join(chunks)
            else:
                resp, attempts = await self._post_with_retry(client, url, body, timeout=req_timeout)
                if resp.status_code >= 400:
                    raise AdapterError(
                        f"OpenRouter /chat/completions HTTP {resp.status_code}: {resp.text[:500]}"
                    )
                data = resp.json()
                gen_id = str(data.get("id") or "")
                model_actual = data.get("model") or model
                provider_name = data.get("provider")
                usage = data.get("usage") or {}
                choices = data.get("choices") or []
                content = (choices[0].get("message") or {}).get("content", "") if choices else ""

            total_ms = round((time.perf_counter() - start) * 1000.0, 2)
            completion_details = usage.get("completion_tokens_details") or {}
            prompt_details = usage.get("prompt_tokens_details") or {}
            telemetry = OpenRouterTelemetry(
                generation_id=gen_id or f"unknown-{int(time.time() * 1000)}",
                model_requested=model,
                model_actual=model_actual or model,
                provider_name=provider_name,
                provider_attempts=attempts,
                ttft_ms=ttft_ms,
                total_latency_ms=total_ms,
                tokens_prompt=int(usage.get("prompt_tokens") or 0),
                tokens_completion=int(usage.get("completion_tokens") or 0),
                tokens_reasoning=int(completion_details.get("reasoning_tokens") or 0),
                tokens_cached=int(prompt_details.get("cached_tokens") or 0),
                tokens_total=int(usage.get("total_tokens") or 0),
                cost_usd=float(usage.get("cost") or 0.0),
                endpoint="/api/v1/chat/completions",
            )
            if gen_id:
                telemetry = await self.fetch_generation_metrics(client, gen_id, telemetry)
            else:
                telemetry = self._finalize_costs(telemetry)
            return content, telemetry

    async def list_models(self, force_refresh: bool = False) -> list[dict[str, Any]]:
        now = time.time()
        if (
            not force_refresh
            and _models_cache["models"]
            and (now - _models_cache["ts"] < MODELS_CACHE_TTL_S)
        ):
            return _models_cache["models"]

        url = f"{self.base_url}/models"
        headers: dict[str, str] = {}
        if self.settings.has_openrouter_key:
            headers["Authorization"] = f"Bearer {self.settings.openrouter_api_key.strip()}"

        async with httpx.AsyncClient(transport=self._transport) as client:
            resp = await client.get(url, headers=headers, timeout=15.0)
            if resp.status_code >= 400:
                raise AdapterError(f"OpenRouter /models HTTP {resp.status_code}: {resp.text[:300]}")
            payload = resp.json()

        raw_models = payload.get("data") or []
        parsed: list[dict[str, Any]] = []
        for m in raw_models:
            mid = str(m.get("id") or "")
            arch = m.get("architecture") or {}
            input_modalities = arch.get("input_modalities") or []
            pricing = m.get("pricing") or {}

            def _to_float(raw: Any) -> float:
                try:
                    return float(raw or 0.0)
                except (TypeError, ValueError):
                    return 0.0

            prompt_price = _to_float(pricing.get("prompt"))
            comp_price = _to_float(pricing.get("completion"))
            supports_vision = (
                "image" in input_modalities or "vl" in mid.lower() or "vision" in mid.lower()
            )
            is_decision = any(tok in mid.lower() for tok in ("decider", "clef", "decision", "jev"))
            category = "decision" if is_decision else ("vision" if supports_vision else "text")
            if is_decision:
                tasks = ["supervisor", "fiscal_dm", "smoke_decisions"]
            elif supports_vision:
                tasks = ["ocr", "vlm", "supervisor", "smoke_chat"]
            else:
                tasks = ["supervisor", "fiscal_dm", "smoke_chat"]
            parsed.append(
                {
                    "id": mid,
                    "name": m.get("name") or mid,
                    "category": category,
                    "supports_vision": supports_vision,
                    "is_free": mid.endswith(":free") or (prompt_price == 0.0 and comp_price == 0.0),
                    "is_local": False,
                    "context_length": m.get("context_length"),
                    "tasks": tasks,
                }
            )
        _models_cache["ts"] = now
        _models_cache["models"] = parsed
        return parsed
