"""Flexible synonym-based column mapping for Excel UAT trackers."""

from __future__ import annotations

import re
from collections import OrderedDict
from typing import Any

import pandas as pd

from uatflow.config import CANONICAL_COLUMNS


COLUMN_SYNONYMS: dict[str, list[str]] = {
    "sprint": ["sprint", "iteration", "release sprint", "sprint number", "sprint no", "sprint no", "cycle", "test cycle", "release", "wave"],
    "module": ["module", "area", "workspace", "menu", "workstream", "application area", "product area", "feature area", "business area", "epic"],
    "feature": ["feature", "sub feature", "sub-feature", "subfeature", "functionality", "user story", "uj name", "feature name"],
    "scenario": [
        "test scenario",
        "scenario",
        "test description",
        "test case description",
        "description",
        "verify",
        "validation point",
        "test scenario name",
        "business scenario",
        "test case name",
    ],
    "suite_id": ["test suite id", "suite id", "test suite", "ts id", "suite"],
    "test_case_id": ["test case id", "testcase id", "testcaseid", "tc id", "tcid", "tc", "test case", "case id", "test id"],
    "preconditions": ["preconditions", "precondition", "pre requisite", "prerequisite", "prerequisites"],
    "steps": ["test steps", "steps", "step", "execution steps", "test procedure", "procedure"],
    "test_data": ["test data", "data", "input data", "test input", "input"],
    "expected_result": ["expected result", "expected output", "expected", "expected outcome"],
    "actual_result": ["actual result", "actual output", "actual", "actual outcome", "observed result"],
    "tester": ["tester", "assignee", "assigned to", "owner", "executed by", "qa tester", "assigned tester"],
    "status": ["status", "execution status", "test status", "result", "execution result"],
    "remarks": ["remarks", "remark", "comments", "comment", "qa remarks", "notes"],
    "evidence_reference": [
        "evidence",
        "evidence ref",
        "evidence reference",
        "screenshot",
        "attachment",
        "proof",
    ],
    "defect_reference": [
        "defect",
        "defect ref",
        "defect reference",
        "bug id",
        "bug",
        "jira",
        "jira id",
    ],
    "execution_date": [
        "date",
        "execution date",
        "executed date",
        "test date",
        "run date",
        "actual execution date",
    ],
    "planned_date": ["planned date", "plan date", "target date", "scheduled date"],
    "updated_date": ["updated date", "last updated", "modified date", "last modified"],
}


def normalize_column_name(name: str) -> str:
    """Normalize a column name for case-insensitive, punctuation-tolerant matching."""
    text = "" if name is None else str(name)
    text = text.casefold().strip()
    return re.sub(r"[^a-z0-9]+", "", text)


def _tokenize_column_name(name: str) -> list[str]:
    text = "" if name is None else str(name)
    return re.findall(r"[a-z0-9]+", text.casefold())


def _score_column(raw_column: str, synonyms: list[str]) -> int:
    raw_norm = normalize_column_name(raw_column)
    raw_tokens = set(_tokenize_column_name(raw_column))
    best_score = 0

    for synonym in synonyms:
        synonym_norm = normalize_column_name(synonym)
        synonym_tokens = set(_tokenize_column_name(synonym))
        if not synonym_norm:
            continue

        if raw_norm == synonym_norm:
            best_score = max(best_score, 100)
            continue

        if synonym_norm == "testcase" and raw_norm != synonym_norm:
            continue

        if synonym_tokens and synonym_tokens.issubset(raw_tokens):
            best_score = max(best_score, 88)
            continue

        if len(synonym_norm) >= 4 and synonym_norm in raw_norm:
            best_score = max(best_score, 72)

    return best_score


def infer_column_mapping(columns: list[str]) -> dict[str, str]:
    """Infer a mapping from canonical field name to raw workbook column name."""
    mapping: OrderedDict[str, str] = OrderedDict()
    used_columns: set[str] = set()

    for canonical, synonyms in COLUMN_SYNONYMS.items():
        candidates: list[tuple[int, int, str]] = []
        for position, raw_column in enumerate(columns):
            if raw_column in used_columns:
                continue
            score = _score_column(raw_column, synonyms)
            if score >= 72:
                candidates.append((score, -position, raw_column))

        if candidates:
            candidates.sort(reverse=True)
            selected = candidates[0][2]
            mapping[canonical] = selected
            used_columns.add(selected)

    return dict(mapping)


def apply_column_mapping(df: pd.DataFrame, mapping: dict[str, str]) -> pd.DataFrame:
    """Add canonical convenience columns while preserving all original workbook columns."""
    normalized = df.copy()

    for canonical, raw_column in mapping.items():
        if raw_column not in normalized.columns:
            continue
        if canonical not in normalized.columns:
            normalized[canonical] = normalized[raw_column]

    return normalized


def get_mapping_diagnostics(
    columns: list[str],
    mapping: dict[str, str],
    canonical_columns: list[str] | None = None,
) -> dict[str, Any]:
    """Return mapping diagnostics for UI display and user trust checks."""
    canonical_columns = canonical_columns or CANONICAL_COLUMNS
    used_raw_columns = set(mapping.values())
    found_fields = {field: mapping[field] for field in canonical_columns if field in mapping}

    return {
        "found_fields": found_fields,
        "missing_fields": [field for field in canonical_columns if field not in mapping],
        "raw_columns_used": list(used_raw_columns),
        "unmapped_columns": [column for column in columns if column not in used_raw_columns],
    }
