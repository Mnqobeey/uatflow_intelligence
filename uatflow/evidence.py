"""Evidence filename parsing, matching, and naming suggestions."""

from __future__ import annotations

import os
import re
from typing import Any, Iterable

import pandas as pd

from uatflow.evidence_pack import AUTO_ACCEPT_MATCH_TYPES, build_evidence_match_audit
from uatflow.normalizer import extract_test_case_id, normalize_status, requires_evidence
from uatflow.utils import clean_text, is_blank


EVIDENCE_NUMBER_PATTERNS = [
    re.compile(r"(?:^|[^A-Za-z0-9])TC[\s_-]*(\d{1,5})(?=$|[^A-Za-z0-9])", re.IGNORECASE),
    re.compile(r"(?:^|[^A-Za-z0-9])EVD[\s_-]*(\d{1,5})(?=$|[^A-Za-z0-9])", re.IGNORECASE),
    re.compile(r"(?:^|[^A-Za-z0-9])Evidence[\s_-]*(\d{1,5})(?=$|[^A-Za-z0-9])", re.IGNORECASE),
    re.compile(r"(?:^|[^A-Za-z0-9])IMG[\s_-]*(\d{1,5})(?=$|[^A-Za-z0-9])", re.IGNORECASE),
    re.compile(r"(?:^|[^A-Za-z0-9])screenshot[\s_-]*(\d{1,5})(?=$|[^A-Za-z0-9])", re.IGNORECASE),
    re.compile(r"^0*(\d{1,5})$"),
]


def extract_tc_id_from_filename(filename: str) -> str | None:
    """Extract a normalized test case ID from an evidence filename."""
    stem = os.path.splitext(os.path.basename(filename))[0]
    return extract_test_case_id(stem)


def extract_evidence_number_from_filename(filename: str) -> int | None:
    """Extract a likely test-case number from common evidence filename patterns."""
    stem = os.path.splitext(os.path.basename(str(filename)))[0]
    for pattern in EVIDENCE_NUMBER_PATTERNS:
        match = pattern.search(stem)
        if match:
            number = int(match.group(1))
            return number if number >= 0 else None
    return None


