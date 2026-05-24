"""DOCX evidence pack generation."""

from __future__ import annotations

from io import BytesIO
import os
from typing import Any, Iterable

import pandas as pd
from docx import Document
from docx.shared import Inches, Pt

from uatflow.utils import clean_text, is_blank


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}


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


def _add_metadata_line(document: Document, label: str, value: Any) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run(f"{label}: ")
    run.bold = True
    paragraph.add_run(clean_text(value) or "-")


def _evd_label(number: Any) -> str:
    try:
        if is_blank(number) or pd.isna(number):
            return "EVD"
        return f"EVD-{int(number):02d}"
    except (TypeError, ValueError):
        return "EVD"


def _detected_number_sort_value(number: Any) -> int:
    if is_blank(number) or pd.isna(number):
        return 0
    try:
        return int(number)
    except (TypeError, ValueError):
        return 0


def add_evidence_item_block(document: Document, item: dict[str, Any], upload: Any | None = None) -> None:
    """Add one evidence item block to the document."""
    heading = (
        f"{_evd_label(item.get('Detected number'))} - "
        f"{clean_text(item.get('Matched workbook Test Case ID')) or clean_text(item.get('Suggested Test Case ID')) or '-'} - "
        f"{clean_text(item.get('Status')) or '-'}"
    )
    document.add_heading(heading, level=3)
    _add_metadata_line(document, "Epic", item.get("Epic") or item.get("Module / Epic"))
    _add_metadata_line(document, "User Story", item.get("User Story / Feature"))
    _add_metadata_line(
        document,
        "Test Case ID",
        clean_text(item.get("Matched workbook Test Case ID")) or clean_text(item.get("Suggested Test Case ID")),
    )
    _add_metadata_line(document, "Country", item.get("Country"))
    _add_metadata_line(document, "User Details", item.get("User Details"))
    _add_metadata_line(document, "Device", item.get("Device"))
    _add_metadata_line(document, "Status", item.get("Status"))
    _add_metadata_line(document, "Evidence filename", item.get("Suggested clean filename"))
    _add_metadata_line(document, "Remarks", item.get("Remarks"))
    _add_metadata_line(document, "Defect reference", item.get("Defect reference"))

    filename = clean_text(item.get("Original filename"))
    extension = os.path.splitext(filename)[1].lower()
    if upload is not None and extension in IMAGE_EXTENSIONS:
        try:
            document.add_picture(BytesIO(_upload_bytes(upload)), width=Inches(5.8))
        except Exception:
            _add_metadata_line(document, "Image preview", "Could not embed this image; filename listed above.")
    document.add_paragraph()


def build_evidence_pack_docx(
    evidence_items: pd.DataFrame | Iterable[dict[str, Any]],
    files: Iterable[Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> bytes:
    """Build an Evidence Pack Summary DOCX and return it as bytes."""
    metadata = metadata or {}
    if isinstance(evidence_items, pd.DataFrame):
        rows = evidence_items.to_dict("records")
    else:
        rows = list(evidence_items)

    uploads = {getattr(upload, "name", str(upload)): upload for upload in files or []}
    document = Document()
    document.core_properties.title = "Evidence Pack Summary"
    document.add_heading("Evidence Pack Summary", level=1)
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    _add_metadata_line(document, "Tester", metadata.get("tester_name"))
    _add_metadata_line(document, "Country", metadata.get("country", "UG"))
    _add_metadata_line(document, "Device", metadata.get("device"))
    _add_metadata_line(document, "Scope", metadata.get("scope"))
    document.add_paragraph()

    included_rows = [row for row in rows if bool(row.get("Include", True))]
    included_rows.sort(
        key=lambda row: (
            clean_text(row.get("User Story / Feature")),
            clean_text(row.get("Matched workbook Test Case ID")) or clean_text(row.get("Suggested Test Case ID")),
            _detected_number_sort_value(row.get("Detected number")),
        )
    )

    current_feature = None
    current_tc_id = None
    for row in included_rows:
        feature = clean_text(row.get("User Story / Feature")) or "Unspecified User Story"
        tc_id = clean_text(row.get("Matched workbook Test Case ID")) or clean_text(row.get("Suggested Test Case ID")) or "-"
        if feature != current_feature:
            document.add_heading(feature, level=2)
            current_feature = feature
            current_tc_id = None
        if tc_id != current_tc_id:
            document.add_heading(tc_id, level=3)
            current_tc_id = tc_id

        item = dict(row)
        item.setdefault("Country", metadata.get("country", "UG"))
        item.setdefault("User Details", metadata.get("tester_name", ""))
        item.setdefault("Device", metadata.get("device", ""))
        item.setdefault("Remarks", metadata.get("remarks", ""))
        item.setdefault("Defect reference", metadata.get("defect_reference", ""))
        upload = uploads.get(clean_text(row.get("Original filename")))
        add_evidence_item_block(document, item, upload)

    if not included_rows:
        document.add_paragraph("No evidence items were selected for this pack.")

    output = BytesIO()
    document.save(output)
    output.seek(0)
    return output.getvalue()
