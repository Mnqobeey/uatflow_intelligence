"""Data normalization and tester-specific status handling."""

from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any

import pandas as pd

from uatflow.column_mapping import normalize_column_name
from uatflow.config import EVIDENCE_REQUIRED_STATUSES
from uatflow.utils import clean_text, is_blank


STATUS_ALIASES = {
    "pass": "Pass",
    "passed": "Pass",
    "success": "Pass",
    "successful": "Pass",
    "fail": "Fail",
    "failed": "Fail",
    "failure": "Fail",
    "block": "Blocked",
    "blocked": "Blocked",
    "blocking": "Blocked",
    "blocker": "Blocked",
    "norun": "No Run",
    "notrun": "No Run",
    "notexecuted": "No Run",
    "noexecution": "No Run",
    "notstarted": "No Run",
    "pendingexecution": "No Run",
    "pending": "No Run",
    "na": "Not Applicable",
    "n/a": "Not Applicable",
    "notapplicable": "Not Applicable",
    "notapp": "Not Applicable",
    "defer": "Deferred",
    "deferred": "Deferred",
}

NUMERIC_DATE_RE = re.compile(r"^(\d{1,4})([/-])(\d{1,2})\2(\d{1,4})$")

FIELD_KEYWORDS = {
    "status": ["status", "executionstatus", "teststatus"],
    "evidence": ["evidence", "screenshot", "filelink", "proof", "attachment"],
    "remarks": ["remarks", "remark", "comments", "comment", "notes"],
    "defect": ["defect", "bug", "jira"],
}

ASSIGNMENT_KEYWORDS = ["assignee", "assigned", "assignedto", "tester", "owner", "executedby"]

DATE_FIELD_SYNONYMS = {
    "execution_date": [
        "date",
        "execution date",
        "android execution date",
        "ios execution date",
        "mobile execution date",
        "executed date",
        "test date",
        "run date",
        "actual execution date",
    ],
    "planned_date": ["planned date", "plan date", "target date", "scheduled date"],
    "updated_date": ["updated date", "last updated", "modified date", "last modified"],
}

CHANNELS = ["Mobile", "Android", "IOS", "WEB"]
CHANNEL_ALIASES = {
    "Mobile": ["mobile"],
    "Android": ["android"],
    "IOS": ["ios", "iphone", "ipad"],
    "WEB": ["web"],
}
GENERIC_CHANNEL = "Generic"


def normalize_text_cell(value: Any) -> str:
    """Normalize a cell for display and rule checks."""
    return clean_text(value)


def _matches_date_field(column_name: str, field_name: str) -> bool:
    column_norm = normalize_column_name(column_name)
    for synonym in DATE_FIELD_SYNONYMS[field_name]:
        synonym_norm = normalize_column_name(synonym)
        if column_norm == synonym_norm or synonym_norm in column_norm:
            return True
    return False


def detect_date_columns(df: pd.DataFrame) -> dict[str, str]:
    """Detect likely execution, planned, and updated date columns."""
    if df is None or df.empty:
        return {}

    detected: dict[str, str] = {}
    for canonical in ["execution_date", "planned_date", "updated_date"]:
        if canonical in df.columns:
            detected[canonical] = canonical

    for column in df.columns:
        column_text = str(column)
        if column_text.startswith("_"):
            continue
        for canonical in ["execution_date", "planned_date", "updated_date"]:
            if canonical in detected:
                continue
            if _matches_date_field(column_text, canonical):
                parsed = parse_date_column(df[column_text])
                if parsed.notna().any():
                    detected[canonical] = column_text
    return detected


def _clean_date_text(value: Any) -> str:
    text = clean_text(str(value).replace("\xa0", " "))
    if not text:
        return ""

    text = re.sub(r"([/-]){2,}", r"\1", text)
    text = re.sub(r"^(\d{1,2})([/-])(\d{2})(\d{4})$", r"\1\2\3\2\4", text)

    year_match = re.fullmatch(r"(\d{1,2}[/-]\d{1,2}[/-])(\d{5})", text)
    if year_match:
        year = year_match.group(2)
        if year.startswith("20"):
            text = f"{year_match.group(1)}{year[:3]}{year[-1]}"
    return text


def _normalize_year(year: int) -> int:
    if year < 100:
        return year + 2000
    return year


def _parse_numeric_date(text: str) -> pd.Timestamp:
    match = NUMERIC_DATE_RE.fullmatch(text)
    if not match:
        return pd.NaT

    first = int(match.group(1))
    separator = match.group(2)
    middle = int(match.group(3))
    last = int(match.group(4))

    if len(match.group(1)) == 4:
        year = first
        if separator == "/" and last <= 12:
            day = middle
            month = last
        else:
            month = middle
            day = last
    else:
        day = first
        month = middle
        year = _normalize_year(last)

    try:
        return pd.Timestamp(year=year, month=month, day=day).normalize()
    except ValueError:
        return pd.NaT


