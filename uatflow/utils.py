"""Small shared helpers."""

from __future__ import annotations

import math
import re
from typing import Any


def is_blank(value: Any) -> bool:
    """Return True when a workbook cell should be treated as empty."""
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    text = str(value).strip()
    return text == "" or text.lower() in {"nan", "none", "null"}


def clean_text(value: Any) -> str:
    """Convert a workbook cell to compact display text without losing content."""
    if is_blank(value):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def first_existing_column(columns: list[str], candidates: list[str]) -> str | None:
    """Return the first candidate column present in columns."""
    column_set = set(columns)
    for candidate in candidates:
        if candidate in column_set:
            return candidate
    return None
