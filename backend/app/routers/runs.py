from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.adapters.base import AdapterConfigError, AdapterError
from app.adapters.local_http import LocalHttpAdapter
from app.adapters.openrouter import OpenRouterAdapter
from app.config import get_settings
from app.db.models import delete_run, get_run, insert_run, list_runs
from app.schemas.telemetry import OpenRouterTelemetry
from app.services.mock_runner import sim_chat_smoke, sim_decisions_smoke

router = APIRouter(prefix="/api", tags=["runs"])


class SmokeDecisionsRequest(BaseModel):
    model_id: str = "perplexity/guardian-1-decider"
    adapter_type: Literal["openrouter", "local_http"] = "openrouter"
    state_json: dict[str, Any] = Field(
        default_factory=lambda: {
            "doc_type": "FATTURA_ESTERA",
            "ocr_done": True,
            "ocr_avg_confidence": 0.97,
            "missing_fields": [],
            "total_amount": 1220.0,
            "currency": "EUR",
        }
    )
    options: list[str] = Field(
        default_factory=lambda: [
            "ROUTE_OCR",
            "ROUTE_VALIDATION",
            "ROUTE_DOC_GEN",
            "ESCALATE_HITL",
            "OTHER",
        ]
    )
    instructions: str = (
        "Scegli la prossima route della pipeline DocFlow per questo documento."
    )
    mock_mode: bool = False


class SmokeChatRequest(BaseModel):
    model_id: str = "qwen/qwen3.8-27b"
    adapter_type: Literal["openrouter", "local_http"] = "openrouter"
    prompt: str = (
        "Verifica in modo sintetico: Fattura #INV-2026-01, Imponibile 1000.00 EUR, "
        "IVA 22% 220.00 EUR, Totale 1220.00 EUR. Rispondi in 2 righe."
    )
    stream: bool = True
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: int = Field(default=512, ge=16, le=4096)
    mock_mode: bool = False


class SmokeResponse(BaseModel):
    run_id: str
    task: str
    model_id: str
    adapter_type: str
    output: dict[str, Any]
    telemetry: OpenRouterTelemetry
    created_at: str


def _map_adapter_exc(exc: Exception) -> HTTPException:
    if isinstance(exc, AdapterConfigError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, AdapterError):
        return HTTPException(status_code=502, detail=str(exc))
    return HTTPException(status_code=500, detail=str(exc))


@router.post("/smoke/decisions", response_model=SmokeResponse)
async def smoke_decisions(req: SmokeDecisionsRequest) -> SmokeResponse:
    if len(req.options) < 2:
        raise HTTPException(status_code=400, detail="Specificare almeno 2 opzioni per /decisions.")

    questions = {
        "route": {
            "type": "choice",
            "instructions": req.instructions,
            "criteria": {opt: opt for opt in req.options},
        },
        "is_invoice": {
            "type": "noul",
            "instructions": "Questo payload rappresenta una fattura o documento fiscale valido?",
        },
    }

    if req.mock_mode:
        data, telemetry = sim_decisions_smoke(model_id=req.model_id, options=req.options)
        adapter_used = "mock"
    else:
        settings = get_settings()
        adapter = (
            LocalHttpAdapter(settings)
            if req.adapter_type == "local_http"
            else OpenRouterAdapter(settings)
        )
        try:
            data, telemetry = await adapter.decide(
                model=req.model_id,
                state=req.state_json,
                questions=questions,
            )
        except Exception as exc:
            raise _map_adapter_exc(exc) from exc
        adapter_used = req.adapter_type

    saved = insert_run(
        task="smoke_decisions",
        model_id=req.model_id,
        adapter_type=adapter_used,
        test_config={
            "options": req.options,
            "usd_to_eur_rate": telemetry.usd_to_eur_rate,
            "phase": "phase_1",
        },
        raw_input={"state_json": req.state_json, "questions": questions},
        raw_output=data,
        task_metrics={"endpoint": telemetry.endpoint},
        telemetry=telemetry.model_dump(),
    )
    return SmokeResponse(
        run_id=saved["id"],
        task=saved["task"],
        model_id=saved["model_id"],
        adapter_type=saved["adapter_type"],
        output=data,
        telemetry=telemetry,
        created_at=saved["created_at"],
    )


@router.post("/smoke/chat", response_model=SmokeResponse)
async def smoke_chat(req: SmokeChatRequest) -> SmokeResponse:
    messages = [{"role": "user", "content": req.prompt}]
    if req.mock_mode:
        content, telemetry = sim_chat_smoke(model_id=req.model_id, prompt=req.prompt)
        adapter_used = "mock"
    else:
        settings = get_settings()
        adapter = (
            LocalHttpAdapter(settings)
            if req.adapter_type == "local_http"
            else OpenRouterAdapter(settings)
        )
        try:
            content, telemetry = await adapter.chat_complete(
                model=req.model_id,
                messages=messages,
                stream=req.stream,
                temperature=req.temperature,
                max_tokens=req.max_tokens,
            )
        except Exception as exc:
            raise _map_adapter_exc(exc) from exc
        adapter_used = req.adapter_type

    output = {"content": content, "stream": req.stream}
    saved = insert_run(
        task="smoke_chat",
        model_id=req.model_id,
        adapter_type=adapter_used,
        test_config={
            "stream": req.stream,
            "temperature": req.temperature,
            "max_tokens": req.max_tokens,
            "usd_to_eur_rate": telemetry.usd_to_eur_rate,
            "phase": "phase_1",
        },
        raw_input={"messages": messages},
        raw_output=output,
        task_metrics={"endpoint": telemetry.endpoint, "content_chars": len(content)},
        telemetry=telemetry.model_dump(),
    )
    return SmokeResponse(
        run_id=saved["id"],
        task=saved["task"],
        model_id=saved["model_id"],
        adapter_type=saved["adapter_type"],
        output=output,
        telemetry=telemetry,
        created_at=saved["created_at"],
    )


@router.get("/runs")
async def get_runs(
    task: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
) -> dict[str, Any]:
    return {"runs": list_runs(task=task, limit=limit)}


@router.get("/runs/{run_id}")
async def get_run_detail(run_id: str) -> dict[str, Any]:
    run = get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run non trovata.")
    return {"run": run}


@router.delete("/runs/{run_id}")
async def remove_run(run_id: str) -> dict[str, Any]:
    ok = delete_run(run_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Run non trovata.")
    return {"deleted": True, "id": run_id}