def parse_mixed_date(value: Any) -> pd.Timestamp:
    """Parse one workbook date value, including common text formats and Excel serials."""
    if is_blank(value):
        return pd.NaT
    if isinstance(value, pd.Timestamp):
        return value.normalize()
    if isinstance(value, datetime):
        return pd.Timestamp(value).normalize()
    if isinstance(value, date):
        return pd.Timestamp(value).normalize()

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 1 <= float(value) <= 80000:
            return (pd.Timestamp("1899-12-30") + pd.to_timedelta(float(value), unit="D")).normalize()
        return pd.NaT

    text = _clean_date_text(value)
    if not text:
        return pd.NaT
    if re.fullmatch(r"\d{1,5}(?:\.0)?", text):
        number = float(text)
        if 1 <= number <= 80000:
            return (pd.Timestamp("1899-12-30") + pd.to_timedelta(number, unit="D")).normalize()

    numeric_date = _parse_numeric_date(text)
    if NUMERIC_DATE_RE.fullmatch(text):
        return numeric_date

    if re.fullmatch(r"\d{4}[/-]\d{1,2}[/-]\d{1,2}", text):
        dayfirst_options = [False]
    elif re.fullmatch(r"\d{1,2}[/-]\d{1,2}[/-]\d{4}", text):
        dayfirst_options = [True]
    else:
        dayfirst_options = [True, False]

    for dayfirst in dayfirst_options:
        parsed = pd.to_datetime(text, errors="coerce", dayfirst=dayfirst)
        if not pd.isna(parsed):
            return pd.Timestamp(parsed).normalize()
    return pd.NaT


def parse_date_series(series: pd.Series) -> pd.Series:
    """Parse workbook dates using day/month order for ambiguous numeric dates."""
    return pd.to_datetime(series.apply(parse_mixed_date), errors="coerce")


def parse_date_column(series: pd.Series) -> pd.Series:
    """Parse workbook dates safely using the project date standard."""
    return parse_date_series(series)


def get_report_date_options(df: pd.DataFrame, date_columns: dict[str, str] | None = None) -> list[date]:
    """Return unique report date options detected from workbook date columns."""
    if df is None or df.empty:
        return []
    columns = date_columns or detect_date_columns(df)
    dates: set[date] = set()
    for column in columns.values():
        if column in df.columns:
            parsed = parse_date_series(df[column])
            dates.update(value.date() for value in parsed.dropna().tolist())
    return sorted(dates)


def apply_report_date_filter(df: pd.DataFrame, selected_report_date: Any, date_basis: str | None) -> pd.DataFrame:
    """Filter report rows to one detected date, or leave unchanged for all dates."""
    if df is None:
        return pd.DataFrame()
    if clean_text(selected_report_date) == "All detected dates" or selected_report_date is None:
        return df.copy()
    parsed = parse_mixed_date(selected_report_date)
    if pd.isna(parsed) or not date_basis:
        return df.copy()
    return apply_date_filter(df, date_basis, parsed.date(), parsed.date())


def add_date_helper_columns(df: pd.DataFrame, selected_date_column: str | None = None) -> pd.DataFrame:
    """Add normalized execution date helper columns from a selected or detected date column."""
    if df is None:
        return pd.DataFrame()

    normalized = df.copy()
    existing_attrs = dict(getattr(df, "attrs", {}))
    detected = detect_date_columns(normalized)
    selected = selected_date_column
    if not selected or selected not in normalized.columns:
        selected = (
            detected.get("execution_date")
            or detected.get("planned_date")
            or detected.get("updated_date")
            or next(iter(detected.values()), None)
        )

    if selected and selected in normalized.columns:
        parsed = parse_date_column(normalized[selected])
    else:
        parsed = pd.Series(pd.NaT, index=normalized.index, dtype="datetime64[ns]")

    normalized["_execution_date"] = parsed
    normalized["_execution_day"] = parsed.dt.date
    normalized["_execution_week"] = parsed.dt.strftime("%G-W%V")
    normalized["_execution_month"] = parsed.dt.strftime("%Y-%m")
    normalized.attrs.update(existing_attrs)
    normalized.attrs["date_columns"] = detected
    normalized.attrs["selected_date_column"] = selected
    return normalized


def apply_date_filter(
    df: pd.DataFrame,
    date_column: str | None,
    start_date: Any | None,
    end_date: Any | None,
) -> pd.DataFrame:
    """Filter rows by a parsed date range. Missing date information leaves data unchanged."""
    if df is None or df.empty or not date_column:
        return df.copy() if df is not None else pd.DataFrame()

    working = add_date_helper_columns(df, date_column)
    if "_execution_date" not in working.columns or working["_execution_date"].isna().all():
        return working

    mask = pd.Series(True, index=working.index)
    if start_date is not None:
        start = pd.to_datetime(start_date)
        mask = mask & (working["_execution_date"] >= start)
    if end_date is not None:
        end = pd.to_datetime(end_date) + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
        mask = mask & (working["_execution_date"] <= end)
    return working[mask].copy()


