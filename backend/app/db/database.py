from __future__ import annotations

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from app.config import get_settings


SCHEMA_SQL = """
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
    task TEXT NOT NULL,                 -- 'supervisor' | 'ocr' | 'fiscal_dm' | 'vlm' | 'smoke_decisions' | 'smoke_chat'
    document_id TEXT REFERENCES documents(id) ON DELETE SET NULL,
    model_id TEXT NOT NULL,
    adapter_type TEXT NOT NULL,         -- 'openrouter' | 'local_http' | 'mock'
    test_config_json TEXT NOT NULL,     -- soglia, permutazioni, k, DPI, regole, usd_to_eur_rate
    raw_input_json TEXT NOT NULL,
    raw_output_json TEXT NOT NULL,
    task_metrics_json TEXT NOT NULL,    -- metriche specifiche del task
    telemetry_json TEXT NOT NULL,       -- OpenRouterTelemetry serializzato
    ground_truth_json TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_benchmark_runs_task ON benchmark_runs(task, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_benchmark_runs_model ON benchmark_runs(model_id);
"""


def get_db_path() -> Path:
    path = get_settings().resolved_db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def init_db(db_path: Path | None = None) -> None:
    target = db_path or get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(target)) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.executescript(SCHEMA_SQL)
        conn.commit()


@contextmanager
def get_conn(db_path: Path | None = None) -> Generator[sqlite3.Connection, None, None]:
    target = db_path or get_db_path()
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
