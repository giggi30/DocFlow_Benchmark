from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters.base import AdapterConfigError
from app.adapters.openrouter import OpenRouterAdapter
from app.config import Settings, get_settings
from app.db.database import init_db
from app.main import create_app


def _test_settings(**overrides) -> Settings:
    defaults = dict(
        openrouter_api_key="sk-or-test-key",
        openrouter_base_url="https://openrouter.ai/api/v1",
        usd_to_eur_rate=0.92,
        openrouter_generation_retries=3,
    )
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.mark.asyncio
async def test_openrouter_decisions_and_generation_retry() -> None:
    calls: list[tuple[str, str]] = []
    gen_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal gen_attempts
        calls.append((request.method, request.url.path))
        if request.url.path.endswith("/decisions"):
            body = json.loads(request.content.decode("utf-8"))
            assert body["model"] == "perplexity/guardian-1-decider"
            assert "route" in body["questions"]
            return httpx.Response(
                200,
                json={
                    "id": "gen-dec-123",
                    "model": "perplexity/guardian-1-decider",
                    "answers": {
                        "route": {
                            "type": "choice",
                            "choice": "ROUTE_VALIDATION",
                            "probabilities": {"ROUTE_VALIDATION": 0.96, "OTHER": 0.04},
                        }
                    },
                    "usage": {"prompt_tokens": 200, "output_tokens": 0, "cost": 0.0001},
                },
            )
        if request.url.path.endswith("/generation"):
            assert request.url.params.get("id") == "gen-dec-123"
            gen_attempts += 1
            if gen_attempts == 1:
                return httpx.Response(404, json={"error": "not indexed yet"})
            return httpx.Response(
                200,
                json={
                    "data": {
                        "id": "gen-dec-123",
                        "model": "perplexity/guardian-1-decider",
                        "provider_name": "Perplexity",
                        "native_tokens_prompt": 210,
                        "native_tokens_completion": 0,
                        "native_tokens_reasoning": 0,
                        "native_tokens_cached": 64,
                        "total_cost": 0.00025,
                        "cache_discount": 0.00003,
                    }
                },
            )
        return httpx.Response(404)

    adapter = OpenRouterAdapter(
        settings=_test_settings(),
        transport=httpx.MockTransport(handler),
        retry_base_delay_s=0.0,
    )
    data, tel = await adapter.decide(
        model="perplexity/guardian-1-decider",
        state={"doc_type": "FATTURA"},
        questions={
            "route": {
                "type": "choice",
                "instructions": "Scegli route",
                "criteria": {"options": ["ROUTE_VALIDATION", "OTHER"]},
            }
        },
    )
    assert data["answers"]["route"]["choice"] == "ROUTE_VALIDATION"
    assert gen_attempts == 2
    assert tel.generation_lookup_ok is True
    assert tel.provider_name == "Perplexity"
    assert tel.tokens_prompt == 210
    assert tel.tokens_cached == 64
    assert tel.cost_usd == 0.00025
    assert tel.cost_eur == round(0.00025 * 0.92, 8)
    assert tel.cost_per_1000_eur == round(tel.cost_eur * 1000.0, 4)
    assert tel.cache_discount_usd == 0.00003
    assert tel.simulated is False
    assert ("POST", "/api/v1/decisions") in calls
    assert ("GET", "/api/v1/generation") in calls


@pytest.mark.asyncio
async def test_openrouter_chat_streaming_ttft_and_reasoning_tokens() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/chat/completions"):
            body = json.loads(request.content.decode("utf-8"))
            assert body["stream"] is True
            sse = "\n".join(
                [
                    'data: {"id":"gen-chat-456","model":"qwen/qwen3.8-27b","choices":[{"delta":{"content":"Fattura "}}]}',
                    'data: {"id":"gen-chat-456","choices":[{"delta":{"content":"OK"}}]}',
                    'data: {"id":"gen-chat-456","usage":{"prompt_tokens":120,"completion_tokens":50,"total_tokens":170},"choices":[]}',
                    "data: [DONE]",
                ]
            )
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                content=(sse + "\n").encode("utf-8"),
            )
        if request.url.path.endswith("/generation"):
            return httpx.Response(
                200,
                json={
                    "data": {
                        "id": "gen-chat-456",
                        "model": "qwen/qwen3.8-27b",
                        "provider_name": "DeepInfra",
                        "native_tokens_prompt": 120,
                        "native_tokens_completion": 50,
                        "native_tokens_reasoning": 32,
                        "native_tokens_cached": 16,
                        "total_cost": 0.001,
                    }
                },
            )
        return httpx.Response(404)

    adapter = OpenRouterAdapter(
        settings=_test_settings(),
        transport=httpx.MockTransport(handler),
        retry_base_delay_s=0.0,
    )
    text, tel = await adapter.chat_complete(
        model="qwen/qwen3.8-27b",
        messages=[{"role": "user", "content": "Verifica fattura"}],
        stream=True,
    )
    assert text == "Fattura OK"
    assert tel.ttft_ms is not None and tel.ttft_ms >= 0.0
    assert tel.total_latency_ms >= tel.ttft_ms
    assert tel.provider_name == "DeepInfra"
    assert tel.tokens_reasoning == 32
    assert tel.tokens_cached == 16
    assert tel.generation_lookup_ok is True