def normalize_status(value: Any) -> str:
    """Normalize tracker status values into the canonical UAT status set."""
    if is_blank(value):
        return "Unknown"

    text = clean_text(value).casefold()
    compact = re.sub(r"[^a-z0-9/]+", "", text)
    compact_no_slash = compact.replace("/", "")

    if compact in STATUS_ALIASES:
        return STATUS_ALIASES[compact]
    if compact_no_slash in STATUS_ALIASES:
        return STATUS_ALIASES[compact_no_slash]

    if compact_no_slash.startswith("pass"):
        return "Pass"
    if compact_no_slash.startswith("fail"):
        return "Fail"
    if compact_no_slash.startswith("block"):
        return "Blocked"
    if compact_no_slash in {"notexecutedyet", "notyetexecuted"}:
        return "No Run"
    if compact_no_slash.startswith("defer"):
        return "Deferred"

    return "Unknown"


def requires_evidence(status: str) -> bool:
    """Return True when the status should be counted in the missing-evidence audit."""
    return normalize_status(status) in EVIDENCE_REQUIRED_STATUSES


def extract_test_case_id(text: Any) -> str | None:
    """Extract a stable test case ID from common UAT tracker formats."""
    if is_blank(text):
        return None

    raw = clean_text(text)
    numeric_tc_match = re.search(
        r"(?:^|[^A-Za-z0-9])TC[\s_-]*(\d{1,6})(?=$|[^A-Za-z0-9])",
        raw,
        flags=re.IGNORECASE,
    )
    if numeric_tc_match:
        return f"TC_{numeric_tc_match.group(1).zfill(3)}"

    compact_numeric_tc_match = re.search(r"(?:^|[^A-Za-z0-9])TC(\d{1,6})(?=$|[^A-Za-z0-9])", raw, flags=re.IGNORECASE)
    if compact_numeric_tc_match:
        return f"TC_{compact_numeric_tc_match.group(1).zfill(3)}"

    long_tc_match = re.search(
        r"(?:^|[^A-Za-z0-9])TC[\s_-]+([A-Za-z0-9][A-Za-z0-9\s_-]*\d{1,6})(?=$|[^A-Za-z0-9])",
        raw,
        flags=re.IGNORECASE,
    )
    if long_tc_match:
        cleaned_tc = re.sub(r"[^A-Za-z0-9]+", "_", f"TC_{long_tc_match.group(1)}").strip("_")
        return re.sub(r"_+", "_", cleaned_tc).upper()

    tc_match = re.search(
        r"(?:^|[^A-Za-z0-9])TC[\s_-]*([A-Z0-9]+)(?=$|[^A-Za-z0-9])",
        raw,
        flags=re.IGNORECASE,
    )
    if tc_match:
        return f"TC_{tc_match.group(1).upper()}"

    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", raw).strip("_")
    cleaned = re.sub(r"_+", "_", cleaned).upper()
    if re.match(r"^TS_[A-Z0-9_]+_\d{1,5}$", cleaned):
        return cleaned

    return None


