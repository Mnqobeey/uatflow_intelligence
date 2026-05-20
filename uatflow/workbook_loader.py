"""Workbook loading helpers for UATFlow Intelligence."""

from __future__ import annotations

from io import BytesIO
from typing import BinaryIO

import pandas as pd

from uatflow.column_mapping import COLUMN_SYNONYMS, normalize_column_name
from uatflow.utils import clean_text, is_blank


HEADER_KEYWORDS = [
    "sprint",
    "module",
    "setting",
    "feature",
    "scenario",
    "test",
    "test case",
    "tc",
    "expected",
    "actual",
    "status",
    "remarks",
    "remark",
    "comment",
    "evidence",
    "defect",
    "assignee",
    "assigned",
    "owner",
    "testera",
    "testerd",
    "testerc",
    "testerb",
    "testere",
]

GROUP_HEADER_NAMES = {"testera", "testerd", "testerc", "testerb", "testere", "testerc", "mobile", "android", "ios", "web"}
SUBHEADER_TERMS = {
    "status",
    "evidence",
    "remarks",
    "remark",
    "comments",
    "comment",
    "defect",
    "executiondate",
    "date",
}


def _seek_start(uploaded_file: BinaryIO | BytesIO) -> None:
    if hasattr(uploaded_file, "seek"):
        uploaded_file.seek(0)


def make_unique_columns(columns: list[str]) -> list[str]:
    """Make duplicate column labels unique using pandas-style suffixes."""
    seen: dict[str, int] = {}
    deduped: list[str] = []
    for idx, column in enumerate(columns, start=1):
        name = clean_text(column) or f"Unnamed_{idx}"
        count = seen.get(name, 0)
        seen[name] = count + 1
        deduped.append(name if count == 0 else f"{name}.{count}")
    return deduped


def _header_score(row: pd.Series) -> int:
    values = [clean_text(value) for value in row.tolist()]
    non_empty = [value for value in values if value]
    if not non_empty:
        return 0

    known_header_terms = {normalize_column_name(term) for term in HEADER_KEYWORDS}
    keyword_hits = 0
    for value in non_empty:
        norm = normalize_column_name(value)
        if norm in known_header_terms:
            keyword_hits += 1
        elif any(term and term in norm for term in known_header_terms if len(term) >= 5):
            keyword_hits += 1

    return keyword_hits * 12 + min(len(non_empty), 40)


def detect_header_row(raw_df: pd.DataFrame) -> int:
    """Detect the most likely header row by scanning the first 15 rows."""
    if raw_df is None or raw_df.empty:
        return 0

    scan_count = min(15, len(raw_df))
    best_row_index = 0
    best_score = -1

    for row_index in range(scan_count):
        score = _header_score(raw_df.iloc[row_index])
        if score > best_score:
            best_score = score
            best_row_index = row_index

    return best_row_index


def _row_values(raw_df: pd.DataFrame, row_index: int) -> list[str]:
    if row_index < 0 or row_index >= len(raw_df):
        return [""] * len(raw_df.columns)
    return [clean_text(value) for value in raw_df.iloc[row_index].tolist()]


def _ffill_groups(values: list[str]) -> list[str]:
    filled: list[str] = []
    current = ""
    for value in values:
        if value:
            current = value
        filled.append(current)
    return filled


def _subheader_count(values: list[str]) -> int:
    count = 0
    for value in values:
        norm = normalize_column_name(value)
        if norm in SUBHEADER_TERMS or any(term in norm for term in ["status", "evidence", "remark", "comment", "defect"]):
            count += 1
    return count


def _nonempty_count(values: list[str]) -> int:
    return sum(1 for value in values if value)


def _looks_like_group_row(values: list[str]) -> bool:
    nonempty = [value for value in values if value]
    if len(nonempty) < 2:
        return False
    normalized = [normalize_column_name(value) for value in nonempty]
    return any(value in GROUP_HEADER_NAMES for value in normalized) or len(nonempty) >= 3


def _combine_header_rows(group_values: list[str], subheader_values: list[str]) -> list[str]:
    filled_groups = _ffill_groups(group_values)
    combined: list[str] = []

    for position, subheader in enumerate(subheader_values):
        group = filled_groups[position] if position < len(filled_groups) else ""
        raw_group = group_values[position] if position < len(group_values) else ""

        group_norm = normalize_column_name(group)
        subheader_norm = normalize_column_name(subheader)

        if subheader and group and group_norm != subheader_norm:
            combined.append(f"{group} {subheader}")
        elif subheader:
            combined.append(subheader)
        elif raw_group:
            combined.append(raw_group)
        elif group:
            combined.append(group)
        else:
            combined.append(f"Unnamed_{position + 1}")

    return make_unique_columns(combined)


def build_columns_from_possible_multirow_header(raw_df: pd.DataFrame, header_row_index: int) -> list[str]:
    """Build column names from a normal or two-row grouped tracker header."""
    if raw_df is None or raw_df.empty:
        return []

    current = _row_values(raw_df, header_row_index)
    previous = _row_values(raw_df, header_row_index - 1)
    next_row = _row_values(raw_df, header_row_index + 1)

    current_subheaders = _subheader_count(current)
    previous_nonempty = _nonempty_count(previous)
    next_subheaders = _subheader_count(next_row)

    if current_subheaders >= 3 and previous_nonempty >= 2 and _looks_like_group_row(previous):
        return _combine_header_rows(previous, current)

    if next_subheaders >= 3 and _looks_like_group_row(current):
        return _combine_header_rows(current, next_row)

    return make_unique_columns(current)


