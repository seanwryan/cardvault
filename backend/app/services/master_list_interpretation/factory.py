"""Factory for master-list interpreters from app settings."""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Dict, Optional

from app.core.config import Settings, get_settings
from app.services.master_list_interpretation.ai import (
    AIInterpreter,
    AIProviderClient,
    NullAIProviderClient,
    extract_json_object,
)
from app.services.master_list_interpretation.base import MasterListInterpreter
from app.services.master_list_interpretation.deterministic import DeterministicInterpreter
from app.services.master_list_interpretation.hybrid import HybridInterpreter


class OpenAICompatibleClient(AIProviderClient):
    """Minimal OpenAI-compatible chat completions client for structured JSON."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 45.0,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def complete_json(self, *, system: str, user: str) -> Dict[str, Any]:
        url = f"{self.base_url}/chat/completions"
        body = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
        content = (
            payload.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
        )
        return extract_json_object(content)


def build_ai_client(settings: Settings) -> Optional[AIProviderClient]:
    provider = (settings.master_list_ai_provider or "").strip().lower()
    if not provider:
        return None
    model = (settings.master_list_ai_model or "").strip()
    if provider in {"mock", "null", "none"}:
        return NullAIProviderClient()
    if provider in {"openai", "openai_compatible", "compatible"}:
        api_key = (settings.master_list_ai_api_key or "").strip()
        if not api_key or not model:
            return None
        return OpenAICompatibleClient(
            api_key=api_key,
            model=model,
            base_url=settings.master_list_ai_base_url or "https://api.openai.com/v1",
        )
    # Unknown provider → treat as unavailable
    return None


def get_master_list_interpreter(
    settings: Optional[Settings] = None,
    *,
    ai_client: Optional[AIProviderClient] = None,
) -> MasterListInterpreter:
    """Return the configured interpreter.

    AI is optional. When hybrid mode has no provider, HybridInterpreter still
    runs and falls back to deterministic parsing with review warnings.
    """
    cfg = settings or get_settings()
    mode = (cfg.master_list_interpreter or "deterministic").strip().lower()
    deterministic = DeterministicInterpreter()

    if mode in {"deterministic", "det", "rules"}:
        return deterministic

    client = ai_client if ai_client is not None else build_ai_client(cfg)
    ai = AIInterpreter(client=client) if client is not None else AIInterpreter(client=None)
    if mode in {"hybrid", "ai", "ai_assisted"}:
        return HybridInterpreter(deterministic=deterministic, ai=ai)

    # Safe default
    return deterministic
