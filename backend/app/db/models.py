from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from app.db.database import get_conn


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def insert_document(
    *,
    doc_id: str,
    filename: str,
    page_count: int,
    storage_path: str,
    doc_type: str | None = None,
    quality_tag: str | None = None,
) -> dict[str, Any]:
    created_at = utc_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO documents (id, filename, page_count, doc_type, quality_tag, storage_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (doc_id, filename, page_count, doc_type, quality_tag, storage_path, created_at),
        )
    return get_document(doc_id) or {}


def _row_to_document(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "filename": row["filename"],
        "page_count": row["page_count"],
        "doc_type": row["doc_type"],
        "quality_tag": row["quality_tag"],
        "storage_path": row["storage_path"],
        "created_at": row["created_at"],
    }


def list_documents() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
    return [_row_to_document(r) for r in rows]


def get_document(doc_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    return _row_to_document(row) if row else None


def insert_run(
    *,
    task: str,
    model_id: str,
    adapter_type: str,
    test_config: dict[str, Any],
    raw_input: dict[str, Any],
    raw_output: dict[str, Any],
    task_metrics: dict[str, Any],
    telemetry: dict[str, Any],
    document_id: str | None = None,
    ground_truth: dict[str, Any] | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    rid = run_id or new_id(task[:4].lower().rstrip("_"))
    created_at = utc_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO benchmark_runs (
                id, task, document_id, model_id, adapter_type,
                test_config_json, raw_input_json, raw_output_json,
                task_metrics_json, telemetry_json, ground_truth_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rid,
                task,
                document_id,
                model_id,
                adapter_type,
                json.dumps(test_config, ensure_ascii=False),
                json.dumps(raw_input, ensure_ascii=False),
                json.dumps(raw_output, ensure_ascii=False),
                json.dumps(task_metrics, ensure_ascii=False),
                json.dumps(telemetry, ensure_ascii=False),
                json.dumps(ground_truth, ensure_ascii=False) if ground_truth is not None else None,
                created_at,
            ),
        )
    return get_run(rid) or {}


def _row_to_run(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "task": row["task"],
        "document_id": row["document_id"],
        "model_id": row["model_id"],
        "adapter_type": row["adapter_type"],
        "test_config": json.loads(row["test_config_json"]),
        "raw_input": json.loads(row["raw_input_json"]),
        "raw_output": json.loads(row["raw_output_json"]),
        "task_metrics": json.loads(row["task_metrics_json"]),
        "telemetry": json.loads(row["telemetry_json"]),
        "ground_truth": json.loads(row["ground_truth_json"]) if row["ground_truth_json"] else None,
        "created_at": row["created_at"],
    }


def list_runs(task: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if task:
            rows = conn.execute(
                "SELECT * FROM benchmark_runs WHERE task = ? ORDER BY created_at DESC LIMIT ?",
                (task, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM benchmark_runs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [_row_to_run(r) for r in rows]


def get_run(run_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM benchmark_runs WHERE id = ?", (run_id,)).fetchone()
    return _row_to_run(row) if row else None


def delete_run(run_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM benchmark_runs WHERE id = ?", (run_id,))
    return cur.rowcount > 0