def _uses_next_row_as_subheader(raw_df: pd.DataFrame, header_row_index: int) -> bool:
    current = _row_values(raw_df, header_row_index)
    next_row = _row_values(raw_df, header_row_index + 1)
    return _subheader_count(next_row) >= 3 and _looks_like_group_row(current)


def _preview_rows(raw_df: pd.DataFrame, max_rows: int = 5, max_columns: int = 12) -> list[dict[str, str]]:
    preview: list[dict[str, str]] = []
    if raw_df is None or raw_df.empty:
        return preview
    for row_index in range(min(max_rows, len(raw_df))):
        row_preview = {
            str(column): clean_text(raw_df.iloc[row_index, column])
            for column in range(min(max_columns, len(raw_df.columns)))
        }
        preview.append(row_preview)
    return preview


def clean_raw_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Clean a raw sheet without aggressively deleting useful workbook data."""
    if df is None or df.empty:
        return pd.DataFrame()

    raw_shape = df.shape
    raw_preview = _preview_rows(df)
    raw_columns = [str(column) for column in list(df.columns)[:10]]

    working = df.dropna(axis=1, how="all")
    if working.empty:
        return pd.DataFrame()

    header_row_index = detect_header_row(working)
    headers = build_columns_from_possible_multirow_header(working, header_row_index)
    data_start_row_index = header_row_index + 2 if _uses_next_row_as_subheader(working, header_row_index) else header_row_index + 1

    data = working.iloc[data_start_row_index:].copy()
    data.columns = headers
    excel_row_numbers = pd.Series([int(row_index) + 1 for row_index in data.index], index=data.index)
    data = data.dropna(axis=0, how="all").dropna(axis=1, how="all")
    data["_excel_row_number"] = excel_row_numbers.loc[data.index].tolist()
    data.columns = make_unique_columns([str(column).strip() for column in data.columns])
    cleaned = data.reset_index(drop=True)
    cleaned.attrs["workbook_diagnostics"] = {
        "raw_shape_before_cleaning": raw_shape,
        "cleaned_shape": cleaned.shape,
        "first_10_raw_column_names": raw_columns,
        "first_20_cleaned_column_names": [str(column) for column in list(cleaned.columns)[:20]],
        "first_5_rows_preview": raw_preview,
        "detected_header_row_index": int(header_row_index),
        "data_start_row_index": int(data_start_row_index),
    }
    return cleaned


def load_workbook_sheets(uploaded_file: BinaryIO | BytesIO) -> dict[str, pd.DataFrame]:
    """Read all sheets from an uploaded .xlsx workbook."""
    _seek_start(uploaded_file)
    excel_file = pd.ExcelFile(uploaded_file, engine="openpyxl")
    sheets: dict[str, pd.DataFrame] = {}

    for sheet_name in excel_file.sheet_names:
        raw_df = excel_file.parse(sheet_name, header=None, dtype=object)
        sheets[sheet_name] = clean_raw_dataframe(raw_df)

    _seek_start(uploaded_file)
    return sheets


def load_workbook_sheets_with_diagnostics(
    uploaded_file: BinaryIO | BytesIO,
) -> tuple[dict[str, pd.DataFrame], dict[str, dict[str, object]]]:
    """Read workbook sheets and return per-sheet parsing diagnostics."""
    sheets = load_workbook_sheets(uploaded_file)
    diagnostics = {
        sheet_name: dict(df.attrs.get("workbook_diagnostics", {}))
        for sheet_name, df in sheets.items()
    }
    return sheets, diagnostics


def _sheet_score(sheet_name: str, df: pd.DataFrame) -> int:
    if df is None or df.empty:
        return 0

    lowered_sheet = sheet_name.casefold()
    score = min(len(df), 400) // 4
    normalized_columns = [normalize_column_name(column) for column in df.columns]
    mapping_terms = {canonical: [normalize_column_name(term) for term in synonyms] for canonical, synonyms in COLUMN_SYNONYMS.items()}

    field_weights = {
        "test_case_id": 70,
        "steps": 45,
        "expected_result": 45,
        "scenario": 35,
        "sprint": 25,
        "status": 20,
        "remarks": 12,
        "evidence_reference": 12,
        "module": 20,
        "feature": 15,
    }

    for canonical, weight in field_weights.items():
        terms = mapping_terms.get(canonical, [])
        if any(column in terms or any(term and term in column for term in terms if len(term) >= 4) for column in normalized_columns):
            score += weight

    if "test cases" in lowered_sheet or "testcases" in lowered_sheet:
        score += 80
    if any(term in lowered_sheet for term in ["summary", "coverage", "defect", "list", "individual tracker"]):
        score -= 180
    if "daily coverage" in lowered_sheet:
        score -= 220

    has_expected_or_steps = any(
        any(term in column for term in ["expected", "teststeps", "steps"]) for column in normalized_columns
    )
    has_summary_shape = {"date", "country", "channel"}.issubset(set(normalized_columns))
    if has_summary_shape and not has_expected_or_steps:
        score -= 180

    return score


def get_candidate_sheets(sheets: dict[str, pd.DataFrame]) -> list[str]:
    """Return sheet names ordered by likelihood of being the UAT tracker."""
    if len(sheets) <= 1:
        return list(sheets.keys())

    scored = sorted(
        ((sheet_name, _sheet_score(sheet_name, df)) for sheet_name, df in sheets.items()),
        key=lambda item: item[1],
        reverse=True,
    )
    return [sheet_name for sheet_name, _score in scored]