def safe_filename(text: str) -> str:
    """Return a filesystem-safe filename fragment."""
    cleaned = clean_text(text)
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "", cleaned)
    cleaned = re.sub(r"\s+", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip("._- ")
    return cleaned[:120] or "Untitled"


def _format_sprint(value: Any) -> str:
    text = clean_text(value)
    match = re.search(r"sprint\s*(\d+)", text, flags=re.IGNORECASE)
    if match:
        return f"Sprint{match.group(1)}"
    return safe_filename(text) if text else "Sprint"


def _row_value(row: pd.Series, column: str, default: str = "") -> str:
    if column not in row.index or is_blank(row.get(column)):
        return default
    return clean_text(row.get(column))


def suggest_evidence_filename(row: pd.Series, original_filename: str, tester_name: str) -> str:
    """Suggest a clean evidence filename without renaming any file on disk."""
    _root, extension = os.path.splitext(os.path.basename(original_filename))
    extension = extension.lower() or ".dat"

    sprint = _format_sprint(row.get("sprint", ""))
    module = safe_filename(_row_value(row, "module", "Module"))
    test_case_id = _row_value(row, "_normalized_tc_id") or extract_test_case_id(_row_value(row, "test_case_id")) or "TC"
    status = normalize_status(_row_value(row, "_selected_tester_status") or _row_value(row, "_normalized_status"))
    tester = safe_filename(tester_name or _row_value(row, "tester", "Tester"))

    base = safe_filename("_".join([sprint, module, test_case_id, status.replace(" ", "_"), tester]))
    max_base_length = max(20, 120 - len(extension))
    return f"{base[:max_base_length].rstrip('_')}{extension}"


def _filename_from_upload(upload: Any) -> str:
    return getattr(upload, "name", str(upload))


def _ensure_normalized_ids(df: pd.DataFrame) -> pd.DataFrame:
    normalized = df.copy()
    if "_normalized_tc_id" not in normalized.columns:
        if "test_case_id" in normalized.columns:
            normalized["_normalized_tc_id"] = normalized["test_case_id"].apply(extract_test_case_id)
        else:
            normalized["_normalized_tc_id"] = None
    return normalized


def _tc_number(value: Any) -> int | None:
    extracted = extract_test_case_id(value)
    if not extracted:
        return None
    match = re.search(r"TC_(\d{1,6})", extracted, flags=re.IGNORECASE)
    return int(match.group(1)) if match else None


def _row_case_values(row: pd.Series) -> list[str]:
    values: list[str] = []
    for column in ["_normalized_tc_id", "_display_tc_id", "_source_test_case_id", "test_case_id"]:
        if column in row.index and not is_blank(row.get(column)):
            values.append(clean_text(row.get(column)))
    return values


def _row_display_tc_id(row: pd.Series) -> str:
    for value in _row_case_values(row):
        return value
    return ""


def _append_evidence_reference(existing: Any, uploaded: str) -> str:
    existing_text = clean_text(existing)
    uploaded_text = clean_text(uploaded)
    if not existing_text:
        return uploaded_text
    if not uploaded_text:
        return existing_text
    existing_parts = {part.strip().casefold() for part in existing_text.split(",") if part.strip()}
    new_parts = [part.strip() for part in uploaded_text.split(",") if part.strip()]
    additions = [part for part in new_parts if part.casefold() not in existing_parts]
    if not additions:
        return existing_text
    return f"{existing_text}, {', '.join(additions)}"


def match_evidence_files(files: Iterable[Any], df: pd.DataFrame, tester_name: str = "") -> pd.DataFrame:
    """Match uploaded evidence filenames using the shared evidence-pack matcher."""
    return build_evidence_match_audit(files, df if df is not None else pd.DataFrame(), tester_name=tester_name)


def _case_keys(row: pd.Series) -> set[str]:
    keys: set[str] = set()
    for value in _row_case_values(row):
        text = clean_text(value)
        normalized = extract_test_case_id(text) or text
        if normalized:
            keys.add(normalized)
            keys.add(re.sub(r"[^a-z0-9]+", "", normalized.casefold()))
        if text:
            keys.add(text)
            keys.add(re.sub(r"[^a-z0-9]+", "", text.casefold()))
    return {key for key in keys if key}


def _audit_key(value: Any) -> str:
    text = clean_text(value)
    normalized = extract_test_case_id(text) or text
    return normalized


def apply_evidence_matches(
    df: pd.DataFrame,
    evidence_audit: pd.DataFrame,
    evidence_checked: bool | None = None,
) -> pd.DataFrame:
    """Apply confirmed uploaded evidence to a tracker view used for metrics and tables."""
    if df is None:
        return pd.DataFrame()
    tracker = _ensure_normalized_ids(df)
    if tracker.empty:
        return tracker
    checked = bool(evidence_checked) if evidence_checked is not None else evidence_audit is not None and not evidence_audit.empty

    if "_selected_tester_status" in tracker.columns:
        status_series = tracker["_selected_tester_status"].apply(normalize_status)
    elif "_normalized_status" in tracker.columns:
        status_series = tracker["_normalized_status"].apply(normalize_status)
    elif "status" in tracker.columns:
        status_series = tracker["status"].apply(normalize_status)
    else:
        status_series = pd.Series(["Unknown"] * len(tracker), index=tracker.index)

    tracker["_requires_evidence"] = status_series.apply(requires_evidence)
    tracker["_has_evidence"] = False
    tracker["_uploaded_evidence_reference"] = ""
    tracker["_evidence_match_type"] = ""
    tracker["_needs_evidence_review"] = False
    if checked:
        tracker["_evidence_state"] = tracker["_requires_evidence"].apply(
            lambda required: "Evidence Missing" if required else "Not Required"
        )
        tracker["_missing_evidence"] = tracker["_requires_evidence"].astype(bool)
    else:
        tracker["_evidence_state"] = tracker["_requires_evidence"].apply(
            lambda required: "Evidence not checked yet" if required else "Not Required"
        )
        tracker["_missing_evidence"] = False

    if evidence_audit is None or evidence_audit.empty:
        tracker.attrs["evidence_checked"] = checked
        return tracker

    filenames_by_tc_id: dict[str, list[str]] = {}
    match_types_by_tc_id: dict[str, str] = {}
    review_filenames_by_tc_id: dict[str, list[str]] = {}
    for _index, audit_row in evidence_audit.iterrows():
        tc_id = clean_text(audit_row.get("matched_workbook_test_case_id"))
        normalized_id = _audit_key(tc_id)
        if not normalized_id:
            continue
        filename = clean_text(audit_row.get("original_filename"))
        match_status = clean_text(audit_row.get("match_status"))
        match_type = clean_text(audit_row.get("match_type"))
        accepted = match_status == "Matched" or match_type in AUTO_ACCEPT_MATCH_TYPES
        if accepted and filename:
            filenames_by_tc_id.setdefault(normalized_id, []).append(filename)
            match_types_by_tc_id[normalized_id] = match_type or match_status
        elif filename:
            review_filenames_by_tc_id.setdefault(normalized_id, []).append(filename)

    for row_index, row in tracker.iterrows():
        keys = _case_keys(row)
        filenames: list[str] = []
        match_type = ""
        for key in keys:
            if key in filenames_by_tc_id:
                filenames = filenames_by_tc_id[key]
                match_type = match_types_by_tc_id.get(key, "")
                break
        if not filenames:
            review_filenames: list[str] = []
            for key in keys:
                if key in review_filenames_by_tc_id:
                    review_filenames = review_filenames_by_tc_id[key]
                    break
            if review_filenames:
                tracker.loc[row_index, "_uploaded_evidence_reference"] = ", ".join(dict.fromkeys(review_filenames))
                tracker.loc[row_index, "_needs_evidence_review"] = True
                tracker.loc[row_index, "_evidence_state"] = "Needs Review"
                tracker.loc[row_index, "_missing_evidence"] = bool(tracker.loc[row_index, "_requires_evidence"])
            continue

        uploaded_reference = ", ".join(dict.fromkeys(filenames))
        tracker.loc[row_index, "_uploaded_evidence_reference"] = uploaded_reference
        tracker.loc[row_index, "_has_evidence"] = True
        tracker.loc[row_index, "_evidence_match_type"] = match_type
        tracker.loc[row_index, "_evidence_state"] = "Evidence Found"
        tracker.loc[row_index, "_missing_evidence"] = False
    tracker.attrs["evidence_checked"] = checked
    return tracker
