"""Shared validation utilities for VIGIL transcript and event schemas."""

import math
from typing import Any


def validate_non_blank_str(value: Any, *, field_name: str, strip: bool = True) -> str:
    """Ensure a value is a non-empty string containing non-whitespace characters."""
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    if not value.strip():
        raise ValueError(f"{field_name} must not be empty or whitespace")
    return value.strip() if strip else value


def parse_timestamp_seconds(value: Any) -> float:
    """Parse numeric seconds or MM:SS / HH:MM:SS duration strings into non-negative seconds."""
    if isinstance(value, bool):
        raise ValueError("timestamp must be a number or duration string, not boolean")

    if isinstance(value, (int, float)):
        seconds = float(value)
        if not math.isfinite(seconds) or seconds < 0.0:
            raise ValueError("timestamp must be a finite non-negative number")
        return seconds

    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            raise ValueError("timestamp string must not be empty")

        if ":" in raw:
            parts = raw.split(":")
            if len(parts) not in (2, 3):
                raise ValueError(
                    "duration timestamp must use MM:SS or HH:MM:SS format"
                )
            try:
                if len(parts) == 2:
                    hours = 0
                    minutes = int(parts[0])
                    secs = float(parts[1])
                else:
                    hours = int(parts[0])
                    minutes = int(parts[1])
                    secs = float(parts[2])
            except ValueError as exc:
                raise ValueError(f"invalid duration timestamp '{raw}'") from exc

            if hours < 0 or not (0 <= minutes < 60) or not math.isfinite(secs) or not (0.0 <= secs < 60.0):
                raise ValueError(f"duration timestamp components out of range in '{raw}'")
            return float(hours * 3600 + minutes * 60) + secs

        try:
            seconds = float(raw)
        except ValueError as exc:
            raise ValueError(f"invalid numeric timestamp '{raw}'") from exc

        if not math.isfinite(seconds) or seconds < 0.0:
            raise ValueError("timestamp must be a finite non-negative number")
        return seconds

    raise ValueError("timestamp must be a non-negative float, int, or MM:SS / HH:MM:SS string")