@pytest.mark.asyncio
async def test_openrouter_tracks_provider_attempts_on_429() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        if request.url.path.endswith("/decisions"):
            calls += 1
            if calls == 1:
                return httpx.Response(429, headers={"x-openrouter-provider": "ProviderA"}, text="rate limit")
            return httpx.Response(
                200,
                headers={"x-openrouter-provider": "ProviderB"},
                json={"id": "gen-retry-1", "answers": {"ok": {"type": "noul", "noul": 0.9}}},
            )
        return httpx.Response(
            200,
            json={"data": {"id": "gen-retry-1", "provider_name": "ProviderB", "total_cost": 0.0001}},
        )

    adapter = OpenRouterAdapter(
        settings=_test_settings(),
        transport=httpx.MockTransport(handler),
        retry_base_delay_s=0.0,
    )
    _, tel = await adapter.decide(
        model="cloudflare/clef-flash",
        state="test",
        questions={"ok": {"type": "noul", "instructions": "ok?"}},
    )
    assert len(tel.provider_attempts) == 2
    assert tel.provider_attempts[0]["status_code"] == 429
    assert tel.provider_attempts[1]["status_code"] == 200
    assert tel.provider_name == "ProviderB"


@pytest.mark.asyncio
async def test_missing_api_key_raises_config_error() -> None:
    adapter = OpenRouterAdapter(settings=_test_settings(openrouter_api_key=""))
    with pytest.raises(AdapterConfigError):
        await adapter.decide(
            model="perplexity/guardian-1-decider",
            state="test",
            questions={"ok": {"type": "noul", "instructions": "ok?"}},
        )


def test_phase1_api_endpoints_and_sqlite_persistence(tmp_path: Path) -> None:
    settings = get_settings()
    settings.database_path = str(tmp_path / "phase1.db")
    settings.upload_dir = str(tmp_path / "uploads")
    settings.openrouter_api_key = ""
    init_db(tmp_path / "phase1.db")
    client = TestClient(create_app())

    # Health & status never leak key
    assert client.get("/api/health").json() == {"status": "ok", "phase": "phase_1"}
    status = client.get("/api/models/status").json()
    assert status["has_openrouter_key"] is False
    assert "openrouter_api_key" not in status

    # Live call without key returns clear 400
    r_err = client.post("/api/smoke/decisions", json={"mock_mode": False})
    assert r_err.status_code == 400
    assert "OPENROUTER_API_KEY" in r_err.json()["detail"]

    # Explicit mock smoke tests persist in SQLite
    r_dec = client.post("/api/smoke/decisions", json={"mock_mode": True})
    assert r_dec.status_code == 200
    dec_body = r_dec.json()
    assert dec_body["telemetry"]["simulated"] is True
    assert dec_body["telemetry"]["generation_id"].startswith("sim-")

    r_chat = client.post("/api/smoke/chat", json={"mock_mode": True})
    assert r_chat.status_code == 200
    chat_body = r_chat.json()
    assert chat_body["telemetry"]["simulated"] is True
    assert chat_body["telemetry"]["ttft_ms"] is not None

    runs = client.get("/api/runs").json()["runs"]
    assert len(runs) == 2

    # Delete one run
    assert client.delete(f"/api/runs/{dec_body['run_id']}").status_code == 200
    assert len(client.get("/api/runs").json()["runs"]) == 1
