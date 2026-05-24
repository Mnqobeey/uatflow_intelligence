from datetime import datetime
from io import BytesIO
from zipfile import ZipFile

import pandas as pd
from docx import Document

from uatflow.normalizer import normalize_tracker
from uatflow.structured_evidence_docs import (
    DOCUMENT_MODE_INCLUDE_EMPTY,
    build_structured_evidence_folder_zip,
)


class FakeUpload:
    def __init__(self, name: str, content: bytes = b"not-a-real-image"):
        self.name = name
        self._content = content

    def getvalue(self) -> bytes:
        return self._content


def _doc_text(document: Document) -> str:
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


def _table_text(document: Document) -> str:
    return "\n".join(cell.text for table in document.tables for row in table.rows for cell in row.cells)


def test_builds_clean_user_story_evidence_folder_by_feature():
    tracker = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": [
                    "TC_DR_Apply for credit card_095",
                    "TC_DR_Change language_001",
                    "TC_DR_Logout_002",
                ],
                "feature": ["Apply for credit card", "Change language", "Logout & feedback"],
                "module": ["Credit Card", "Settings", "Settings"],
                "status": ["Pass", "Fail", "No Run"],
                "legacy_id": ["Sprint3-TC-095", "", ""],
            }
        )
    )
    review = pd.DataFrame(
        [
            {
                "Include": True,
                "Original filename": "Sprint3-TC-095_EVD-01.jpg",
                "Detected number": 95,
                "Evidence Test Case ID": "Sprint3-TC-095",
                "Matched workbook Test Case ID": "",
            },
            {
                "Include": True,
                "Original filename": "Sprint3-TC-095_EVD-02.jpg",
                "Detected number": 95,
                "Evidence Test Case ID": "Sprint3-TC-095",
                "Matched workbook Test Case ID": "",
            },
            {
                "Include": True,
                "Original filename": "TC_DR_Change language_001_EVD-01.jpg",
                "Detected number": 1,
                "Evidence Test Case ID": "TC_DR_CHANGE_LANGUAGE_001",
                "Matched workbook Test Case ID": "",
            },
        ]
    )

    zip_bytes = build_structured_evidence_folder_zip(
        review,
        tracker,
        [
            FakeUpload("Sprint3-TC-095_EVD-01.jpg"),
            FakeUpload("Sprint3-TC-095_EVD-02.jpg"),
            FakeUpload("TC_DR_Change language_001_EVD-01.jpg"),
        ],
        metadata={"tester_name": "Thando", "country": "UG", "device": "Harmony", "build_number": "1.0 H58"},
        generated_at=datetime(2026, 5, 8, 10, 48, 15),
    )

    with ZipFile(BytesIO(zip_bytes)) as archive:
        names = set(archive.namelist())
        apply_docx = "generated_20260508_104815/Digital Revive Mobile UAT/UG/Harmony/WP-3/Apply for credit card.docx"
        change_docx = "generated_20260508_104815/Digital Revive Mobile UAT/UG/Harmony/WP-3/Change language.docx"
        logout_docx = "generated_20260508_104815/Digital Revive Mobile UAT/UG/Harmony/WP-3/Logout & feedback.docx"
        assert apply_docx in names
        assert change_docx in names
        assert logout_docx not in names
        assert not any(name.endswith(".csv") for name in names)

        document = Document(BytesIO(archive.read(apply_docx)))
        text = _doc_text(document)
        table_text = _table_text(document)
        table_row_counts = [len(table.rows) for table in document.tables]

    assert "Build No:- 1.0 H58" not in text
    assert "EVD-95 - Sprint3-TC-095 - Pass" in text
    assert text.index("Sprint3-TC-095_EVD-01.jpg") < text.index("Sprint3-TC-095_EVD-02.jpg")
    assert table_row_counts == [6]
    assert "Epic\nCredit Card" in table_text
    assert "Test Case ID\nSprint3-TC-095" in table_text
    assert "Country\nUG" in table_text
    assert "User Details\nThando" in table_text
    assert "Device\nHarmony" in table_text
    assert "Build Number\n1.0 H58" in table_text


def test_include_rows_without_screenshots_mode_adds_empty_sections():
    tracker = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": ["Sprint5-TC-001", "Sprint5-TC-002"],
                "feature": ["Change language", "Logout & feedback"],
                "module": ["Settings", "Settings"],
                "status": ["Pass", "No Run"],
            }
        )
    )

    zip_bytes = build_structured_evidence_folder_zip(
        pd.DataFrame(),
        tracker,
        [],
        metadata={"country": "UG", "device": "Harmony", "sprint": "Sprint 5"},
        generated_at=datetime(2026, 5, 8, 10, 48, 15),
        document_mode=DOCUMENT_MODE_INCLUDE_EMPTY,
    )

    with ZipFile(BytesIO(zip_bytes)) as archive:
        names = set(archive.namelist())
        assert "generated_20260508_104815/Digital Revive Mobile UAT/UG/Harmony/WP-5/Change language.docx" in names
        assert "generated_20260508_104815/Digital Revive Mobile UAT/UG/Harmony/WP-5/Logout & feedback.docx" in names
        assert not any(name.endswith(".csv") for name in names)


