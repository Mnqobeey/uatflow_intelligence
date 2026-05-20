"""Evidence pack matching, renaming, and ZIP export helpers."""

from __future__ import annotations

from io import BytesIO
import os
import re
from typing import Any, Iterable
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd

from uatflow.normalizer import extract_test_case_id, normalize_status
from uatflow.utils import clean_text, is_blank


LEADING_EVIDENCE_NUMBER_PATTERN = re.compile(
    r"^0*(\d{1,5})(?=$|[\s_-]+(?:EVD|Evidence|IMG|Screenshot|Screen|Photo|Proof)(?=$|[\s_-]))",
    re.IGNORECASE,
)
NUMERIC_EVIDENCE_FILENAME_PATTERN = re.compile(r"^0*(\d{1,5})(?:\s*\(\d+\))?$")
EVIDENCE_WORD_NUMBER_PATTERN = re.compile(
    r"(?:^|[^A-Za-z0-9])Evidence[\s_-]*(\d{1,5})(?=$|[^A-Za-z0-9])",
    re.IGNORECASE,
)

EVIDENCE_NUMBER_PATTERNS = [
    re.compile(r"(?:^|[^A-Za-z0-9])TC[\s_-]*(\d{1,5})(?=$|[^A-Za-z0-9])", re.IGNORECASE),
    LEADING_EVIDENCE_NUMBER_PATTERN,
    re.compile(r"(?:^|[^A-Za-z0-9])EVD[\s_-]*(\d{1,5})(?=$|[^A-Za-z0-9])", re.IGNORECASE),
    EVIDENCE_WORD_NUMBER_PATTERN,
    re.compile(r"(?:^|[^A-Za-z0-9])IMG[\s_-]*(\d{1,5})(?=$|[^A-Za-z0-9])", re.IGNORECASE),
    re.compile(r"(?:^|[^A-Za-z0-9])screenshot[\s_-]*(\d{1,5})(?=$|[^A-Za-z0-9])", re.IGNORECASE),
    NUMERIC_EVIDENCE_FILENAME_PATTERN,
]

AUTO_ACCEPT_MATCH_TYPES = {"Exact ID", "Sprint + number", "Manual"}
SPRINT_MISMATCH_MATCH_TYPE = "Sprint mismatch"
SPRINT_TEST_CASE_PATTERN = re.compile(
    r"(?:^|[^A-Za-z0-9])Sprint[\s_-]*(\d{1,3})[\s_-]*TC[\s_-]*(\d{1,6})(?=$|[^A-Za-z0-9])",
    re.IGNORECASE,
)


