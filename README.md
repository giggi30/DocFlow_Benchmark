# DocFlow Benchmark Suite

Applicazione web localhost (*Live API Evaluator*) progettata per eseguire benchmark **riproducibili e auditabili** sui modelli AI candidati per **DocFlow**:

1. **Supervisor** — Routing chiuso con Decision Models (calibrazione, *Option-Order Sensitivity*, *Escape/OOD*).
2. **OCR & Parsing + Jev Quality Gate** — Estrazione documentale multimodale e gate qualità per singola cella.
3. **Validazione Fiscale (Python Gate + Decision Model)** — Regole aritmetiche/regex deterministiche in Python unite a controlli semantici atomici.
4. **VLM Validatore Finale / Eccezioni** — Cross-check visivo, spiegazione leggibile per operatore (AI Act), consistency `pass^k` e confronto *Side-by-Side*.

Ogni chiamata verso **OpenRouter API** (con adapter HTTP opzionale per modelli self-hosted) passa da un wrapper unificato che cattura e persiste in **SQLite** l'intera telemetria reale di inferenza e fatturazione.

---

## Architettura

```text
┌────────────────────────────┐         ┌──────────────────────────────────────┐
│  Frontend (Vite + React)   │  HTTP   │  Backend (FastAPI + Python 3.12)     │
│  TypeScript · TailwindCSS  │ ◄─────► │  Pydantic v2 · httpx async · SQLite  │
│  Recharts · Lucide Icons   │  /api   │  PyMuPDF · Pillow                    │
└────────────────────────────┘         └──────────────────┬───────────────────┘
                                                          │
                         ┌────────────────────────────────┴───────────────────┐
                         ▼                                                    ▼
              OpenRouter API (Cloud)                             Local HTTP Adapters (opz.)
   • POST /api/v1/decisions (choice/noul/score)                  • MiniCPM-OCR 1.0 / Jev
   • POST /api/v1/chat/completions (streaming TTFT)              • PaddleOCR-VL-1.8 / GLM-OCR
   • GET  /api/v1/generation?id={gen_id}                         • strands / laya
   • GET  /api/v1/models
```

### Principi progettuali
- **Separazione deterministico vs probabilistico:** i calcoli matematici (imponibile, IVA, dazi, cambi, regex HS/TARIC/EORI/P.IVA) restano in Python puro; ai Decision Model spettano solo giudizi semantici atomici.
- **Trasparenza dei costi e dei routing provider:** `provider_attempts`, `provider_name`, `model_actual`, `tokens_reasoning`, `tokens_cached` e `USD_TO_EUR_RATE` sono salvati in ogni record di `benchmark_runs`.
- **Nessuna finta telemetria:** la modalità simulata (`mock_mode`) è opt-in e contrassegna esplicitamente ogni run con `simulated: true` e `generation_id: sim-...`.
- **Chiave API solo backend:** `OPENROUTER_API_KEY` risiede esclusivamente in `backend/.env` e non viene mai esposta al bundle frontend (`VITE_*`).

---

## Stack Tecnologico

| Layer | Tecnologia | Ruolo |
| --- | --- | --- |
| **Backend** | Python 3.12, FastAPI, Uvicorn, Pydantic v2 | API REST/SSE tipizzate e orchestrazione asincrona |
| **HTTP Client** | `httpx` (async) | Retry controllati, streaming SSE e misura **TTFT** lato client |
| **PDF & Vision** | `PyMuPDF` (`pymupdf`), `Pillow` | Rendering PDF → PNG (150/200/300 DPI) ed estrazione testo nativo |
| **Database** | SQLite (WAL mode) | Persistenza locale riproducibile ed export CSV/JSONL |
| **Frontend** | React 18, TypeScript, Vite, TailwindCSS | Dashboard tecnica con 4 schermate dedicate |
| **Data Viz** | `recharts`, `lucide-react` | Reliability Diagram (ECE), barre probabilità, Coverage vs Selective Risk |

---

## Telemetria OpenRouter (`OpenRouterTelemetry`)

