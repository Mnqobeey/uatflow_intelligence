"""Generic User Story evidence folder generation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
import os
import re
from typing import Any, Iterable
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd
from docx import Document
from docx.shared import Inches

from uatflow.evidence_pack import (
    extract_evidence_number,
    extract_filename_test_case_id,
    extract_sprint_number,
    extract_sprint_test_case_id,
    find_tracker_row_by_display_id,
)
from uatflow.normalizer import extract_test_case_id, normalize_status
from uatflow.utils import clean_text, is_blank


DOCUMENT_MODE_EVIDENCE_BACKED = "Evidence-backed only"
DOCUMENT_MODE_INCLUDE_EMPTY = "Include rows without screenshots"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}

STOP_TOKENS = {
    "a",
    "an",
    "and",
    "for",
    "from",
    "in",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
    "sprint",
    "tc",
    "evd",
    "evidence",
    "screenshot",
    "screen",
    "image",
    "img",
    "photo",
    "proof",
    "pass",
    "passed",
    "fail",
    "failed",
    "blocked",
    "no",
    "run",
    "norun",
    "status",
    "jpg",
    "jpeg",
    "png",
}


@dataclass
class ScreenshotMatch:
    filename: str
    upload: Any | None
    tracker_index: Any | None
    tracker_row: pd.Series | None
    evidence_tc_id: str
    workbook_tc_id: str
    detected_number: int | None
    include: bool
    match_confidence: str
    match_reason: str
    needs_review: bool = False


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


def _is_image_filename(filename: Any) -> bool:
    return os.path.splitext(clean_text(filename))[1].lower() in IMAGE_EXTENSIONS


def _relaxed(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", clean_text(value).casefold())


def _case_number(value: Any) -> int | None:
    text = clean_text(value)
    if not text:
        return None
    sprint_match = re.search(r"sprint[\s_-]*\d{1,3}[\s_-]*tc[\s_-]*(\d{1,6})", text, flags=re.IGNORECASE)
    if sprint_match:
        return int(sprint_match.group(1))
    extracted = extract_test_case_id(text)
    if extracted:
        numeric_match = re.search(r"TC_(\d{1,6})(?:$|_)", extracted, flags=re.IGNORECASE)
        if numeric_match:
            return int(numeric_match.group(1))
        trailing_match = re.search(r"_(\d{1,6})$", extracted)
        if trailing_match:
            return int(trailing_match.group(1))
    raw_numeric_match = re.search(r"(?:^|[^A-Za-z0-9])TC[\s_-]*(\d{1,6})(?=$|[^A-Za-z0-9])", text, flags=re.IGNORECASE)
    if raw_numeric_match:
        return int(raw_numeric_match.group(1))
    return None


def _row_display_tc_id(row: pd.Series | dict[str, Any] | None) -> str:
    if row is None:
        return ""
    columns = row.index if isinstance(row, pd.Series) else row
    for column in ["_display_tc_id", "_source_test_case_id", "test_case_id", "_normalized_tc_id"]:
        if column in columns:
            value = row.get(column)
            if not is_blank(value):
                return clean_text(value)
    return ""


def _row_case_values(row: pd.Series) -> list[str]:
    values: list[str] = []
    for column in ["_display_tc_id", "_source_test_case_id", "test_case_id", "_normalized_tc_id"]:
        if column in row.index and not is_blank(row.get(column)):
            values.append(clean_text(row.get(column)))
    return values


def _row_all_text(row: pd.Series) -> str:
    return " ".join(clean_text(value) for value in row.to_dict().values() if not is_blank(value))


def _story_name(row: pd.Series | dict[str, Any] | None) -> str:
    if row is None:
        return "Unspecified User Story"
    return clean_text(row.get("feature")) or clean_text(row.get("User Story / Feature")) or "Unspecified User Story"


def _document_filename(story: str) -> str:
    cleaned = clean_text(story) or "Unspecified User Story"
    cleaned = re.sub(r'[<>:"/\\|?*]+', "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return f"{(cleaned[:120].rstrip() or 'Unspecified User Story')}.docx"


def _unique_document_name(story: str, used_names: set[str]) -> str:
    candidate = _document_filename(story)
    stem, extension = os.path.splitext(candidate)
    counter = 1
    while candidate.casefold() in used_names:
        candidate = f"{stem}_{counter:02d}{extension}"
        counter += 1
    used_names.add(candidate.casefold())
    return candidate


def _path_segment(value: Any, fallback: str) -> str:
    cleaned = clean_text(value) or fallback
    cleaned = re.sub(r'[<>:"/\\|?*]+', "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned or fallback


def _country_segment(value: Any) -> str:
    return _path_segment(clean_text(value).upper(), "UG")


def _device_segment(value: Any) -> str:
    device = clean_text(value)
    if device.casefold() == "ios":
        device = "iOS"
    return _path_segment(device, "Unspecified Device")


def _extract_work_package(value: Any) -> str:
    text = clean_text(value)
    if not text or text == "All":
        return ""
    wp_match = re.search(r"(?:^|[^A-Za-z0-9])WP[\s_-]*(\d{1,3})(?=$|[^A-Za-z0-9])", text, flags=re.IGNORECASE)
    if wp_match:
        return f"WP-{int(wp_match.group(1))}"
    sprint_match = re.search(r"(?:^|[^A-Za-z0-9])Sprint[\s_-]*(\d{1,3})(?=$|[^A-Za-z0-9])", text, flags=re.IGNORECASE)
    if sprint_match:
        return f"WP-{int(sprint_match.group(1))}"
    if re.fullmatch(r"\d{1,3}", text):
        return f"WP-{int(text)}"
    return ""


def _infer_work_package(metadata: dict[str, Any], tracker_df: pd.DataFrame, review_df: pd.DataFrame) -> str:
    for key in ["work_package", "wp", "sprint", "selected_sprint", "sheet_name", "scope"]:
        work_package = _extract_work_package(metadata.get(key))
        if work_package:
            return work_package

    if tracker_df is not None and not tracker_df.empty and "sprint" in tracker_df.columns:
        for value in tracker_df["sprint"].dropna().tolist():
            work_package = _extract_work_package(value)
            if work_package:
                return work_package

    if review_df is not None and not review_df.empty:
        for column in ["Evidence Test Case ID", "Suggested Test Case ID", "Original filename"]:
            if column not in review_df.columns:
                continue
            for value in review_df[column].dropna().tolist():
                work_package = _extract_work_package(value)
                if work_package:
                    return work_package

    return "WP"


def _selected_sprint_number(metadata: dict[str, Any], tracker_df: pd.DataFrame) -> int | None:
    for key in ["work_package", "wp", "sprint", "selected_sprint", "sheet_name", "scope"]:
        sprint_number = extract_sprint_number(metadata.get(key))
        if sprint_number is not None:
            return sprint_number

    if tracker_df is not None and not tracker_df.empty and "sprint" in tracker_df.columns:
        for value in tracker_df["sprint"].dropna().tolist():
            sprint_number = extract_sprint_number(value)
            if sprint_number is not None:
                return sprint_number
    return None


def _business_folder_path(metadata: dict[str, Any], tracker_df: pd.DataFrame, review_df: pd.DataFrame) -> str:
    project = _path_segment(metadata.get("project_folder") or metadata.get("project") or "Digital Revive Mobile UAT", "UAT")
    country = _country_segment(metadata.get("country"))
    device = _device_segment(metadata.get("device") or metadata.get("channel"))
    work_package = _path_segment(_infer_work_package(metadata, tracker_df, review_df), "WP")
    return f"{project}/{country}/{device}/{work_package}"


def _module_name(row: pd.Series | dict[str, Any]) -> str:
    return clean_text(row.get("module")) or clean_text(row.get("Epic")) or clean_text(row.get("Module / Epic")) or "-"


def _status_name(row: pd.Series | dict[str, Any]) -> str:
    status = normalize_status(
        row.get("_selected_tester_status")
        or row.get("_normalized_status")
        or row.get("status")
        or row.get("Status")
    )
    return "" if status == "Unknown" else status


def _tokenize(value: Any) -> list[str]:
    return re.findall(r"[a-z0-9]+", clean_text(value).casefold())


def _story_tokens(value: Any) -> set[str]:
    return {token for token in _tokenize(value) if len(token) > 1 and not token.isdigit() and token not in STOP_TOKENS}


def _filename_story_tokens(filename: str) -> set[str]:
    stem = os.path.splitext(os.path.basename(clean_text(filename)))[0]
    stem = re.sub(r"sprint[\s_-]*\d{1,3}[\s_-]*tc[\s_-]*\d{1,6}", " ", stem, flags=re.IGNORECASE)
    stem = re.sub(r"(?:^|[^A-Za-z0-9])(?:EVD|Evidence|IMG|Screenshot)[\s_-]*\d{1,6}", " ", stem, flags=re.IGNORECASE)
    stem = re.sub(r"(?:^|[^A-Za-z0-9])TC[\s_-]*\d{1,6}", " ", stem, flags=re.IGNORECASE)
    return _story_tokens(stem)


def _story_match_score(filename_tokens: set[str], story: str) -> float:
    tokens = _story_tokens(story)
    if not filename_tokens or not tokens:
        return 0.0
    shared = filename_tokens & tokens
    if not shared:
        return 0.0
    if len(tokens) == 1:
        return 1.0
    if len(shared) >= 2 or len(shared) / len(tokens) >= 0.5:
        return len(shared) / len(tokens)
    return 0.0


def _candidate_indexes_by_case_fields(tracker_df: pd.DataFrame, case_id: str) -> list[tuple[Any, pd.Series]]:
    target = clean_text(case_id)
    if tracker_df is None or tracker_df.empty or not target:
        return []
    normalized_target = extract_test_case_id(target) or target
    target_relaxed = _relaxed(target)
    normalized_relaxed = _relaxed(normalized_target)
    candidates: list[tuple[Any, pd.Series]] = []
    for index, row in tracker_df.iterrows():
        for value in _row_case_values(row):
            value_normalized = extract_test_case_id(value) or value
            if target_relaxed == _relaxed(value) or normalized_relaxed == _relaxed(value_normalized):
                candidates.append((index, row))
                break
    return candidates


def _candidate_indexes_containing_id(tracker_df: pd.DataFrame, case_id: str) -> list[tuple[Any, pd.Series]]:
    target = clean_text(case_id)
    if tracker_df is None or tracker_df.empty or not target:
        return []
    target_relaxed = _relaxed(target)
    candidates: list[tuple[Any, pd.Series]] = []
    for index, row in tracker_df.iterrows():
        row_text = _row_all_text(row)
        if target.casefold() in row_text.casefold() or target_relaxed in _relaxed(row_text):
            candidates.append((index, row))
    return candidates


def _candidate_indexes_by_number_and_story(
    tracker_df: pd.DataFrame,
    number: int | None,
    filename_tokens: set[str],
) -> list[tuple[Any, pd.Series]]:
    if tracker_df is None or tracker_df.empty or number is None:
        return []
    candidates: list[tuple[float, Any, pd.Series]] = []
    for index, row in tracker_df.iterrows():
        row_numbers = {_case_number(value) for value in _row_case_values(row)}
        row_numbers.discard(None)
        if number not in row_numbers:
            continue
        score = _story_match_score(filename_tokens, _story_name(row))
        if score > 0:
            candidates.append((score, index, row))
    candidates.sort(key=lambda item: (-item[0], clean_text(_row_display_tc_id(item[2]))))
    return [(index, row) for _score, index, row in candidates]


def _candidate_indexes_by_story(tracker_df: pd.DataFrame, filename_tokens: set[str]) -> list[tuple[Any, pd.Series]]:
    if tracker_df is None or tracker_df.empty or not filename_tokens:
        return []
    candidates: list[tuple[float, Any, pd.Series]] = []
    for index, row in tracker_df.iterrows():
        score = _story_match_score(filename_tokens, _story_name(row))
        if score > 0:
            candidates.append((score, index, row))
    candidates.sort(key=lambda item: (-item[0], clean_text(_row_display_tc_id(item[2]))))
    return [(index, row) for _score, index, row in candidates]


def _select_candidate(
    candidates: list[tuple[Any, pd.Series]],
    confidence: str,
    reason: str,
    needs_review: bool = False,
) -> tuple[Any | None, pd.Series | None, str, str, bool]:
    if not candidates:
        return None, None, "", "", False
    index, row = candidates[0]
    if len(candidates) > 1:
        return index, row, "Low", f"{reason}; duplicate candidate matches", True
    return index, row, confidence, reason, needs_review


def _review_value(row: pd.Series, *columns: str) -> str:
    for column in columns:
        if column in row.index and not is_blank(row.get(column)):
            return clean_text(row.get(column))
    return ""


def _detected_number(row: pd.Series, filename: str, evidence_tc_id: str) -> int | None:
    value = row.get("Detected number") if "Detected number" in row.index else None
    if not is_blank(value) and not pd.isna(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            pass
    return _case_number(evidence_tc_id) or extract_evidence_number(filename)


def _ids_mismatch(evidence_tc_id: str, workbook_tc_id: str) -> bool:
    if not evidence_tc_id or not workbook_tc_id:
        return False
    if _relaxed(evidence_tc_id) == _relaxed(workbook_tc_id):
        return False
    evidence_number = _case_number(evidence_tc_id)
    workbook_number = _case_number(workbook_tc_id)
    return evidence_number is None or workbook_number is None or evidence_number != workbook_number


def _match_screenshot_to_tracker(
    review_row: pd.Series,
    tracker_df: pd.DataFrame,
    upload: Any | None,
    selected_sprint_number: int | None = None,
) -> ScreenshotMatch:
    filename = _review_value(review_row, "Original filename")
    evidence_tc_id = (
        _review_value(review_row, "Evidence Test Case ID")
        or extract_filename_test_case_id(filename)
        or _review_value(review_row, "Suggested Test Case ID")
    )
    workbook_tc_id = _review_value(review_row, "Workbook Test Case ID", "Matched workbook Test Case ID")
    number = _detected_number(review_row, filename, evidence_tc_id)
    include = bool(review_row.get("Include", False))
    filename_tokens = _filename_story_tokens(filename)
    match_type = _review_value(review_row, "Match type")
    evidence_sprint_number = extract_sprint_number(filename) or extract_sprint_number(evidence_tc_id)

    if (
        match_type != "Manual"
        and selected_sprint_number is not None
        and evidence_sprint_number is not None
        and int(evidence_sprint_number) != int(selected_sprint_number)
    ):
        return ScreenshotMatch(
            filename=filename,
            upload=upload,
            tracker_index=None,
            tracker_row=None,
            evidence_tc_id=evidence_tc_id,
            workbook_tc_id=workbook_tc_id,
            detected_number=number,
            include=False,
            match_confidence="",
            match_reason="Evidence sprint does not match the selected tracker sheet",
            needs_review=False,
        )

    if match_type == "Manual" and workbook_tc_id:
        index, row = find_tracker_row_by_display_id(tracker_df, workbook_tc_id)
        if row is not None:
            workbook_tc_id = _row_display_tc_id(row) or workbook_tc_id
            return ScreenshotMatch(
                filename=filename,
                upload=upload,
                tracker_index=index,
                tracker_row=row,
                evidence_tc_id=evidence_tc_id,
                workbook_tc_id=workbook_tc_id,
                detected_number=number,
                include=include,
                match_confidence="High",
                match_reason="Manual override from review grid",
                needs_review=_ids_mismatch(evidence_tc_id, workbook_tc_id),
            )

    filename_case_id = extract_filename_test_case_id(filename) or evidence_tc_id
    index, row, confidence, reason, needs_review = _select_candidate(
        _candidate_indexes_by_case_fields(tracker_df, filename_case_id),
        "High",
        "Exact filename test case ID matched workbook test case fields",
    )
    if row is None:
        sprint_id = extract_sprint_test_case_id(filename) or extract_sprint_test_case_id(evidence_tc_id)
        if sprint_id:
            index, row, confidence, reason, needs_review = _select_candidate(
                _candidate_indexes_containing_id(tracker_df, sprint_id),
                "High",
                "Exact Sprint-style evidence ID matched workbook row",
            )
            evidence_tc_id = evidence_tc_id or sprint_id
    if row is None:
        index, row, confidence, reason, needs_review = _select_candidate(
            _candidate_indexes_by_number_and_story(tracker_df, number, filename_tokens),
            "Medium",
            "Test case number and User Story tokens matched workbook row",
        )
    if row is None:
        index, row, confidence, reason, needs_review = _select_candidate(
            _candidate_indexes_by_story(tracker_df, filename_tokens),
            "Low",
            "User Story token match only; review required",
            needs_review=True,
        )
    if row is None and workbook_tc_id:
        index, row = find_tracker_row_by_display_id(tracker_df, workbook_tc_id)
        if row is not None:
            confidence = "High"
            reason = "Manual workbook test case override from review grid"
            needs_review = _ids_mismatch(evidence_tc_id, workbook_tc_id)

    if row is None:
        return ScreenshotMatch(
            filename=filename,
            upload=upload,
            tracker_index=None,
            tracker_row=None,
            evidence_tc_id=evidence_tc_id,
            workbook_tc_id=workbook_tc_id,
            detected_number=number,
            include=include,
            match_confidence="",
            match_reason="No workbook row matched filename",
            needs_review=False,
        )

    workbook_tc_id = _row_display_tc_id(row) or workbook_tc_id
    if _ids_mismatch(evidence_tc_id, workbook_tc_id):
        needs_review = True
        if "evidence ID/workbook ID mismatch" not in reason.casefold():
            reason = f"{reason}; evidence ID/workbook ID mismatch"
    return ScreenshotMatch(
        filename=filename,
        upload=upload,
        tracker_index=index,
        tracker_row=row,
        evidence_tc_id=evidence_tc_id,
        workbook_tc_id=workbook_tc_id,
        detected_number=number,
        include=include,
        match_confidence=confidence,
        match_reason=reason,
        needs_review=needs_review or confidence != "High",
    )


def _uploads_by_name(files: Iterable[Any] | None) -> dict[str, Any]:
    return {getattr(upload, "name", str(upload)): upload for upload in files or []}


def _build_match_outputs(
    review_df: pd.DataFrame,
    tracker_df: pd.DataFrame,
    files: Iterable[Any] | None,
    selected_sprint_number: int | None = None,
) -> dict[Any, list[ScreenshotMatch]]:
    uploads = _uploads_by_name(files)
    screenshots_by_index: dict[Any, list[ScreenshotMatch]] = {}
    if review_df is None or review_df.empty:
        return screenshots_by_index

    for _review_index, review_row in review_df.iterrows():
        filename = _review_value(review_row, "Original filename")
        if not filename or not _is_image_filename(filename):
            continue
        match = _match_screenshot_to_tracker(review_row, tracker_df, uploads.get(filename), selected_sprint_number)
        if match.tracker_index is None or match.tracker_row is None:
            continue
        if match.include:
            screenshots_by_index.setdefault(match.tracker_index, []).append(match)

    for screenshots in screenshots_by_index.values():
        screenshots.sort(key=lambda item: (item.detected_number or 10_000, clean_text(item.filename)))
    return screenshots_by_index


def _set_table_cell(cell, value: Any, bold: bool = False) -> None:
    paragraph = cell.paragraphs[0]
    paragraph.text = ""
    run = paragraph.add_run(clean_text(value) or "-")
    run.bold = bold


def _add_metadata_table(document: Document, row: pd.Series, output_tc_id: str, metadata: dict[str, Any]) -> None:
    table = document.add_table(rows=6, cols=2)
    rows = [
        ("Epic", _module_name(row)),
        ("Test Case ID", output_tc_id or "-"),
        ("Country", metadata.get("country", "UG")),
        ("User Details", metadata.get("tester_name", "")),
        ("Device", metadata.get("device", "")),
        ("Build Number", metadata.get("build_number", "")),
    ]
    for table_row, (label, value) in zip(table.rows, rows):
        _set_table_cell(table_row.cells[0], label, bold=True)
        _set_table_cell(table_row.cells[1], value)


def _section_evidence_id(screenshots: list[ScreenshotMatch]) -> str:
    for screenshot in screenshots:
        if screenshot.evidence_tc_id:
            return screenshot.evidence_tc_id
    return ""


def _evd_number(evidence_tc_id: str, workbook_tc_id: str, fallback_number: int) -> tuple[int, str]:
    evidence_number = _case_number(evidence_tc_id)
    if evidence_number is not None:
        return evidence_number, "Evidence Test Case ID"
    return fallback_number, "Fallback sequence"


def _case_sort_key(row: pd.Series, screenshots: list[ScreenshotMatch], position: int) -> tuple[int, str]:
    evidence_number = _case_number(_section_evidence_id(screenshots))
    workbook_number = _case_number(_row_display_tc_id(row))
    return (
        evidence_number if evidence_number is not None else workbook_number if workbook_number is not None else 10_000 + position,
        _row_display_tc_id(row),
    )


def _add_evidence_case(
    document: Document,
    row: pd.Series,
    screenshots: list[ScreenshotMatch],
    metadata: dict[str, Any],
    fallback_number: int,
) -> None:
    workbook_tc_id = _row_display_tc_id(row)
    evidence_tc_id = _section_evidence_id(screenshots)
    output_tc_id = evidence_tc_id or workbook_tc_id or "-"
    status = _status_name(row) or "-"
    evd_number, _evd_source = _evd_number(evidence_tc_id, workbook_tc_id, fallback_number)
    heading = document.add_paragraph()
    heading_run = heading.add_run(f"EVD-{evd_number} - {output_tc_id} - {status}")
    heading_run.bold = True
    _add_metadata_table(document, row, output_tc_id, metadata)
    if screenshots:
        for screenshot in screenshots:
            if screenshot.upload is not None:
                try:
                    document.add_picture(BytesIO(_upload_bytes(screenshot.upload)), width=Inches(5.8))
                    continue
                except Exception:
                    pass
            document.add_paragraph(screenshot.filename)
    else:
        document.add_paragraph("No matching screenshots found")
    document.add_paragraph()


def _build_story_document(
    story_rows: list[tuple[Any, pd.Series, list[ScreenshotMatch]]],
    metadata: dict[str, Any],
) -> bytes:
    document = Document()
    section = document.sections[0]
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)

    for fallback_number, (_row_index, row, screenshots) in enumerate(story_rows, start=1):
        _add_evidence_case(document, row, screenshots, metadata, fallback_number)

    output = BytesIO()
    document.save(output)
    output.seek(0)
    return output.getvalue()


def _folder_name(generated_at: datetime | None = None) -> str:
    timestamp = (generated_at or datetime.now()).strftime("%Y%m%d_%H%M%S")
    return f"generated_{timestamp}"


def _story_groups_for_export(
    tracker_df: pd.DataFrame,
    screenshots_by_index: dict[Any, list[ScreenshotMatch]],
    document_mode: str,
) -> dict[str, list[tuple[Any, pd.Series, list[ScreenshotMatch]]]]:
    groups: dict[str, list[tuple[Any, pd.Series, list[ScreenshotMatch]]]] = {}
    if tracker_df is None or tracker_df.empty:
        return groups
    include_empty = document_mode == DOCUMENT_MODE_INCLUDE_EMPTY
    for position, (row_index, row) in enumerate(tracker_df.iterrows()):
        screenshots = screenshots_by_index.get(row_index, [])
        if not screenshots and not include_empty:
            continue
        groups.setdefault(_story_name(row), []).append((row_index, row, screenshots))
    for rows in groups.values():
        rows.sort(key=lambda item: _case_sort_key(item[1], item[2], len(rows)))
    return groups


def build_structured_evidence_folder_zip(
    review_df: pd.DataFrame,
    tracker_df: pd.DataFrame,
    files: Iterable[Any] | None = None,
    metadata: dict[str, Any] | None = None,
    generated_at: datetime | None = None,
    document_mode: str = DOCUMENT_MODE_EVIDENCE_BACKED,
) -> bytes:
    """Build a ZIP containing one DOCX per User Story in the shared evidence folder layout."""
    metadata = metadata or {}
    tracker = tracker_df.copy() if tracker_df is not None else pd.DataFrame()
    selected_sprint_number = _selected_sprint_number(metadata, tracker)
    screenshots_by_index = _build_match_outputs(review_df, tracker, files, selected_sprint_number)
    story_groups = _story_groups_for_export(tracker, screenshots_by_index, document_mode)
    folder = _folder_name(generated_at)
    business_folder = _business_folder_path(metadata, tracker, review_df)

    output = BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        used_document_names: set[str] = set()
        for story, rows in sorted(story_groups.items(), key=lambda item: item[0].casefold()):
            document_name = _unique_document_name(story, used_document_names)
            document_path = f"{business_folder}/{document_name}"
            document_bytes = _build_story_document(rows, metadata)
            archive.writestr(f"{folder}/{document_path}", document_bytes)

    output.seek(0)
    return output.getvalue()
