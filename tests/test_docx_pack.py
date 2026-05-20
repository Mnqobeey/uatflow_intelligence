from io import BytesIO

import pandas as pd
from docx import Document

from uatflow.docx_pack import build_evidence_pack_docx


def test_builds_evidence_pack_docx_with_required_fields():
    items = pd.DataFrame(
        [
            {
                "Include": True,
                "Detected number": 9,
                "Suggested Test Case ID": "Sprint2-TC-009",
                "Matched workbook Test Case ID": "Sprint2-TC-009",
                "User Story / Feature": "Deposits",
                "Epic": "Credit Card",
                "Status": "Pass",
                "Original filename": "evidence 9.jpg",
                "Suggested clean filename": "Sprint2-TC-009_Pass_Deposits.jpg",
            }
        ]
    )

    docx_bytes = build_evidence_pack_docx(
        items,
        files=[],
        metadata={"tester_name": "Tester A", "country": "NA", "device": "Mobile", "scope": "Sprint 2"},
    )
    document = Document(BytesIO(docx_bytes))
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)

    assert "Evidence Pack Summary" in text
    assert "EVD-09 - Sprint2-TC-009 - Pass" in text
    assert "Epic:" in text
    assert "Test Case ID:" in text
    assert "User Details:" in text
    assert "Device:" in text


def test_builds_evidence_pack_docx_with_included_unmatched_nan_number():
    items = pd.DataFrame(
        [
            {
                "Include": True,
                "Detected number": float("nan"),
                "Suggested Test Case ID": "",
                "Matched workbook Test Case ID": "",
                "User Story / Feature": "",
                "Epic": "",
                "Status": "",
                "Original filename": "unmatched.png",
                "Suggested clean filename": "unmatched.png",
            }
        ]
    )

    docx_bytes = build_evidence_pack_docx(items, files=[])
    document = Document(BytesIO(docx_bytes))
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)

    assert "EVD - - - -" in text
    assert "Evidence filename:" in text