def _column_tokens(column_name: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", str(column_name).casefold())


def _contains_field(column_name: str, field: str) -> bool:
    norm = normalize_column_name(column_name)
    return any(keyword in norm for keyword in FIELD_KEYWORDS[field])


def _status_like_ratio(series: pd.Series) -> tuple[int, float]:
    values = [value for value in series.dropna().tolist() if not is_blank(value)]
    if not values:
        return 0, 0.0

    sample = values[:100]
    recognized = sum(1 for value in sample if normalize_status(value) != "Unknown")
    return len(sample), recognized / len(sample)


def _is_status_like_column(series: pd.Series) -> bool:
    non_empty_count, ratio = _status_like_ratio(series)
    return non_empty_count > 0 and ratio >= 0.6


def _column_contains_tester_value(series: pd.Series, tester_name: str) -> bool:
    tester_norm = clean_text(tester_name).casefold()
    if not tester_norm:
        return False
    values = [clean_text(value).casefold() for value in series.dropna().tolist() if not is_blank(value)]
    if not values:
        return False
    return any(tester_norm in value for value in values[:300])


def _assignment_prefix(column_name: str) -> str:
    tokens = [
        token
        for token in _column_tokens(column_name)
        if token not in {"assignee", "assigned", "to", "tester", "owner", "executed", "by"}
    ]
    return "".join(tokens)


def _candidate_field_columns(df: pd.DataFrame, field: str) -> list[str]:
    return [str(column) for column in df.columns if not str(column).startswith("_") and _contains_field(str(column), field)]


def _find_prefixed_field_column(df: pd.DataFrame, prefix: str, field: str, anchor_position: int) -> str | None:
    candidates = _candidate_field_columns(df, field)
    if not candidates:
        return None

    scored: list[tuple[int, int, str]] = []
    for candidate in candidates:
        candidate_norm = normalize_column_name(candidate)
        position = list(df.columns).index(candidate)
        score = 0
        if prefix and prefix in candidate_norm:
            score += 100
        if field == "status" and _is_status_like_column(df[candidate]):
            score += 30
        score -= abs(position - anchor_position)
        if score > 0:
            scored.append((score, -abs(position - anchor_position), candidate))

    if scored:
        scored.sort(reverse=True)
        return scored[0][2]
    return None


def _find_nearby_field_column(df: pd.DataFrame, field: str, anchor_position: int) -> str | None:
    columns = list(df.columns)
    best: tuple[int, str] | None = None
    for position, column in enumerate(columns):
        column_text = str(column)
        if column_text.startswith("_") or not _contains_field(column_text, field):
            continue
        distance = abs(position - anchor_position)
        if distance > 5:
            continue
        if field == "status" and not _is_status_like_column(df[column_text]):
            continue
        score = 10 - distance
        if best is None or score > best[0]:
            best = (score, column_text)
    return best[1] if best else None


def _detect_tester_context(df: pd.DataFrame, tester_name: str) -> dict[str, str | bool | None]:
    context: dict[str, str | bool | None] = {
        "status": None,
        "evidence": None,
        "remarks": None,
        "defect": None,
        "assignment": None,
        "scope_all": False,
    }
    if df is None or df.empty or is_blank(tester_name):
        return context

    tester_norm = normalize_column_name(tester_name)
    columns = [str(column) for column in df.columns]

    for column in columns:
        if column.startswith("_"):
            continue
        column_norm = normalize_column_name(column)
        if tester_norm not in column_norm:
            continue

        matched_field = False
        for field in ["status", "evidence", "remarks", "defect"]:
            if _contains_field(column, field):
                context[field] = context[field] or column
                matched_field = True
                context["scope_all"] = True

        if not matched_field and column_norm == tester_norm and _is_status_like_column(df[column]):
            context["status"] = context["status"] or column
            context["scope_all"] = True

    if context["status"]:
        return context

    for position, column in enumerate(columns):
        if column.startswith("_"):
            continue
        column_norm = normalize_column_name(column)
        if not any(keyword in column_norm for keyword in ASSIGNMENT_KEYWORDS):
            continue
        if not _column_contains_tester_value(df[column], tester_name):
            continue

        prefix = _assignment_prefix(column)
        context["assignment"] = column
        for field in ["status", "evidence", "remarks", "defect"]:
            if context[field]:
                continue
            prefixed = _find_prefixed_field_column(df, prefix, field, position) if prefix else None
            nearby = _find_nearby_field_column(df, field, position) if (not prefix or field == "status") else None
            context[field] = prefixed or nearby
        break

    return context


def detect_tester_field_columns(df: pd.DataFrame, tester_name: str) -> dict[str, str | None]:
    """Detect tester-specific status, evidence, remarks, and defect columns."""
    context = _detect_tester_context(df, tester_name)
    return {
        "status": context.get("status") if isinstance(context.get("status"), str) else None,
        "evidence": context.get("evidence") if isinstance(context.get("evidence"), str) else None,
        "remarks": context.get("remarks") if isinstance(context.get("remarks"), str) else None,
        "defect": context.get("defect") if isinstance(context.get("defect"), str) else None,
    }


def detect_tester_columns(df: pd.DataFrame, tester_name: str) -> list[str]:
    """Return detected tester-specific columns for backwards-compatible UI use."""
    fields = detect_tester_field_columns(df, tester_name)
    columns = [column for column in fields.values() if column]
    return list(dict.fromkeys(columns))


def _status_from_columns(row: pd.Series, columns: list[str]) -> str | None:
    for column in columns:
        value = row.get(column, "")
        if is_blank(value):
            continue
        normalized = normalize_status(value)
        if normalized != "Unknown":
            return normalized
    return None


def derive_selected_tester_status(df: pd.DataFrame, tester_name: str) -> pd.DataFrame:
    """Add _selected_tester_status with tester-specific status taking precedence."""
    normalized = df.copy()
    tester_fields = detect_tester_field_columns(normalized, tester_name)
    tester_status_column = tester_fields.get("status")

    generic_status = (
        normalized["status"].apply(normalize_status)
        if "status" in normalized.columns
        else pd.Series(["Unknown"] * len(normalized), index=normalized.index)
    )

    selected_statuses: list[str] = []
    for row_index, row in normalized.iterrows():
        tester_status = _status_from_columns(row, [tester_status_column] if tester_status_column else [])
        selected_statuses.append(tester_status or generic_status.loc[row_index])

    normalized["_selected_tester_status"] = selected_statuses
    normalized.attrs["tester_field_columns"] = tester_fields
    return normalized


def filter_assigned_cases(df: pd.DataFrame, tester_name: str) -> pd.DataFrame:
    """Return rows assigned to a tester, supporting generic and tester-specific tracker patterns."""
    if df is None or df.empty:
        return pd.DataFrame()

    normalized = df.copy()
    if "_is_assigned_to_selected_tester" not in normalized.columns:
        normalized = _add_assignment_flag(normalized, tester_name)

    return normalized[normalized["_is_assigned_to_selected_tester"]].copy()


def _add_assignment_flag(df: pd.DataFrame, tester_name: str) -> pd.DataFrame:
    normalized = df.copy()
    context = _detect_tester_context(normalized, tester_name)
    tester_status_column = context.get("status") if isinstance(context.get("status"), str) else None
    assignment_column = context.get("assignment") if isinstance(context.get("assignment"), str) else None
    scope_all = bool(context.get("scope_all"))
    assignment_warning = ""

    if assignment_column and assignment_column in normalized.columns:
        assigned_from_tester_columns = normalized[assignment_column].apply(
            lambda value: clean_text(tester_name).casefold() in clean_text(value).casefold()
            if not is_blank(value)
            else False
        )
    elif tester_status_column:
        assigned_from_tester_columns = pd.Series(True if scope_all else False, index=normalized.index)
    else:
        assigned_from_tester_columns = pd.Series(False, index=normalized.index)

    if "tester" in normalized.columns and not is_blank(tester_name):
        tester_norm = clean_text(tester_name).casefold()
        assigned_from_generic = normalized["tester"].apply(
            lambda value: tester_norm in clean_text(value).casefold() if not is_blank(value) else False
        )
    else:
        assigned_from_generic = pd.Series(False, index=normalized.index)

    if is_blank(tester_name):
        assigned = pd.Series(True, index=normalized.index)
    elif tester_status_column:
        assigned = assigned_from_tester_columns | assigned_from_generic
    elif "tester" in normalized.columns:
        assigned = assigned_from_generic
    else:
        assigned = pd.Series(False, index=normalized.index)
        assignment_warning = f"No assignment/status column could prove rows for tester: {clean_text(tester_name)}."

    normalized["_is_assigned_to_selected_tester"] = assigned.astype(bool)
    normalized.attrs["tester_assignment_column"] = assignment_column
    normalized.attrs["tester_assignment_warning"] = assignment_warning
    return normalized


def _derive_normalized_tc_id(row: pd.Series) -> str | None:
    extracted_ids: list[str] = []
    if "test_case_id" in row.index:
        extracted = extract_test_case_id(row.get("test_case_id"))
        if extracted:
            extracted_ids.append(extracted)

    for value in row.tolist():
        extracted = extract_test_case_id(value)
        if extracted and extracted not in extracted_ids:
            extracted_ids.append(extracted)

    for extracted in extracted_ids:
        if re.fullmatch(r"TC_\d{3,6}", extracted):
            return extracted
    return extracted_ids[0] if extracted_ids else None


def _source_test_case_id(row: pd.Series) -> str:
    if "test_case_id" in row.index and not is_blank(row.get("test_case_id")):
        return clean_text(row.get("test_case_id"))
    for column in ["ID", "Id", "id", "Test Case ID", "TestCase ID", "TC ID"]:
        if column in row.index and not is_blank(row.get(column)):
            return clean_text(row.get(column))
    return ""


def _first_nonblank_row_value(row: pd.Series, columns: list[str]) -> str:
    for column in columns:
        if column and column in row.index and not is_blank(row.get(column)):
            return clean_text(row.get(column))
    return ""


def _generic_field_candidates(df: pd.DataFrame, canonical: str, field: str) -> list[str]:
    candidates: list[str] = []
    if canonical in df.columns:
        candidates.append(canonical)
    for column in df.columns:
        column_text = str(column)
        if column_text.startswith("_") or column_text in candidates:
            continue
        if _contains_field(column_text, field):
            candidates.append(column_text)
    return candidates


def _selected_text_column(df: pd.DataFrame, preferred_column: str | None, fallback_columns: list[str]) -> pd.Series:
    values: list[str] = []
    columns = ([preferred_column] if preferred_column else []) + fallback_columns
    for _row_index, row in df.iterrows():
        values.append(_first_nonblank_row_value(row, [column for column in columns if column]))
    return pd.Series(values, index=df.index)


def _field_source_map(fields: dict[str, str | None], assignment_column: str | None) -> dict[str, str]:
    return {
        "assignment": clean_text(assignment_column),
        "status": clean_text(fields.get("status")),
        "date": clean_text(fields.get("execution_date")),
        "remarks": clean_text(fields.get("remarks")),
        "evidence": clean_text(fields.get("evidence")),
        "defect": clean_text(fields.get("defect")),
    }


def _column_has_channel(column_name: str, channel: str) -> bool:
    if channel == GENERIC_CHANNEL:
        return not any(
            alias in normalize_column_name(column_name)
            for aliases in CHANNEL_ALIASES.values()
            for alias in aliases
        )
    column_norm = normalize_column_name(column_name)
    return any(alias in column_norm for alias in CHANNEL_ALIASES.get(channel, []))


def _contains_assignment_field(column_name: str) -> bool:
    column_norm = normalize_column_name(column_name)
    return any(keyword in column_norm for keyword in ASSIGNMENT_KEYWORDS)


def _candidate_channel_column(df: pd.DataFrame, channel: str, field: str) -> str | None:
    candidates: list[tuple[int, int, str]] = []
    for position, column in enumerate(df.columns):
        column_text = str(column)
        if column_text.startswith("_") or not _column_has_channel(column_text, channel):
            continue

        score = 0
        if field == "execution_date":
            if not _matches_date_field(column_text, "execution_date"):
                continue
            parsed = parse_date_column(df[column_text])
            if not parsed.notna().any():
                continue
            score = int(parsed.notna().sum()) + 50
        elif field == "assignment":
            if not _contains_assignment_field(column_text):
                continue
            score = 50
        else:
            if not _contains_field(column_text, field):
                continue
            score = 50
            if field == "status" and _is_status_like_column(df[column_text]):
                score += 50

        if channel != GENERIC_CHANNEL:
            score += 100
        candidates.append((score, -position, column_text))

    if not candidates:
        return None
    candidates.sort(reverse=True)
    return candidates[0][2]


def resolve_channel_fields(
    df: pd.DataFrame,
    channel: str | None = None,
    tester_name: str | None = None,
) -> dict[str, str | None]:
    """Resolve simple channel/platform-specific fields from workbook columns."""
    if df is None or df.empty:
        return {
            "status": None,
            "execution_date": None,
            "remarks": None,
            "defect": None,
            "evidence": None,
            "assignment": None,
        }

    selected_channel = channel if channel in CHANNELS else GENERIC_CHANNEL
    fields = {
        "status": _candidate_channel_column(df, selected_channel, "status"),
        "execution_date": _candidate_channel_column(df, selected_channel, "execution_date"),
        "remarks": _candidate_channel_column(df, selected_channel, "remarks"),
        "defect": _candidate_channel_column(df, selected_channel, "defect"),
        "evidence": _candidate_channel_column(df, selected_channel, "evidence"),
        "assignment": _candidate_channel_column(df, selected_channel, "assignment"),
    }

    if selected_channel == GENERIC_CHANNEL:
        date_columns = detect_date_columns(df)
        fields["execution_date"] = fields["execution_date"] or date_columns.get("execution_date")
        fields["status"] = fields["status"] or ("status" if "status" in df.columns else None)
        fields["assignment"] = fields["assignment"] or ("tester" if "tester" in df.columns else None)

    if not fields["assignment"] and tester_name:
        context = _detect_tester_context(df, tester_name)
        assignment = context.get("assignment")
        if isinstance(assignment, str) and (
            selected_channel == GENERIC_CHANNEL or _column_has_channel(assignment, selected_channel)
        ):
            fields["assignment"] = assignment

    return fields


def detect_available_channels(df: pd.DataFrame) -> list[str]:
    """Return simple channel/platform choices available in a tracker view."""
    if df is None or df.empty:
        return [GENERIC_CHANNEL]

    channels = [
        channel
        for channel in CHANNELS
        if any(resolve_channel_fields(df, channel).values())
    ]
    return channels + [GENERIC_CHANNEL]


def suggest_channel_for_tester(df: pd.DataFrame, tester_name: str) -> str:
    """Suggest the channel whose assignment column contains the selected tester."""
    if df is None or df.empty or is_blank(tester_name):
        return GENERIC_CHANNEL
    context = _detect_tester_context(df, tester_name)
    for column in [context.get("assignment"), context.get("status")]:
        if not isinstance(column, str):
            continue
        for channel in CHANNELS:
            if _column_has_channel(column, channel):
                return channel
    return GENERIC_CHANNEL


def _tester_match_mask(series: pd.Series, tester_name: str) -> pd.Series:
    tester_norm = clean_text(tester_name).casefold()
    if not tester_norm:
        return pd.Series(True, index=series.index)
    return series.apply(
        lambda value: tester_norm in clean_text(value).casefold() if not is_blank(value) else False
    )


def _reset_evidence_state(df: pd.DataFrame) -> pd.DataFrame:
    normalized = df.copy()
    normalized["_requires_evidence"] = normalized["_selected_tester_status"].apply(requires_evidence)
    checked = bool(normalized.attrs.get("evidence_checked", False))
    if "_selected_evidence_reference" in normalized.columns:
        normalized["_has_workbook_evidence"] = normalized["_selected_evidence_reference"].apply(
            lambda value: not is_blank(value)
        )
    else:
        normalized["_has_workbook_evidence"] = False
    normalized["_has_evidence"] = False
    normalized["_uploaded_evidence_reference"] = ""
    normalized["_evidence_match_type"] = ""
    normalized["_needs_evidence_review"] = False
    if checked:
        normalized["_evidence_state"] = normalized["_requires_evidence"].apply(
            lambda required: "Evidence Missing" if required else "Not Required"
        )
        normalized["_missing_evidence"] = normalized["_requires_evidence"].astype(bool)
    else:
        normalized["_evidence_state"] = normalized["_requires_evidence"].apply(
            lambda required: "Evidence not checked yet" if required else "Not Required"
        )
        normalized["_missing_evidence"] = False
    return normalized


def apply_channel_context(
    df: pd.DataFrame,
    tester_name: str | None = None,
    channel: str | None = None,
) -> pd.DataFrame:
    """Apply selected channel/platform fields to status, assignment, remarks, defect, and date helpers."""
    if df is None:
        return pd.DataFrame()

    normalized = df.copy()
    existing_attrs = dict(getattr(df, "attrs", {}))
    selected_channel = channel if channel in CHANNELS else GENERIC_CHANNEL
    channel_specific = selected_channel != GENERIC_CHANNEL
    fields = resolve_channel_fields(normalized, selected_channel, tester_name)

    status_column = fields.get("status")
    base_status = (
        normalized["_normalized_status"]
        if "_normalized_status" in normalized.columns
        else pd.Series(["Unknown"] * len(normalized), index=normalized.index)
    )
    if status_column and status_column in normalized.columns:
        selected_status = normalized[status_column].apply(normalize_status)
        fallback_status = pd.Series(["Unknown"] * len(normalized), index=normalized.index) if channel_specific else base_status
        normalized["_selected_tester_status"] = selected_status.where(selected_status != "Unknown", fallback_status)
    elif channel_specific:
        normalized["_selected_tester_status"] = pd.Series(["Unknown"] * len(normalized), index=normalized.index)
    elif "_selected_tester_status" not in normalized.columns:
        normalized["_selected_tester_status"] = base_status

    evidence_candidates = [] if channel_specific else _generic_field_candidates(normalized, "evidence_reference", "evidence")
    remarks_candidates = [] if channel_specific else _generic_field_candidates(normalized, "remarks", "remarks")
    defect_candidates = [] if channel_specific else _generic_field_candidates(normalized, "defect_reference", "defect")
    normalized["_selected_evidence_reference"] = _selected_text_column(
        normalized, fields.get("evidence"), evidence_candidates
    )
    normalized["_selected_remarks"] = _selected_text_column(normalized, fields.get("remarks"), remarks_candidates)
    normalized["_selected_defect_reference"] = _selected_text_column(
        normalized, fields.get("defect"), defect_candidates
    )
    normalized["_has_defect"] = normalized["_selected_defect_reference"].apply(lambda value: not is_blank(value))

    assignment_column = fields.get("assignment")
    if is_blank(tester_name):
        assigned = pd.Series(True, index=normalized.index)
    elif assignment_column and assignment_column in normalized.columns:
        assigned = _tester_match_mask(normalized[assignment_column], tester_name or "")
    elif not channel_specific and "tester" in normalized.columns:
        assigned = _tester_match_mask(normalized["tester"], tester_name or "")
        assignment_column = "tester"
    elif not channel_specific and "_is_assigned_to_selected_tester" in normalized.columns:
        assigned = normalized["_is_assigned_to_selected_tester"].fillna(False).astype(bool)
    else:
        assigned = pd.Series(False, index=normalized.index)

    normalized["_is_assigned_to_selected_tester"] = assigned.astype(bool)
    normalized.attrs.update(existing_attrs)
    normalized.attrs["selected_channel"] = selected_channel
    normalized.attrs["channel_fields"] = fields
    normalized.attrs["tester_assignment_column"] = assignment_column
    normalized.attrs["field_sources"] = _field_source_map(fields, assignment_column)
    if selected_channel == GENERIC_CHANNEL:
        normalized.attrs["channel_warning"] = "Generic mode may combine non-channel-specific columns."
    else:
        normalized.attrs["channel_warning"] = ""
    if not assigned.any() and not is_blank(tester_name):
        if channel_specific and not assignment_column:
            normalized.attrs["tester_assignment_warning"] = (
                f"No {selected_channel} assignment column could prove rows for tester: {clean_text(tester_name)}."
            )
        else:
            normalized.attrs["tester_assignment_warning"] = (
                f"No {selected_channel} assignment matched tester: {clean_text(tester_name)}."
            )
    else:
        normalized.attrs["tester_assignment_warning"] = ""

    if channel_specific and not fields.get("execution_date"):
        normalized["_execution_date"] = pd.Series(pd.NaT, index=normalized.index, dtype="datetime64[ns]")
        normalized["_execution_day"] = normalized["_execution_date"].dt.date
        normalized["_execution_week"] = normalized["_execution_date"].dt.strftime("%G-W%V")
        normalized["_execution_month"] = normalized["_execution_date"].dt.strftime("%Y-%m")
        normalized.attrs["date_columns"] = {}
        normalized.attrs["selected_date_column"] = None
    else:
        normalized = add_date_helper_columns(normalized, fields.get("execution_date"))
    normalized.attrs["selected_channel"] = selected_channel
    normalized.attrs["channel_fields"] = fields
    normalized.attrs["tester_assignment_column"] = assignment_column
    normalized.attrs["field_sources"] = _field_source_map(fields, assignment_column)
    if selected_channel == GENERIC_CHANNEL:
        normalized.attrs["channel_warning"] = "Generic mode may combine non-channel-specific columns."
    else:
        normalized.attrs["channel_warning"] = ""
    return _reset_evidence_state(normalized)


def _filter_by_clean_value(df: pd.DataFrame, column: str, selected: str | None) -> pd.DataFrame:
    if df is None:
        return pd.DataFrame()
    if not selected or selected == "All" or column not in df.columns:
        return df.copy()
    return df[df[column].apply(lambda value: clean_text(value) == selected)].copy()


def _apply_chart_filter_dict(df: pd.DataFrame, chart_filter: dict[str, str] | None) -> pd.DataFrame:
    if df is None or df.empty or not chart_filter:
        return df.copy() if df is not None else pd.DataFrame()
    field = chart_filter.get("field")
    value = chart_filter.get("value")
    if not field or value is None or field not in df.columns:
        return df.copy()
    return df[df[field].apply(lambda cell: clean_text(cell) == clean_text(value))].copy()


def prepare_current_view(
    normalized_df: pd.DataFrame,
    tester_name: str | None = None,
    channel: str | None = None,
    sprint_filter: str | None = "All",
    module_filter: str | None = "All",
    user_story_filter: str | None = "All",
    status_filter: str | None = "All",
    date_column: str | None = None,
    start_date: Any | None = None,
    end_date: Any | None = None,
    chart_filter: dict[str, str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return broader scope before date filtering and final current view after all filters."""
    working = apply_channel_context(normalized_df, tester_name, channel)
    assigned = filter_assigned_cases(working, tester_name or "")

    scoped = _filter_by_clean_value(assigned, "sprint", sprint_filter)
    scoped = _filter_by_clean_value(scoped, "module", module_filter)
    scoped = _filter_by_clean_value(scoped, "feature", user_story_filter)
    if status_filter and status_filter != "All" and "_selected_tester_status" in scoped.columns:
        scoped = scoped[scoped["_selected_tester_status"] == status_filter].copy()

    selected_date_column = date_column or scoped.attrs.get("selected_date_column")
    if selected_date_column:
        dated = apply_date_filter(scoped, str(selected_date_column), start_date, end_date)
    else:
        dated = scoped.copy()
    filtered = _apply_chart_filter_dict(dated, chart_filter)
    return scoped, filtered


def normalize_tracker(df: pd.DataFrame, tester_name: str | None = None) -> pd.DataFrame:
    """Add normalized helper columns without overwriting raw workbook values."""
    if df is None:
        return pd.DataFrame()

    normalized = df.copy()
    if "_excel_row_number" in normalized.columns:
        normalized["_row_number"] = normalized["_excel_row_number"]
    else:
        normalized["_row_number"] = range(2, len(normalized) + 2)

    if "status" in normalized.columns:
        normalized["_normalized_status"] = normalized["status"].apply(normalize_status)
    else:
        normalized["_normalized_status"] = "Unknown"

    normalized["_source_test_case_id"] = normalized.apply(_source_test_case_id, axis=1)
    normalized["_normalized_tc_id"] = normalized.apply(_derive_normalized_tc_id, axis=1)
    normalized["_display_tc_id"] = normalized.apply(
        lambda row: clean_text(row.get("_source_test_case_id")) or clean_text(row.get("_normalized_tc_id")),
        axis=1,
    )

    tester_fields = detect_tester_field_columns(normalized, tester_name or "")
    evidence_candidates = _generic_field_candidates(normalized, "evidence_reference", "evidence")
    remarks_candidates = _generic_field_candidates(normalized, "remarks", "remarks")
    defect_candidates = _generic_field_candidates(normalized, "defect_reference", "defect")

    normalized["_selected_evidence_reference"] = _selected_text_column(
        normalized, tester_fields.get("evidence"), evidence_candidates
    )
    normalized["_selected_remarks"] = _selected_text_column(normalized, tester_fields.get("remarks"), remarks_candidates)
    normalized["_selected_defect_reference"] = _selected_text_column(
        normalized, tester_fields.get("defect"), defect_candidates
    )
    normalized["_has_workbook_evidence"] = normalized["_selected_evidence_reference"].apply(lambda value: not is_blank(value))
    normalized["_has_defect"] = normalized["_selected_defect_reference"].apply(lambda value: not is_blank(value))

    if tester_name:
        normalized = derive_selected_tester_status(normalized, tester_name)
        normalized = _add_assignment_flag(normalized, tester_name)
    else:
        normalized["_selected_tester_status"] = normalized["_normalized_status"]
        normalized["_is_assigned_to_selected_tester"] = True

    normalized = _reset_evidence_state(normalized)
    normalized.attrs["tester_field_columns"] = tester_fields
    if tester_fields.get("status"):
        normalized.attrs["status_source_used"] = "tester-specific status"
    elif "status" in normalized.columns:
        normalized.attrs["status_source_used"] = "generic status"
    else:
        normalized.attrs["status_source_used"] = "fallback default"
    return add_date_helper_columns(normalized)
