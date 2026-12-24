# DocFlow Benchmark Suite — Piano di Sviluppo Localhost (Live API Evaluator)

> **Obiettivo:** Applicazione web localhost per eseguire benchmark *live* sui modelli candidati di **DocFlow** (Supervisor, OCR, Validazione Fiscale Decision Model, VLM Validatore Finale), con upload PDF, esecuzione via **OpenRouter API** (e adapter HTTP opzionale per modelli open-weight self-hosted), telemetria completa restituita da OpenRouter a ogni run e **4 schermate dedicate** con UI specifiche per ciascun task.

---

## 1. Stack Tecnologico & Scelte Architetturali

| Layer | Tecnologia | Motivazione |
| --- | --- | --- |
| **Backend** | Python 3.12 + **FastAPI** + Uvicorn | Allineato al backend DocFlow esistente; tipizzazione nativa Pydantic v2; ottimo supporto async per chiamate parallele e streaming SSE. |
| **PDF & Vision** | `PyMuPDF` (`fitz`) + `Pillow` | Rendering veloce PDF → PNG (DPI configurabile) per VLM/OCR ed estrazione testo nativo per confronti baseline S1 vs S2. |
| **Database locale** | **SQLite** (via `SQLModel` / `sqlite3`) | Zero setup, persistenza locale di tutte le run, export immediato in JSONL e CSV compatibili con i fogli Google *DocFlow - Benchmark e Confronto Modelli*. |
| **Frontend** | **React 18 + TypeScript + Vite** + TailwindCSS + `lucide-react` | Allineato allo stack DocFlow; reattività immediata per dashboard telemetria e grafici. |
| **Data Viz** | `recharts` | Grafici per Reliability Diagram (ECE), confronto latenza P50/P95/P99, distribuzione confidenza e costo per 1.000 pratiche. |
| **HTTP Client** | `httpx` (async) | Timeout granulari, retry controllati e misurazione precisa di **TTFT** (Time To First Token) via streaming. |

---

## 2. Struttura del Repository

```text
docflow-benchmark/
├── .env.example                    # OPENROUTER_API_KEY, USD_TO_EUR_RATE, LOCAL_ADAPTER_URLS
├── README.md
├── BENCHMARK_PLAN.md               # Questo file
├── backend/
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py                 # Entry point FastAPI + CORS localhost
│   │   ├── config.py               # Settings Pydantic
│   │   ├── db/
│   │   │   ├── database.py         # Connessione SQLite + init tabelle
│   │   │   └── models.py           # Schema ORM (BenchmarkRun, Document, GroundTruth)
│   │   ├── adapters/
│   │   │   ├── base.py             # Interfaccia astratta BaseModelAdapter
│   │   │   ├── openrouter.py       # Client OpenRouter (/decisions, /chat/completions, /generation)
│   │   │   └── local_http.py       # Fallback HTTP per modelli self-hosted (strands, MiniCPM, laya)
│   │   ├── evaluators/
│   │   │   ├── supervisor_eval.py  # Brier, ECE, Option-Order Sensitivity, Selective Risk
│   │   │   ├── ocr_eval.py         # CER, WER, Exact Match per classe, TEDS, Jev AUROC
│   │   │   ├── fiscal_dm_eval.py   # Regole Python ADM + TP/TN/FP/FN, FPR, Abstention, Atomicità
│   │   │   └── vlm_eval.py         # Groundedness, Root-Cause, pass^k consistency, Hallucination
│   │   ├── routers/
│   │   │   ├── documents.py        # Upload PDF, preview pagine, gestione Ground Truth
│   │   │   ├── models.py           # Sync catalogo OpenRouter (/api/v1/models)
│   │   │   ├── runs.py             # Esecuzione test live per i 4 task + batch run
│   │   │   └── export.py           # Export CSV allineati a 1_Supervisor..4_VLM + JSONL
│   │   └── schemas/
│   │       ├── telemetry.py        # Modello comune OpenRouterTelemetry
│   │       ├── supervisor.py       # Schema request/response task 1
│   │       ├── ocr.py              # Schema request/response task 2
│   │       ├── fiscal_dm.py        # Schema request/response task 3
│   │       └── vlm.py              # Schema request/response task 4
│   └── tests/
└── frontend/
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx                 # Router con 4 schermate + Header upload globale
        ├── api/client.ts           # Wrapper tipizzato fetch/SSE verso FastAPI
        ├── types/benchmark.ts      # Interfacce TS speculari agli schemi Pydantic
        ├── components/
        │   ├── TelemetryBanner.tsx # Barra fissa post-run (TTFT, Reasoning, Cached, Provider, Gen ID, €/1000)
        │   ├── PdfDropzone.tsx     # Upload PDF + selettore pagina + preview immagine
        │   ├── ModelSelector.tsx   # Dropdown filtrato per task (decisions vs chat/VLM + badge free/local)
        │   └── ExportModal.tsx     # Download CSV per foglio Google o JSONL completo
        └── pages/
            ├── SupervisorPage.tsx  # Schermata 1: Decision Models Routing
            ├── OcrPage.tsx         # Schermata 2: OCR & Jev Quality Gate
            ├── FiscalDmPage.tsx    # Schermata 3: Python Gate + Decision Model Fiscale
            └── VlmPage.tsx         # Schermata 4: VLM Validatore Finale (Eccezioni)
```

