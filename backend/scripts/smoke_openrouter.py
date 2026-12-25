"""Smoke test CLI per Fase 1 (eseguibile appena inserisci OPENROUTER_API_KEY in backend/.env).

Uso:
    cd backend
    .venv/bin/python scripts/smoke_openrouter.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.base import AdapterError
from app.adapters.openrouter import OpenRouterAdapter
from app.config import get_settings


async def main() -> None:
    settings = get_settings()
    if not settings.has_openrouter_key:
        print("ERRORE: OPENROUTER_API_KEY non configurata in backend/.env")
        raise SystemExit(1)

    adapter = OpenRouterAdapter(settings)

    print("1) Smoke test POST /api/v1/decisions ...")
    try:
        dec_data, dec_tel = await adapter.decide(
            model="perplexity/guardian-1-decider",
            state={"doc_type": "FATTURA_ESTERA", "ocr_done": True, "total_amount": 1220.0, "currency": "EUR"},
            questions={
                "route": {
                    "type": "choice",
                    "instructions": "Scegli la prossima route della pipeline DocFlow.",
                    "criteria": {
                        "ROUTE_OCR": "Documento scansionato o testo non ancora estratto, richiede OCR.",
                        "ROUTE_VALIDATION": "OCR completato, pronto per validazione fiscale/doganale.",
                        "ROUTE_DOC_GEN": "Validazione superata, pronto per generazione documento finale.",
                        "ESCALATE_HITL": "Anomalie critiche o dati mancanti, richiede revisione umana.",
                        "OTHER": "Documento fuori dominio o non classificabile.",
                    },
                }
            },
        )
        print("   Answer:", json.dumps(dec_data.get("answers"), ensure_ascii=False))
        print("   Telemetry:", dec_tel.model_dump_json(indent=2))
    except AdapterError as exc:
        print(f"   FALLITO: {exc}")

    print("\n2) Smoke test POST /api/v1/chat/completions (streaming TTFT) ...")
    try:
        content, chat_tel = await adapter.chat_complete(
            model="qwen/qwen3.8-27b",
            messages=[{"role": "user", "content": "Rispondi in una riga: quanto fa 1000 * 1.22?"}],
            stream=True,
            max_tokens=128,
        )
        print("   Content:", content.strip())
        print("   Telemetry:", chat_tel.model_dump_json(indent=2))
    except AdapterError as exc:
        print(f"   FALLITO: {exc}")


if __name__ == "__main__":
    asyncio.run(main())