def safe_filename(text: str) -> str:
    """Return a filesystem-safe filename fragment."""
    cleaned = clean_text(text)
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "", cleaned)
    cleaned = re.sub(r"\s+", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip("._- ")
    return cleaned[:120] or "Untitled"


def _filename_stem(filename: str) -> str:
    return os.path.splitext(os.path.basename(str(filename)))[0]


def extract_evidence_number(filename: str) -> int | None:
    """Extract a likely evidence/test-case number from an evidence filename."""
    stem = _filename_stem(filename)
    for pattern in EVIDENCE_NUMBER_PATTERNS:
        match = pattern.search(stem)
        if match:
            number = int(match.group(1))
            return number if number >= 0 else None
    return None


def extract_sprint_test_case_id(filename: str) -> str:
    """Extract a SprintX-TC-XXX evidence ID from a filename when present."""
    match = SPRINT_TEST_CASE_PATTERN.search(_filename_stem(filename))
    if not match:
        return ""
    return f"Sprint{int(match.group(1))}-TC-{int(match.group(2)):03d}"


def extract_filename_test_case_id(filename: str) -> str:
    """Extract the strongest visible test-case identifier from a filename."""
    sprint_id = extract_sprint_test_case_id(filename)
    if sprint_id:
        return sprint_id
    return extract_test_case_id(_filename_stem(filename)) or ""


def extract_sprint_number(value: Any) -> int | None:
    """Extract a sprint number from sheet names, sprint labels, or numeric values."""
    text = clean_text(value)
    if not text:
        return None
    match = re.search(r"sprint[\s_-]*(\d{1,3})", text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    if re.fullmatch(r"\d{1,3}", text):
        return int(text)
    return None


def infer_sprint_number(df: pd.DataFrame, selected_sprint: Any = None, sheet_name: str | None = None) -> int | None:
    """Infer the selected sprint number from filters, sheet name, or tracker rows."""
    for candidate in [selected_sprint, sheet_name]:
        number = extract_sprint_number(candidate)
        if number is not None:
            return number
    if df is not None and "sprint" in df.columns:
        for value in df["sprint"].dropna().tolist():
            number = extract_sprint_number(value)
            if number is not None:
                return number
    return None


def format_sprint_test_case_id(sprint: str | int, number: int) -> str:
    """Format a SprintX-TC-XXX test case ID."""
    sprint_number = extract_sprint_number(sprint)
    if sprint_number is None:
        raise ValueError(f"Could not determine sprint number from {sprint!r}")
    return f"Sprint{sprint_number}-TC-{int(number):03d}"


def _tc_number(value: Any) -> int | None:
    extracted = extract_test_case_id(value)
    if not extracted:
        return None
    match = re.search(r"TC_(\d{1,6})", extracted, re.IGNORECASE)
    return int(match.group(1)) if match else None


def _row_display_tc_id(row: pd.Series) -> str:
    for column in ["_display_tc_id", "_source_test_case_id", "test_case_id", "_normalized_tc_id"]:
        if column in row.index and not is_blank(row.get(column)):
            return clean_text(row.get(column))
    return ""


def _row_text_for_exact_match(row: pd.Series) -> str:
    values = []
    for column in ["_display_tc_id", "_source_test_case_id", "test_case_id", "_normalized_tc_id"]:
        if column in row.index and not is_blank(row.get(column)):
            values.append(clean_text(row.get(column)))
    return " ".join(values).casefold()


def _row_all_text_for_exact_match(row: pd.Series) -> str:
    return " ".join(clean_text(value) for value in row.to_dict().values() if not is_blank(value)).casefold()


def _contains_identifier(row_text: str, identifier: str) -> bool:
    target = clean_text(identifier).casefold()
    if not target:
        return False
    target_relaxed = re.sub(r"[^a-z0-9]+", "", target)
    row_relaxed = re.sub(r"[^a-z0-9]+", "", row_text)
    return target in row_text or bool(target_relaxed and target_relaxed in row_relaxed)


def _row_contains_identifier(row: pd.Series, identifier: str, include_all_columns: bool = False) -> bool:
    row_text = _row_all_text_for_exact_match(row) if include_all_columns else _row_text_for_exact_match(row)
    return _contains_identifier(row_text, identifier)


def _match_tracker_row(df: pd.DataFrame, suggested_tc_id: str, number: int | None) -> tuple[int | None, pd.Series | None]:
    if df is None or df.empty:
        return None, None

    for index, row in df.iterrows():
        if _row_contains_identifier(row, suggested_tc_id):
            return index, row

    if extract_sprint_test_case_id(suggested_tc_id):
        for index, row in df.iterrows():
            if _row_contains_identifier(row, suggested_tc_id, include_all_columns=True):
                return index, row

    if number is not None:
        for index, row in df.iterrows():
            for column in ["_normalized_tc_id", "_display_tc_id", "_source_test_case_id", "test_case_id"]:
                if column in row.index and _tc_number(row.get(column)) == number:
                    return index, row

    return None, None


def _filename_has_leading_number(filename: str, number: int | None) -> bool:
    if number is None:
        return False
    stem = _filename_stem(filename)
    for pattern in [LEADING_EVIDENCE_NUMBER_PATTERN, NUMERIC_EVIDENCE_FILENAME_PATTERN]:
        match = pattern.search(stem)
        if match and int(match.group(1)) == number:
            return True
    return False


def _filename_has_evidence_word_number(filename: str, number: int | None) -> bool:
    if number is None:
        return False
    match = EVIDENCE_WORD_NUMBER_PATTERN.search(_filename_stem(filename))
    return bool(match and int(match.group(1)) == number)


def _filename_match_type(filename: str, number: int | None, matched: bool, suggested_id_matched: bool = False) -> str:
    if not matched:
        return "Unmatched"
    stem = _filename_stem(filename)
    has_sprint = re.search(r"sprint[\s_-]*\d{1,3}", stem, re.IGNORECASE) is not None
    has_tc_id = extract_test_case_id(stem) is not None
    has_evidence_ref = re.search(r"(?:^|[^A-Za-z0-9])(?:EVD|Evidence)[\s_-]*\d{1,5}", stem, re.IGNORECASE)
    has_leading_number = _filename_has_leading_number(filename, number)
    has_evidence_word_number = _filename_has_evidence_word_number(filename, number)
    if has_sprint and number is not None:
        return "Sprint + number"
    if suggested_id_matched and number is not None and (has_leading_number or has_evidence_word_number) and not has_tc_id:
        return "Sprint + number"
    if has_tc_id:
        return "Exact ID"
    if has_evidence_ref:
        return "Evidence ref"
    if number is not None:
        return "Number only"
    return "Unmatched"


def _is_auto_accepted(match_type: str) -> bool:
    return clean_text(match_type) in AUTO_ACCEPT_MATCH_TYPES


def _match_confidence(match_type: str, matched: bool) -> str:
    if not matched:
        return ""
    if _is_auto_accepted(match_type):
        return "High"
    return "Medium"


def _match_reason(match_type: str, matched: bool) -> str:
    if clean_text(match_type) == SPRINT_MISMATCH_MATCH_TYPE:
        return "Evidence sprint does not match the selected tracker sheet"
    if not matched:
        return "No workbook row matched filename"
    match_type = clean_text(match_type)
    reasons = {
        "Exact ID": "Exact filename test case ID matched workbook row",
        "Sprint + number": "Sprint-style evidence ID matched workbook row",
        "Evidence ref": "Evidence number matched workbook row; review recommended",
        "Number only": "Test case number matched workbook row; review recommended",
        "Manual": "Manual override from review grid",
    }
    return reasons.get(match_type, f"{match_type} match")


def clean_evidence_filename_part(text: Any, max_length: int = 54) -> str:
    """Clean a filename segment while keeping it readable."""
    cleaned = clean_text(text) or "Evidence"
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "", cleaned)
    cleaned = re.sub(r"[\s_]+", "-", cleaned)
    cleaned = re.sub(r"-+", "-", cleaned).strip(".- ")
    return (cleaned[:max_length].rstrip(".- ") or "Evidence")


def make_unique_filenames(filenames: Iterable[str]) -> list[str]:
    """Return unique filenames, appending _01, _02 when duplicates occur."""
    seen: dict[str, int] = {}
    unique: list[str] = []
    for filename in filenames:
        directory, base_name = os.path.split(clean_text(filename) or "evidence.dat")
        root, extension = os.path.splitext(base_name)
        key = base_name.casefold()
        count = seen.get(key, 0)
        if count:
            candidate = f"{root}_{count:02d}{extension}"
            while candidate.casefold() in seen:
                count += 1
                candidate = f"{root}_{count:02d}{extension}"
            base_name = candidate
            key = base_name.casefold()
        seen[key] = count + 1
        unique.append(f"{directory}/{base_name}" if directory else base_name)
    return unique


def _suggest_clean_filename(row: pd.Series | None, original_filename: str, suggested_tc_id: str, number: int | None) -> str:
    _root, extension = os.path.splitext(os.path.basename(original_filename))
    extension = extension.lower() or ".dat"
    status = normalize_status(row.get("_selected_tester_status") if row is not None else "")
    status = status if status != "Unknown" else "Status"
    feature = (
        clean_text(row.get("feature")) if row is not None else ""
    ) or (
        clean_text(row.get("scenario")) if row is not None else ""
    ) or (
        clean_text(row.get("module")) if row is not None else ""
    ) or "Evidence"
    tc_id = suggested_tc_id or (f"TC-{number:03d}" if number is not None else safe_filename(_root))
    base = f"{tc_id}_{status.replace(' ', '-')}_{clean_evidence_filename_part(feature)}"
    return f"{clean_evidence_filename_part(base, max_length=112)}{extension}"


def build_evidence_pack_review(
    files: Iterable[Any],
    df: pd.DataFrame,
    selected_sprint: Any = None,
    sheet_name: str | None = None,
) -> pd.DataFrame:
    """Build a review table for uploaded evidence files against the current tracker scope."""
    sprint_number = infer_sprint_number(df, selected_sprint, sheet_name)
    rows: list[dict[str, Any]] = []
    suggested_names: list[str] = []

    for file_index, upload in enumerate(files or []):
        filename = getattr(upload, "name", str(upload))
        number = extract_evidence_number(filename)
        evidence_sprint_number = extract_sprint_number(filename)
        suggested_tc_id = ""
        if sprint_number is not None and number is not None:
            suggested_tc_id = format_sprint_test_case_id(sprint_number, number)
        elif number is not None:
            suggested_tc_id = f"TC-{number:03d}"
        evidence_tc_id = extract_filename_test_case_id(filename) or suggested_tc_id

        sprint_mismatch = (
            sprint_number is not None
            and evidence_sprint_number is not None
            and int(evidence_sprint_number) != int(sprint_number)
        )
        if sprint_mismatch:
            matched_index, row = None, None
            matched = False
            match_type = SPRINT_MISMATCH_MATCH_TYPE
        else:
            matched_index, row = _match_tracker_row(df, suggested_tc_id, number)
            matched = row is not None
            suggested_id_matched = bool(
                matched
                and suggested_tc_id
                and _row_contains_identifier(row, suggested_tc_id, include_all_columns=True)
            )
            match_type = _filename_match_type(filename, number, matched, suggested_id_matched)
        auto_accepted = _is_auto_accepted(match_type)
        matched_tc_id = _row_display_tc_id(row) if matched else ""
        feature = clean_text(row.get("feature")) if matched else ""
        module = clean_text(row.get("module")) if matched else ""
        status = normalize_status(row.get("_selected_tester_status") if matched else "")
        suggested_filename = _suggest_clean_filename(row, filename, suggested_tc_id, number)
        suggested_names.append(suggested_filename)
        match_status = "Matched" if auto_accepted else ("Needs Review" if matched else "Unmatched")
        evidence_state = "Evidence Found" if auto_accepted else ("Needs Review" if matched else "Needs Review")

        rows.append(
            {
                "_file_index": file_index,
                "Include": bool(auto_accepted),
                "Original filename": filename,
                "Detected number": number,
                "Suggested Test Case ID": suggested_tc_id,
                "Evidence Test Case ID": evidence_tc_id,
                "Workbook Test Case ID": matched_tc_id,
                "Matched workbook Test Case ID": matched_tc_id,
                "Matched User Story": feature,
                "User Story / Feature": feature,
                "Epic": module,
                "Status": status if status != "Unknown" else "",
                "Suggested clean filename": suggested_filename,
                "Match type": match_type,
                "Match status": match_status,
                "Match confidence": _match_confidence(match_type, matched),
                "Match reason": _match_reason(match_type, matched),
                "Evidence state": evidence_state,
            }
        )

    unique_names = make_unique_filenames(suggested_names)
    for row, unique_name in zip(rows, unique_names):
        row["Suggested clean filename"] = unique_name

    return pd.DataFrame(
        rows,
        columns=[
            "_file_index",
            "Include",
            "Original filename",
            "Detected number",
            "Suggested Test Case ID",
            "Evidence Test Case ID",
            "Workbook Test Case ID",
            "Matched workbook Test Case ID",
            "Matched User Story",
            "User Story / Feature",
            "Epic",
            "Status",
            "Suggested clean filename",
            "Match type",
            "Match status",
            "Match confidence",
            "Match reason",
            "Evidence state",
        ],
    )


def find_tracker_row_by_display_id(df: pd.DataFrame, display_tc_id: Any) -> tuple[int | None, pd.Series | None]:
    """Find a tracker row by display or normalized test case ID."""
    target = clean_text(display_tc_id)
    if df is None or df.empty or not target:
        return None, None

    target_normalized = extract_test_case_id(target) or target
    target_relaxed = re.sub(r"[^a-z0-9]+", "", target.casefold())
    normalized_relaxed = re.sub(r"[^a-z0-9]+", "", target_normalized.casefold())
    for index, row in df.iterrows():
        values = [
            _row_display_tc_id(row),
            clean_text(row.get("_normalized_tc_id")),
            clean_text(row.get("_source_test_case_id")),
            clean_text(row.get("test_case_id")),
        ]
        for value in values:
            if not value:
                continue
            value_normalized = extract_test_case_id(value) or value
            value_relaxed = re.sub(r"[^a-z0-9]+", "", value.casefold())
            value_normalized_relaxed = re.sub(r"[^a-z0-9]+", "", value_normalized.casefold())
            if target_relaxed == value_relaxed or normalized_relaxed == value_normalized_relaxed:
                return index, row
    return None, None


def refresh_evidence_pack_review(
    review_df: pd.DataFrame,
    df: pd.DataFrame,
    previous_review_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Recompute dependent review fields after manual test-case match edits."""
    if review_df is None or review_df.empty:
        return pd.DataFrame()

    refreshed = review_df.copy()
    for column in [
        "Evidence Test Case ID",
        "Workbook Test Case ID",
        "Matched workbook Test Case ID",
        "Matched User Story",
        "Epic",
        "Match confidence",
        "Match reason",
    ]:
        if column not in refreshed.columns:
            refreshed[column] = ""
    if "Module / Epic" in refreshed.columns and "Epic" in refreshed.columns:
        refreshed["Epic"] = refreshed["Epic"].where(refreshed["Epic"].apply(lambda value: not is_blank(value)), refreshed["Module / Epic"])

    previous_matches: dict[int, str] = {}
    if previous_review_df is not None and not previous_review_df.empty:
        for index, row in previous_review_df.reset_index(drop=True).iterrows():
            previous_matches[index] = clean_text(row.get("Matched workbook Test Case ID")) or clean_text(
                row.get("Workbook Test Case ID")
            )

    suggested_names: list[str] = []
    for position, row in refreshed.reset_index(drop=True).iterrows():
        matched_tc_id = clean_text(row.get("Matched workbook Test Case ID")) or clean_text(row.get("Workbook Test Case ID"))
        original = clean_text(row.get("Original filename"))
        evidence_tc_id = clean_text(row.get("Evidence Test Case ID")) or extract_filename_test_case_id(original) or clean_text(
            row.get("Suggested Test Case ID")
        )
        refreshed.loc[refreshed.index[position], "Evidence Test Case ID"] = evidence_tc_id
        detected_number = row.get("Detected number")
        number = int(detected_number) if not is_blank(detected_number) else None
        match_type = clean_text(row.get("Match type")) or "Unmatched"
        changed = previous_review_df is not None and matched_tc_id != previous_matches.get(position, "")

        matched_index, tracker_row = find_tracker_row_by_display_id(df, matched_tc_id)
        if matched_tc_id and tracker_row is not None:
            if changed:
                match_type = "Manual"
            status = normalize_status(tracker_row.get("_selected_tester_status"))
            display_tc_id = _row_display_tc_id(tracker_row)
            refreshed.loc[refreshed.index[position], "Workbook Test Case ID"] = display_tc_id
            refreshed.loc[refreshed.index[position], "Matched workbook Test Case ID"] = display_tc_id
            refreshed.loc[refreshed.index[position], "Matched User Story"] = clean_text(tracker_row.get("feature"))
            refreshed.loc[refreshed.index[position], "User Story / Feature"] = clean_text(tracker_row.get("feature"))
            refreshed.loc[refreshed.index[position], "Epic"] = clean_text(tracker_row.get("module"))
            refreshed.loc[refreshed.index[position], "Status"] = status if status != "Unknown" else ""
            refreshed.loc[refreshed.index[position], "Suggested clean filename"] = _suggest_clean_filename(
                tracker_row,
                original,
                display_tc_id,
                number,
            )
            refreshed.loc[refreshed.index[position], "Match type"] = match_type
            refreshed.loc[refreshed.index[position], "Match confidence"] = _match_confidence(match_type, True)
            refreshed.loc[refreshed.index[position], "Match reason"] = _match_reason(match_type, True)
            if _is_auto_accepted(match_type):
                refreshed.loc[refreshed.index[position], "Match status"] = "Matched"
                refreshed.loc[refreshed.index[position], "Evidence state"] = "Evidence Found"
                refreshed.loc[refreshed.index[position], "Include"] = True
            else:
                refreshed.loc[refreshed.index[position], "Match status"] = "Needs Review"
                refreshed.loc[refreshed.index[position], "Evidence state"] = "Needs Review"
        elif not matched_tc_id:
            refreshed.loc[refreshed.index[position], "Workbook Test Case ID"] = ""
            refreshed.loc[refreshed.index[position], "Matched workbook Test Case ID"] = ""
            refreshed.loc[refreshed.index[position], "Matched User Story"] = ""
            refreshed.loc[refreshed.index[position], "User Story / Feature"] = ""
            refreshed.loc[refreshed.index[position], "Epic"] = ""
            refreshed.loc[refreshed.index[position], "Status"] = ""
            refreshed.loc[refreshed.index[position], "Match type"] = "Unmatched"
            refreshed.loc[refreshed.index[position], "Match status"] = "Unmatched"
            refreshed.loc[refreshed.index[position], "Match confidence"] = ""
            refreshed.loc[refreshed.index[position], "Match reason"] = _match_reason("Unmatched", False)
            refreshed.loc[refreshed.index[position], "Evidence state"] = "Needs Review"
            refreshed.loc[refreshed.index[position], "Include"] = False
        else:
            refreshed.loc[refreshed.index[position], "Match status"] = "Unmatched"
            refreshed.loc[refreshed.index[position], "Match confidence"] = "Low"
            refreshed.loc[refreshed.index[position], "Match reason"] = "Manual test case ID did not match any workbook row"
            refreshed.loc[refreshed.index[position], "Evidence state"] = "Needs Review"
            refreshed.loc[refreshed.index[position], "Include"] = False
        suggested_names.append(clean_text(refreshed.loc[refreshed.index[position], "Suggested clean filename"]))

    unique_names = make_unique_filenames(suggested_names)
    for position, unique_name in enumerate(unique_names):
        refreshed.loc[refreshed.index[position], "Suggested clean filename"] = unique_name
    return refreshed


def build_evidence_match_audit(
    files: Iterable[Any],
    df: pd.DataFrame,
    tester_name: str = "",
    selected_sprint: Any = None,
    sheet_name: str | None = None,
) -> pd.DataFrame:
    """Build the compatibility audit table used by dashboard metrics."""
    review = build_evidence_pack_review(files, df, selected_sprint, sheet_name)
    if review.empty:
        return pd.DataFrame(
            columns=[
                "original_filename",
                "extracted_test_case_id",
                "evidence_test_case_id",
                "workbook_test_case_id",
                "matched_workbook_test_case_id",
                "match_type",
                "match_status",
                "match_confidence",
                "match_reason",
                "evidence_state",
                "module",
                "feature",
                "status",
                "suggested_clean_filename",
            ]
        )
    return pd.DataFrame(
        {
            "original_filename": review["Original filename"],
            "extracted_test_case_id": review["Suggested Test Case ID"],
            "evidence_test_case_id": review["Evidence Test Case ID"],
            "workbook_test_case_id": review["Workbook Test Case ID"],
            "matched_workbook_test_case_id": review["Matched workbook Test Case ID"],
            "match_type": review["Match type"],
            "match_status": review["Match status"],
            "match_confidence": review["Match confidence"],
            "match_reason": review["Match reason"],
            "evidence_state": review["Evidence state"],
            "module": review["Epic"] if "Epic" in review.columns else review["Module / Epic"],
            "feature": review["User Story / Feature"],
            "status": review["Status"],
            "suggested_clean_filename": review["Suggested clean filename"],
        }
    )


def _upload_bytes(upload: Any) -> bytes:
    if hasattr(upload, "getvalue"):
        return upload.getvalue()
    if hasattr(upload, "read"):
        position = upload.tell() if hasattr(upload, "tell") else None
        data = upload.read()
        if position is not None and hasattr(upload, "seek"):
            upload.seek(position)
        return data
    return bytes(upload)


def build_renamed_evidence_zip(
    files: Iterable[Any],
    review_df: pd.DataFrame,
    include_unmatched: bool = False,
) -> bytes:
    """Build a ZIP containing selected evidence files with confirmed filenames."""
    uploads = {getattr(upload, "name", str(upload)): upload for upload in files or []}
    output = BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for _index, row in review_df.iterrows():
            original = clean_text(row.get("Original filename"))
            upload = uploads.get(original)
            if upload is None:
                continue
            matched = clean_text(row.get("Match status")) == "Matched" or not is_blank(
                row.get("Matched workbook Test Case ID")
            )
            included = bool(row.get("Include", False))
            if not included and not (include_unmatched and not matched):
                continue
            if matched:
                filename = clean_text(row.get("Suggested clean filename")) or safe_filename(original)
                archive_name = f"Renamed_Evidence/{filename}"
            elif include_unmatched:
                archive_name = f"Renamed_Evidence/Unmatched/{safe_filename(original)}"
            else:
                continue
            archive.writestr(archive_name, _upload_bytes(upload))
    output.seek(0)
    return output.getvalue()
