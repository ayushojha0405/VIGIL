"""Shared text preprocessing utilities for VIGIL ML training and inference pipelines."""

import re
import unicodedata

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\xad]")
_WHITESPACE_RE = re.compile(r"\s+")


def preprocess_for_tfidf(text: str) -> str:
    """Normalize Unicode, zero-width characters, casing, and whitespace for TF-IDF."""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = _ZERO_WIDTH_RE.sub("", normalized)
    return _WHITESPACE_RE.sub(" ", normalized).strip().lower()
