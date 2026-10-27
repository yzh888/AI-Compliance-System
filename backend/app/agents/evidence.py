"""Traceability helpers shared by all agents (NFR T01, P01, M02)."""

from __future__ import annotations

import re


def normalise(text: str) -> str:
    text = text.replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip().lower()


def quote_in_source(quote: str | None, source: str) -> bool:
    """A quotation is only accepted if it appears verbatim (ignoring spacing/case) in its source."""
    return bool(quote) and normalise(quote) in normalise(source)


def sentences(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text).strip()
    return [s.strip() for s in re.split(r"(?<=[.;:])\s+(?=[A-Z0-9(])", flat) if s.strip()]


def split_sections(text: str) -> list[tuple[str, str, str]]:
    """Split '1. HEADING' style documents into (number, heading, body)."""
    parts = re.split(r"^\s*(\d+)\.\s+([A-Z][A-Z &/-]+)\s*$", text, flags=re.M)
    return [(parts[i], parts[i + 1].strip(), parts[i + 2].strip()) for i in range(1, len(parts) - 2, 3)]


_CONFIDENCE_WORDS = {"very high": 0.95, "high": 0.9, "medium": 0.7, "moderate": 0.7, "low": 0.5, "very low": 0.3}


def to_confidence(value, default: float | None = None) -> float:
    """Model confidence as a number in [0, 1]. Real models sometimes answer 'high' or '85%'."""
    if isinstance(value, str):
        word = value.strip().lower()
        if word in _CONFIDENCE_WORDS:
            return _CONFIDENCE_WORDS[word]
        if word.endswith("%"):
            value = float(word[:-1]) / 100
    if value is None:
        if default is None:
            raise ValueError("confidence is missing")
        return default
    number = float(value)
    return max(0.0, min(1.0, number / 100 if number > 1 else number))