Ogni run registra automaticamente:

- **Identificazione & routing:** `generation_id`, `model_requested`, `model_actual`, `provider_name`, `provider_attempts` (eventuali fallback 429/5xx).
- **Latenze:** `ttft_ms` (*Time To First Token* reale in streaming), `total_latency_ms` end-to-end.
- **Token:** `tokens_prompt`, `tokens_completion`, `tokens_reasoning`, `tokens_cached`, `tokens_total`.
- **Costi:** `cost_usd`, `cost_eur`, `cost_per_1000_eur` (proiezione su 1.000 pratiche), `cache_discount_usd`, `usd_to_eur_rate`.

> **Nota OpenRouter `/api/v1/decisions`:** per la primitiva `choice`, il campo `criteria` è una mappa `{ "<opzione>": "<descrizione>" }`. Un formato `{"options": [...]}` viene interpretato da OpenRouter come un'unica scelta chiamata `"options"`.

---

## Le 4 Schermate di Benchmark

| Schermata | Modelli Target | Controlli & Input Principali | Metriche & Output |
| --- | --- | --- | --- |
| **1. Supervisor** | `perplexity/guardian-1-decider`, `cloudflare/clef-flash` (`/decisions`) | Stato JSON documento, route chiuse (`ROUTE_OCR`, `ROUTE_VALIDATION`, `ROUTE_DOC_GEN`, `ESCALATE_HITL`, `OTHER`), slider soglia (default `0.95`), toggle 4 permutazioni, toggle Escape/OOD | Barre probabilità, badge `AUTO` vs `ESCALATE_HITL`, matrice *Position Bias*, Macro-F1, Recall `ESCALATE_HITL`, Brier, ECE, Coverage vs Selective Risk |
| **2. OCR & Jev** | VLM/OCR OpenRouter o locali (`MiniCPM-OCR 1.0`, `PaddleOCR-VL-1.8`, `GLM-OCR`, `Jev`) | Preview PDF con DPI `150`/`200`/`300`, scenario `S1`/`S2`/`S3`, switch Quality Gate `Jev` (`< 0.85`), Ground Truth testo/JSON | Split view PDF ↔ Markdown/JSON (highlight celle `< 0.85`), CER, WER, Exact Match per classe (`Importi`, `Aliquote/Valute`, `Codici HS/TARIC`, `Date/ID`), P/R/F1, TEDS, Row-Association, Provenance Hit Rate, Jev AUROC & Error Recall |
| **3. Fiscal DM** | Decision Models (`/decisions` con `noul`) | Step 1 Python Rule Gate deterministico, query `atomiche` vs `multi-regola aggregata`, Ground Truth (`coerente`, `incoerente`, `rumore OCR ambiguo`, `dati insufficienti`), toggle Temperature Scaling | Esiti `PASS`/`FAIL` Python (con skip automatico DM verso VLM), tabella regole con probabilità grezza e calibrata, Confusion Matrix (`TP`/`TN`/`FP`/`FN`), Recall Anomalie, FPR, Abstention Accuracy, Reliability Diagram |
| **4. VLM Finale** | `qwen/qwen3.8-27b`, `google/gemma-4-31b-it`, `mistralai/NemoChonk-Nano-95B-A7B-Preview` | Split view eccezione (immagine PDF + JSON estratto + motivo escalation), `k = 1 / 3 / 5` per `pass^k`, `json_schema` strict | Spiegazione operatore (AI Act), JSON validato, Visual Cross-Check Recovery Rate, Root-Cause Localization, Groundedness (highlight cifre non nel documento), Abstention, Structured Output Error Rate, `pass^k`, Reasoning Token Overhead, confronto *Side-by-Side* |

---

## Struttura del Repository

