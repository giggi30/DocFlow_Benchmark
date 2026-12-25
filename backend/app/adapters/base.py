from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.schemas.telemetry import OpenRouterTelemetry


class AdapterError(RuntimeError):
    """Errore generico proveniente da un adapter modello."""


class AdapterConfigError(AdapterError):
    """Errore di configurazione (es. OPENROUTER_API_KEY o URL locale mancante)."""


class BaseModelAdapter(ABC):
    """Interfaccia astratta unificata per OpenRouter e adapter HTTP self-hosted."""

    adapter_type: str

    @abstractmethod
    async def decide(
        self,
        *,
        model: str,
        state: Any,
        questions: dict[str, Any],
        timeout: float | None = None,
    ) -> tuple[dict[str, Any], OpenRouterTelemetry]:
        """Esegue una chiamata su modello Decision (choice / noul / score)."""

    @abstractmethod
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
        """Esegue una chiamata generativa / multimodale (LLM / VLM)."""
