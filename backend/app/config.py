"""Runtime settings, read from environment variables (or backend/.env)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


_load_dotenv(BACKEND_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    # "mock" runs fully offline with deterministic answers (safe for the on-site demo).
    # "openai" talks to any OpenAI-compatible endpoint: OpenAI, Groq, DeepSeek, or a
    # local Ollama server at http://localhost:11434/v1.
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "mock"))
    llm_base_url: str = field(default_factory=lambda: os.getenv("LLM_BASE_URL", "http://localhost:11434/v1"))
    llm_api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", "ollama"))
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "qwen2.5:7b"))
    llm_timeout_s: float = field(default_factory=lambda: float(os.getenv("LLM_TIMEOUT_S", "60")))
    # Reasoning models (e.g. the course's Qwen3 on vLLM) "think" before answering, which is slow
    # and can hit the proxy's gateway timeout; the agents only need the final JSON.
    llm_disable_thinking: bool = field(default_factory=lambda: _bool("LLM_DISABLE_THINKING", False))
    llm_max_tokens: int = field(default_factory=lambda: int(os.getenv("LLM_MAX_TOKENS", "0")))
    # Independent model calls (contract batches, policy bulletins, risk batches) are sent in
    # parallel, at most this many at once, so a shared course server is not flooded.
    llm_max_concurrency: int = field(default_factory=lambda: max(1, int(os.getenv("LLM_MAX_CONCURRENCY", "4"))))

    # Below this confidence a finding needs human review (UC-01 7a).
    review_confidence_threshold: float = field(
        default_factory=lambda: float(os.getenv("REVIEW_CONFIDENCE_THRESHOLD", "0.6")))
    # Policy Agent threshold t for plain-language suggestions (UC P02 step 5).
    policy_suggestion_threshold: float = field(
        default_factory=lambda: float(os.getenv("POLICY_SUGGESTION_THRESHOLD", "0.75")))
    policy_suggestions_enabled: bool = field(default_factory=lambda: _bool("POLICY_SUGGESTIONS_ENABLED", True))
    contract_policy_compare_enabled: bool = field(default_factory=lambda: _bool("CONTRACT_POLICY_COMPARE", True))

    # Daily Policy cycle (also runs once at start-up); 0 = start-up only.
    policy_cycle_interval_s: int = field(default_factory=lambda: int(os.getenv("POLICY_CYCLE_INTERVAL_S", "86400")))
    scan_timeout_s: float = field(default_factory=lambda: float(os.getenv("SCAN_TIMEOUT_S", "8")))
    cors_origins: list[str] = field(
        default_factory=lambda: os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","))


settings = Settings()