---

## 3. Core Engineering: Telemetry & OpenRouter Adapter

Ogni chiamata verso OpenRouter **deve** passare attraverso un wrapper unificato che cattura sia il risultato del task sia i metadati reali di fatturazione e inferenza.

### 3.1 Due endpoint OpenRouter gestiti in `adapters/openrouter.py`
1. **Decision Models:** `POST https://openrouter.ai/api/v1/decisions`
   - Primitive supportate: `choice` (con opzione escape obbligatoria), `noul` (booleano atomico), `score`.
   - Output: distribuzione di probabilità calibrate, zero token di output generati.
2. **LLM / VLM Generativi:** `POST https://openrouter.ai/api/v1/chat/completions`
   - Usa `response_format: { "type": "json_schema" }` dove supportato.
   - Modalità `stream: true` quando serve misurare il **TTFT** reale lato client (timestamp del primo chunk non vuoto meno timestamp di invio).

### 3.2 Recupero metriche obbligatorie post-run (`GET /api/v1/generation?id={gen_id}`)
Subito dopo ogni chiamata, il backend interroga l'endpoint `/generation` (con retry breve se non ancora indicizzato) e popola lo schema:

```python
class OpenRouterTelemetry(BaseModel):
    generation_id: str                  # es. "gen-17348..."
    model_requested: str
    model_actual: str | None = None
    provider_name: str | None = None    # Provider che ha realmente servito la richiesta
    provider_attempts: list[dict] = []  # Eventuali fallback 429/5xx

    # Latenze (ms)
    ttft_ms: float | None = None        # Time To First Token (streaming)
    total_latency_ms: float             # End-to-End wall clock

    # Token
    tokens_prompt: int = 0
    tokens_completion: int = 0
    tokens_reasoning: int = 0           # native_tokens_reasoning
    tokens_cached: int = 0              # native_tokens_cached
    tokens_total: int = 0

    # Costi
    cost_usd: float = 0.0               # total_cost reale da OpenRouter
    cost_eur: float = 0.0               # cost_usd * USD_TO_EUR_RATE
    cost_per_1000_eur: float = 0.0      # cost_eur * 1000 (proiezione 1.000 pratiche)
    cache_discount_usd: float = 0.0
```

> **Nota di design:** Il componente React `<TelemetryBanner />` viene montato nella parte superiore di tutte e 4 le schermate e mostra immediatamente a ogni run: **TTFT**, **Latenza Totale**, **Token Reasoning**, **Token Cached**, **Provider Name**, **Generation ID** (con pulsante copia) e **Costo proiettato / 1.000 pratiche (€)**.

---

## 4. Schema Database SQLite (Audit & Riproducibilità)

```sql
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    page_count INTEGER NOT NULL,
    doc_type TEXT,                      -- DAU, AIDA, Fattura, Altro
    quality_tag TEXT,                   -- S1_nativo, S2_scansione, S3_tabelle
    storage_path TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS benchmark_runs (
    id TEXT PRIMARY KEY,
    task TEXT NOT NULL,                 -- 'supervisor' | 'ocr' | 'fiscal_dm' | 'vlm'
    document_id TEXT REFERENCES documents(id),
    model_id TEXT NOT NULL,
    adapter_type TEXT NOT NULL,         -- 'openrouter' | 'local_http'
    test_config_json TEXT NOT NULL,     -- soglia, permutazioni, k, DPI, regole
    raw_input_json TEXT NOT NULL,
    raw_output_json TEXT NOT NULL,
    task_metrics_json TEXT NOT NULL,    -- metriche specifiche del task
    telemetry_json TEXT NOT NULL,       -- OpenRouterTelemetry serializzato
    ground_truth_json TEXT,
    created_at TEXT NOT NULL
);
```

---

## 5. Specifiche delle 4 Schermate (UI Diverse per Task)