```text
Benchmark_Docflow/
├── development_plan.md            # Piano di sviluppo dettagliato
├── start.sh                       # Avvio rapido backend (:8000) + frontend (:5173)
├── backend/
│   ├── .env.example               # Template variabili ambiente (copia in backend/.env)
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── scripts/
│   │   └── smoke_openrouter.py    # Smoke test CLI live (/decisions + /chat/completions)
│   ├── app/
│   │   ├── main.py                # Entry point FastAPI + CORS localhost
│   │   ├── config.py              # Settings Pydantic (solo backend)
│   │   ├── db/                    # Schema SQLite e repository (documents, benchmark_runs)
│   │   ├── adapters/              # base.py, openrouter.py, local_http.py
│   │   ├── evaluators/            # (Fasi 2–3) supervisor, ocr, fiscal_dm, vlm
│   │   ├── routers/               # models.py, runs.py (+ documents.py, export.py Fasi 2–4)
│   │   ├── schemas/               # telemetry.py (+ schemi task Fasi 2–3)
│   │   └── services/              # mock_runner.py (+ pdf_service.py, fixtures.py)
│   └── tests/
│       └── test_phase1_telemetry.py
└── frontend/
    ├── package.json
    ├── vite.config.ts             # Proxy /api -> http://127.0.0.1:8000
    └── src/
        ├── App.tsx
        ├── api/client.ts
        ├── types/benchmark.ts
        └── components/
            ├── TelemetryBanner.tsx
            └── ModelSelector.tsx
```

---

## Setup e Avvio Locale

### 1. Configurazione ambiente
```bash
cp backend/.env.example backend/.env
```
Inserisci `OPENROUTER_API_KEY` in `backend/.env`. Parametri opzionali:
- `USD_TO_EUR_RATE` (default `0.92`) — fissato e salvato in ogni run.
- `LOCAL_ADAPTER_URLS` — mappa JSON verso eventuali endpoint self-hosted.
- `OPENROUTER_GENERATION_RETRIES` (default `4`) — tentativi per `GET /api/v1/generation`.

### 2. Avvio rapido
```bash
./start.sh
```
- **Frontend:** `http://localhost:5173`
- **Backend API & Swagger:** `http://127.0.0.1:8000/docs`

In alternativa, avvia i due processi separatamente:
```bash
# Backend
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend
npm install
npm run dev
```

---

## Test e Verifica

```bash
# Suite pytest (usa httpx.MockTransport, non richiede API key)
backend/.venv/bin/pytest -c backend/pyproject.toml -q backend/tests/test_phase1_telemetry.py

# Smoke test LIVE su OpenRouter (richiede backend/.env con OPENROUTER_API_KEY)
cd backend && .venv/bin/python scripts/smoke_openrouter.py

# Type-check e build di produzione frontend
npm run build --prefix frontend
```

---

## Roadmap di Sviluppo

- [x] **Fase 1 — Scaffolding & OpenRouter Telemetry:** FastAPI, SQLite, Vite/React, `OpenRouterAdapter` (`/decisions`, `/chat/completions` streaming TTFT, `/generation`), `<TelemetryBanner />`, smoke test CLI e verifica live.
- [ ] **Fase 2 — Gestione PDF & Schermate Supervisor / VLM:** upload e rendering pagine con `PyMuPDF`, `SupervisorPage.tsx` (permutazioni + OOD), `VlmPage.tsx` (`pass^k` + *Side-by-Side*).
- [ ] **Fase 3 — Validazione Fiscale & OCR:** `FiscalDmPage.tsx` (Python Rule Gate + query atomiche vs aggregate), `OcrPage.tsx` (CER/WER/Exact Match/TEDS + adapter locale Jev).
- [ ] **Fase 4 — Export & Smoke Test Completi:** export CSV allineati a `1_Supervisor`..`4_VLM` + JSONL e verifica sui preset `SUP-01..05`, `OCR-01..05`, `FIS-01..05`, `VLM-01..05`.

---

## Sicurezza e Privacy

- Non committare mai `backend/.env` o dati reali non anonimizzati (entrambi esclusi da `.gitignore`).
- Per benchmark via cloud OpenRouter utilizzare esclusivamente documenti **anonimizzati o sintetici**.
- Mantenere separati i documenti di *dev* (usati per prompt e *Temperature Scaling*) da quelli di *test* finale.