def test_zip_contains_only_matched_user_story_documents_without_csv_audits():
    tracker = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": ["TC_DR_Change language_042", "TC_DR_Apply for credit card_095"],
                "feature": ["Change language", "Apply for credit card"],
                "module": ["Settings", "Credit Card"],
                "status": ["Pass", "Pass"],
                "reference": ["", "Sprint3-TC-095"],
            }
        )
    )
    review = pd.DataFrame(
        [
            {
                "Include": True,
                "Original filename": "EVD-042_change-language-confirmation.jpg",
                "Detected number": 42,
                "Evidence Test Case ID": "",
                "Matched workbook Test Case ID": "",
            },
            {
                "Include": True,
                "Original filename": "change-language-screen.jpg",
                "Detected number": "",
                "Evidence Test Case ID": "",
                "Matched workbook Test Case ID": "",
            },
            {
                "Include": True,
                "Original filename": "Sprint3-TC-003_EVD-01.jpg",
                "Detected number": 3,
                "Evidence Test Case ID": "Sprint3-TC-003",
                "Matched workbook Test Case ID": "",
            },
            {
                "Include": True,
                "Original filename": "Sprint3-TC-095_EVD-01.jpg",
                "Detected number": 95,
                "Evidence Test Case ID": "Sprint3-TC-095",
                "Matched workbook Test Case ID": "",
            },
        ]
    )

    zip_bytes = build_structured_evidence_folder_zip(
        review,
        tracker,
        [
            FakeUpload("EVD-042_change-language-confirmation.jpg"),
            FakeUpload("change-language-screen.jpg"),
            FakeUpload("Sprint3-TC-003_EVD-01.jpg"),
            FakeUpload("Sprint3-TC-095_EVD-01.jpg"),
        ],
        generated_at=datetime(2026, 5, 8, 10, 48, 15),
    )

    with ZipFile(BytesIO(zip_bytes)) as archive:
        names = set(archive.namelist())
        assert not any(name.endswith(".csv") for name in names)
        change_docx = "generated_20260508_104815/Digital Revive Mobile UAT/UG/Unspecified Device/WP-3/Change language.docx"
        apply_docx = "generated_20260508_104815/Digital Revive Mobile UAT/UG/Unspecified Device/WP-3/Apply for credit card.docx"
        assert change_docx in names
        assert apply_docx in names
        change_text = _doc_text(Document(BytesIO(archive.read(change_docx))))
        apply_text = _doc_text(Document(BytesIO(archive.read(apply_docx))))

    assert "EVD-1" in change_text
    assert "EVD-042_change-language-confirmation.jpg" in change_text
    assert "Sprint3-TC-095_EVD-01.jpg" in apply_text
    assert "Sprint3-TC-003_EVD-01.jpg" not in change_text + apply_text


def test_structured_export_ignores_cross_sprint_stale_review_matches():
    tracker = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": ["Sprint5-TC-021"],
                "feature": ["Manage Alerts and Notifications"],
                "module": ["Settings"],
                "status": ["Pass"],
            }
        )
    )
    review = pd.DataFrame(
        [
            {
                "Include": True,
                "Original filename": "Sprint2-TC-021_EVD-01.jpg",
                "Detected number": 21,
                "Evidence Test Case ID": "Sprint2-TC-021",
                "Matched workbook Test Case ID": "Sprint5-TC-021",
                "Match type": "Sprint + number",
            }
        ]
    )

    zip_bytes = build_structured_evidence_folder_zip(
        review,
        tracker,
        [FakeUpload("Sprint2-TC-021_EVD-01.jpg")],
        metadata={"country": "UG", "device": "Harmony", "sprint": "Sprint 5"},
        generated_at=datetime(2026, 5, 11, 10, 30, 0),
    )

    with ZipFile(BytesIO(zip_bytes)) as archive:
        names = set(archive.namelist())

    assert not any(name.endswith(".docx") for name in names)
    assert not any("WP-2" in name or "Sprint2" in name for name in names)


def test_structured_export_places_number_only_bw_evidence_by_evidence_id():
    tracker = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": ["TC_DR_Pay Credit Card Bill_007"],
                "feature": ["Pay Credit Card Bill"],
                "module": ["Credit Card"],
                "status": ["Pass"],
                "legacy_evidence_id": ["Sprint3-TC-095"],
            }
        )
    )
    review = pd.DataFrame(
        [
            {
                "Include": True,
                "Original filename": "095.jpg",
                "Detected number": 95,
                "Evidence Test Case ID": "Sprint3-TC-095",
                "Matched workbook Test Case ID": "TC_DR_Pay Credit Card Bill_007",
                "Match type": "Sprint + number",
            }
        ]
    )

    zip_bytes = build_structured_evidence_folder_zip(
        review,
        tracker,
        [FakeUpload("095.jpg")],
        metadata={"country": "BW", "device": "Harmony", "sprint": "Sprint 3"},
        generated_at=datetime(2026, 5, 11, 11, 0, 0),
    )

    with ZipFile(BytesIO(zip_bytes)) as archive:
        document_path = (
            "generated_20260511_110000/Digital Revive Mobile UAT/BW/Harmony/WP-3/"
            "Pay Credit Card Bill.docx"
        )
        assert document_path in archive.namelist()
        document = Document(BytesIO(archive.read(document_path)))
        text = _doc_text(document)
        table_text = _table_text(document)

    assert "EVD-95 - Sprint3-TC-095 - Pass" in text
    assert "095.jpg" in text
    assert "Test Case ID\nSprint3-TC-095" in table_text
    assert "Country\nBW" in table_text
