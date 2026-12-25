# DocFlow_Benchmark

Suite web localhost per eseguire benchmark *live* sui modelli candidati di **DocFlow** via **OpenRouter API** (con fallback HTTP per modelli self-hosted).

## Stato Attuale — Fase 1 (Scaffolding & OpenRouter Telemetry)

- **Backend (`backend/`):** Python 3.12 + FastAPI + SQLite (`documents`, `benchmark_runs` in modalità WAL) + `OpenRouterAdapter` (`POST /api/v1/decisions`, `POST /api/v1/chat/completions` streaming con **TTFT** reale lato client, `GET /api/v1/generation?id=...` con retry/backoff, `GET /api/v1/models`, tracking `provider_attempts` e conversione `USD_TO_EUR_RATE`).
- **Frontend (`frontend/`):** React 18 + TypeScript + Vite + TailwindCSS + `<TelemetryBanner />` + `<ModelSelector />` + console smoke test per `/decisions` e `/chat/completions` + storico run SQLite.
- **Test senza API key:** suite `pytest` con `httpx.MockTransport` che valida serializzazione, streaming SSE/TTFT, retry 404/429, calcoli costo USD→EUR e persistenza SQLite.
- **Script CLI pronto per test live:** `backend/scripts/smoke_openrouter.py`.

## Configurazione (quando avrai la chiave OpenRouter)

```bash
cp backend/.env.example backend/.env
# inserisci OPENROUTER_API_KEY in backend/.env (mai in VITE_*)
```

## Avvio Locale

```bash
./start.sh
```
- Backend FastAPI: `http://127.0.0.1:8000` (`/docs` per Swagger)
- Frontend Vite: `http://localhost:5173`

Senza API key puoi comunque provare la UI attivando **Modalità simulata** (marca esplicitamente ogni run con `SIMULATED` e `sim-...`).

## Verifica

```bash
# Test backend (nessuna API key richiesta)
backend/.venv/bin/pytest -c backend/pyproject.toml -q backend/tests

# Smoke test live (dopo aver impostato backend/.env)
cd backend && .venv/bin/python scripts/smoke_openrouter.py

# Build frontend
npm run build --prefix frontend
```
