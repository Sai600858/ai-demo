"""Lightweight environment variable validation without printing secret values."""
from __future__ import annotations

import os


VALID_STORAGE = ("memory", "postgres")
VALID_LLM = ("rules", "llm")


def validate_env() -> dict[str, str | bool]:
    """Validate runtime configuration and return non-sensitive summary flags."""
    storage = os.getenv("REPAIRFLOW_STORAGE", "memory").strip().lower()
    if storage not in VALID_STORAGE:
        raise ValueError(f"REPAIRFLOW_STORAGE must be one of {VALID_STORAGE}, got {storage!r}")

    llm_mode = os.getenv("REPAIRFLOW_LLM", "rules").strip().lower()
    if llm_mode not in VALID_LLM:
        raise ValueError(f"REPAIRFLOW_LLM must be one of {VALID_LLM}, got {llm_mode!r}")

    has_openai_key = bool(os.getenv("OPENAI_API_KEY", "").strip())
    if llm_mode == "llm" and not has_openai_key:
        raise ValueError("OPENAI_API_KEY must be set when REPAIRFLOW_LLM=llm")

    tracing_enabled = os.getenv("LANGSMITH_TRACING", "false").strip().lower() == "true"
    has_langsmith_key = bool(os.getenv("LANGSMITH_API_KEY", "").strip())
    if tracing_enabled and not has_langsmith_key:
        raise ValueError("LANGSMITH_API_KEY must be set when LANGSMITH_TRACING=true")

    return {
        "storage": storage,
        "llm_mode": llm_mode,
        "tracing_enabled": tracing_enabled,
        "openai_model": os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip(),
        "langsmith_project": os.getenv("LANGSMITH_PROJECT", "repairflow-ai").strip(),
        "has_openai_key": has_openai_key,
        "has_langsmith_key": has_langsmith_key,
    }