Le 4 pagine condividono la sidebar di navigazione, lo stato del PDF caricato e il `<TelemetryBanner />`, ma hanno **controlli, input e visualizzazioni completamente diversi**.

### Schermata 1 — Supervisor (`SupervisorPage.tsx`)
* **Modelli target:** Decision Models (`perplexity/pplx-decider-flash-v1.3`, `cloudflare/clef-flash`, ecc. via `/decisions`) o LLM/local adapter.
* **UI Input:**
  - Stato sintetico del documento (JSON modificabile o generato dall'header del PDF caricato).
  - Lista delle **route chiuse** configurabili (`ROUTE_OCR`, `ROUTE_VALIDATION`, `ROUTE_DOC_GEN`, `ESCALATE_HITL`, `OTHER`).
  - Slider **Soglia di confidenza** (default `0.95` come da call con Mauro; confronto rapido con `0.90`).
  - Toggle **Test Option-Order Sensitivity**: lancia 4 permutazioni dell'ordine delle opzioni (`originale`, `inverso`, 2 casuali).
  - Toggle **Test Escape / OOD**: inietta un payload ambiguo/fuori dominio per verificare la scelta di `OTHER` o `refusal`.
* **UI Output / Metriche:**
  - Grafico a barre orizzontali delle **probabilità per ogni route**.
  - Badge **Decisione**: `AUTO` (verde se ≥ soglia) vs `ESCALATE_HITL` (giallo/rosso).
  - Matrice delle 4 permutazioni (evidenzia se la scelta cambia → *Position Bias*).
  - Pannello metriche aggregate (sulle run salvate): **Macro-F1**, **Recall su `ESCALATE_HITL`**, **Brier Score**, **ECE**, **Coverage vs Selective Risk**.

---

### Schermata 2 — OCR & Parsing (`OcrPage.tsx`)
* **Modelli target:** Modelli OCR / VLM compatti (OpenRouter vision oppure adapter locale per `MiniCPM-OCR 1.0`, `PaddleOCR-VL-1.8`, `GLM-OCR` + modulo separato **`MiniCPM-OCR Jev`**).
* **UI Input:**
  - Preview della pagina PDF selezionata con toggle **DPI** (`150` / `200` / `300`) e tag scenario (`S1 nativo` / `S2 scansione` / `S3 tabelle`).
  - Selettore **Modello Estrattore** + switch opzionale **Attiva Quality Gate (`MiniCPM-OCR Jev`)** con soglia `0.85`.
  - Box **Ground Truth** (incolla JSON o testo atteso per calcolare subito le metriche automatiche).
* **UI Output / Metriche:**
  - **Split View affiancato**: Immagine PDF originale a sinistra | Markdown/JSON estratto a destra (con highlight rosso/giallo per le celle segnalate da Jev `< 0.85`).
  - Card KPI separate (non un solo numero):
    - **CER (%)** e **WER (%)**
    - **Exact Match per classe di campo**: `Importi`, `Aliquote/Valute`, `Codici HS/TARIC`, `Date/ID`
    - **Extraction P / R / F1**
    - **TEDS** (fedeltà struttura tabelle) e **Row-Association / Link Accuracy**
    - **Provenance Hit Rate** (pagina + bounding box)
  - Se Jev è attivo: pannello dedicato con **AUROC** e **Error Recall @ < 0.85**.

---

### Schermata 3 — Validazione Fiscale Decision Model (`FiscalDmPage.tsx`)
* **Principio architetturale:** I calcoli aritmetici (imponibile, dazi, IVA, cambi, regex) li esegue **Python deterministico**; il Decision Model valuta solo **controlli semantici atomici** (es. coerenza descrizione merce ↔ codice HS, Incoterms ↔ spese accessorie).
* **UI Input:**
  - Step 1 (automatico): **Python Rule Gate** che mostra esiti `PASS` / `FAIL` per ogni regola matematica. Se una regola fallisce, badge *"Salta Decision Model → invia a VLM Validatore"*.
  - Step 2: Selettore **Modalità Query**: `Atomiche (1 regola = 1 chiamata noul)` vs `Multi-regola aggregata` (per misurare il calo di confidenza).
  - Dropdown **Esito Ground Truth**: `coerente`, `incoerente`, `rumore OCR ambiguo`, `dati insufficienti`.
  - Toggle **Temperature Scaling** (`T = 1.0` raw vs `T` tarato su dev set) per verificare la calibrazione.
* **UI Output / Metriche:**
  - Tabella per singola regola atomica con **Etichetta Predetta**, **Probabilità Grezza**, **Probabilità Calibrata**, **Esito vs Soglia 0.95**.
  - **Matrice di Confusione** (`TP`, `TN`, `FP`, `FN`) + **Recall Anomalie**, **FPR (False Alarm Rate)**, **Abstention Accuracy**.
  - Mini-grafico **Reliability Diagram** (confidenza media vs accuratezza reale).

---

### Schermata 4 — VLM Validatore Finale / Eccezioni (`VlmPage.tsx`)
* **Modelli target:** `qwen/qwen3.8-27b`, `google/gemma-4-31b-it`, `mistralai/NemoChonk-Nano-95B-A7B-Preview` (via OpenRouter `/chat/completions` con immagine PDF allegata).
* **UI Input:**
  - **Split View del caso d'eccezione**: immagine della pagina PDF originale + JSON estratto + **Motivo dell'escalation** (es. *"Regola Python IVA fallita"* oppure *"Decision Model confidenza 0.62 < 0.95"*).
  - Input **`k` per Consistency (`pass^k`)**: esegue la stessa eccezione `k = 1 / 3 / 5` volte in parallelo per verificare se il verdetto cambia.
  - Checkbox **Abilita Structured Output (`json_schema`)**.
* **UI Output / Metriche:**
  - **Spiegazione leggibile per operatore** (trasparenza AI Act) + **JSON strutturato validato**.
  - Card valutazione tecnica:
    - **Visual Cross-Check Recovery Rate** (ha corretto il dato letto male dall'OCR?)
    - **Root-Cause Localization** (campo/riga identificato correttamente vs GT)
    - **Groundedness della Motivazione** (evidenziazione di cifre/regole citate non presenti nel documento!)
    - **Non-Hallucination & Abstention** (capacità di dichiarare il dato mancante)
    - **Structured Output Error Rate**
    - **Consistency (`pass^k`)** (es. `3/3` verdetti identici)
    - **Reasoning Token Overhead** (rapporto `tokens_reasoning / tokens_total`, direttamente legato al costo)
  - Pulsante **Confronto Side-by-Side**: permette di rilanciare la stessa eccezione su un secondo modello VLM e affiancare le due risposte.

---

## 6. Fasi di Sviluppo (Milestones)

1. **Fase 1 — Scaffolding & OpenRouter Telemetry (Giorno 1)**
   - Init FastAPI + SQLite + Vite/React.
   - Implementazione `adapters/openrouter.py` con chiamata `/generation` e componente `<TelemetryBanner />`.
   - Verifica smoke test su un modello `decisions` e uno `chat/completions`.
2. **Fase 2 — Gestione PDF & Schermate Supervisor / VLM (Giorno 2)**
   - Endpoint upload PDF + rendering pagine con `PyMuPDF`.
   - Implementazione `SupervisorPage.tsx` (incluso test permutazioni opzioni).
   - Implementazione `VlmPage.tsx` (incluso `pass^k` e side-by-side).
3. **Fase 3 — Validazione Fiscale & OCR (Giorno 3)**
   - Implementazione `FiscalDmPage.tsx` con Python Rule Engine deterministico + toggle query atomiche vs aggregate.
   - Implementazione `OcrPage.tsx` con calcolo automatico CER/WER/Exact Match per classe + interfaccia `local_http.py` per OCR/Jev self-hosted.
4. **Fase 4 — Export & Smoke Test (Giorno 4)**
   - Endpoint `GET /api/export/csv?task=...` mappato sulle colonne di `DocFlow - Benchmark e Confronto Modelli`.
   - Esecuzione smoke test su `SUP-01..05`, `OCR-01..05`, `FIS-01..05` e `VLM-01..05`.

---

## 7. Checklist Operativa & Sicurezza

- [ ] **Chiave API solo backend:** `OPENROUTER_API_KEY` deve risiedere nel `.env` del backend FastAPI, **mai** esposta nel bundle frontend Vite (`VITE_*`).
- [ ] **Privacy PDF:** Per test via cloud OpenRouter, usare solo bolle **anonimizzate o sintetiche**.
- [ ] **Split Dev vs Test:** Tenere separati i documenti usati per tarare prompt e `Temperature Scaling` dai documenti di test finale.
- [ ] **Tasso di cambio fisso:** Configurare `USD_TO_EUR_RATE` nel `.env` e salvarlo in ogni record di `benchmark_runs` per confronti economici riproducibili nel tempo.
- [ ] **Timeout & Fallback tracking:** Loggare sempre `provider_attempts` così da individuare eventuali variazioni di prezzo o latenza dovute al routing automatico di OpenRouter.