from io import BytesIO
from zipfile import ZipFile

import pandas as pd
import pytest

from uatflow.config import MAIN_NAVIGATION
from uatflow.evidence_pack import (
    build_evidence_pack_review,
    build_renamed_evidence_zip,
    clean_evidence_filename_part,
    extract_evidence_number,
    format_sprint_test_case_id,
    make_unique_filenames,
)
from uatflow.normalizer import normalize_tracker


class FakeUpload:
    def __init__(self, name: str, content: bytes = b"file-content"):
        self.name = name
        self._content = content

    def getvalue(self) -> bytes:
        return self._content


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("evidence 9.jpg", 9),
        ("evidence 12(1).jpg", 12),
        ("Evidence_09.png", 9),
        ("EVD-09.jpg", 9),
        ("evd_009.png", 9),
        ("9.jpg", 9),
        ("009.png", 9),
        ("126(1).jpg", 126),
        ("IMG_009.jpg", 9),
        ("screenshot_42.png", 42),
        ("095_EVD-01.jpg", 95),
        ("Sprint5-TC-042.png", 42),
        ("Sprint2_TC_009.jpg", 9),
        ("TC-009.png", 9),
        ("TC_009.png", 9),
        ("TC009.png", 9),
    ],
)
def test_extracts_evidence_number(filename, expected):
    assert extract_evidence_number(filename) == expected


def test_formats_sprint_test_case_id():
    assert format_sprint_test_case_id(2, 9) == "Sprint2-TC-009"
    assert format_sprint_test_case_id("5", 42) == "Sprint5-TC-042"


def test_cleans_and_deduplicates_evidence_filenames():
    cleaned = clean_evidence_filename_part("Portfolio / Summary: Search? with a very long feature name" * 3)

    assert "/" not in cleaned
    assert ":" not in cleaned
    assert len(cleaned) <= 54
    assert make_unique_filenames(["Sprint2-TC-009_Pass_Deposits.jpg", "Sprint2-TC-009_Pass_Deposits.jpg"]) == [
        "Sprint2-TC-009_Pass_Deposits.jpg",
        "Sprint2-TC-009_Pass_Deposits_01.jpg",
    ]


def test_builds_evidence_pack_review_from_sprint_number():
    tracker = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": ["Sprint2-TC-009"],
                "feature": ["Deposits"],
                "module": ["Credit Card"],
                "status": ["Pass"],
            }
        ),
        tester_name="Tester A",
    )

    review = build_evidence_pack_review([FakeUpload("evidence 9.jpg")], tracker, selected_sprint="Sprint 2")

    assert review.loc[0, "Detected number"] == 9
    assert review.loc[0, "Suggested Test Case ID"] == "Sprint2-TC-009"
    assert review.loc[0, "Evidence Test Case ID"] == "Sprint2-TC-009"
    assert review.loc[0, "Workbook Test Case ID"] == "Sprint2-TC-009"
    assert review.loc[0, "Matched User Story"] == "Deposits"
    assert review.loc[0, "Match type"] == "Sprint + number"
    assert review.loc[0, "Match status"] == "Matched"
    assert review.loc[0, "Match confidence"] == "High"
    assert "Sprint-style evidence ID matched workbook row" in review.loc[0, "Match reason"]
    assert bool(review.loc[0, "Include"]) is True
    assert review.loc[0, "Suggested clean filename"].startswith("Sprint2-TC-009-Pass-Deposits")


def test_evidence_pack_review_can_match_assigned_scope_when_dashboard_filters_exclude_case():
    assigned_scope = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": ["Sprint2-TC-009", "Sprint2-TC-010"],
                "feature": ["Deposits", "Transfers"],
                "module": ["Credit Card", "Credit Card"],
                "status": ["Pass", "Pass"],
            }
        ),
        tester_name="Tester A",
    )
    filtered_scope = assigned_scope[assigned_scope["feature"] == "Transfers"].copy()

    filtered_review = build_evidence_pack_review([FakeUpload("Sprint2-TC-009_EVD-01.jpg")], filtered_scope, selected_sprint="Sprint 2")
    assigned_review = build_evidence_pack_review([FakeUpload("Sprint2-TC-009_EVD-01.jpg")], assigned_scope, selected_sprint="Sprint 2")

    assert filtered_review.loc[0, "Match status"] == "Unmatched"
    assert assigned_review.loc[0, "Match status"] == "Matched"
    assert assigned_review.loc[0, "Workbook Test Case ID"] == "Sprint2-TC-009"


def test_sprint_prefixed_evidence_does_not_cross_match_selected_sprint():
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

    review = build_evidence_pack_review([FakeUpload("Sprint2-TC-021_EVD-01.jpg")], tracker, selected_sprint="Sprint 5")

    assert review.loc[0, "Suggested Test Case ID"] == "Sprint5-TC-021"
    assert review.loc[0, "Evidence Test Case ID"] == "Sprint2-TC-021"
    assert review.loc[0, "Matched workbook Test Case ID"] == ""
    assert review.loc[0, "Match type"] == "Sprint mismatch"
    assert review.loc[0, "Match status"] == "Unmatched"
    assert bool(review.loc[0, "Include"]) is False


def test_number_only_bw_evidence_uses_selected_sprint_context_for_renaming():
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

    review = build_evidence_pack_review(
        [FakeUpload("095.jpg"), FakeUpload("095_EVD-01.jpg"), FakeUpload("095(1).jpg"), FakeUpload("Evidence 095(1).jpg")],
        tracker,
        selected_sprint="Sprint 3",
    )

    assert review.loc[0, "Detected number"] == 95
    assert review.loc[0, "Suggested Test Case ID"] == "Sprint3-TC-095"
    assert review.loc[0, "Evidence Test Case ID"] == "Sprint3-TC-095"
    assert review.loc[0, "Matched workbook Test Case ID"] == "TC_DR_Pay Credit Card Bill_007"
    assert review.loc[0, "Match type"] == "Sprint + number"
    assert review.loc[0, "Match status"] == "Matched"
    assert bool(review.loc[0, "Include"]) is True
    assert review.loc[0, "Suggested clean filename"].startswith("Sprint3-TC-095-Pass-Pay-Credit-Card-Bill")
    assert review.loc[1, "Detected number"] == 95
    assert review.loc[1, "Match type"] == "Sprint + number"
    assert review.loc[1, "Match status"] == "Matched"
    assert bool(review.loc[1, "Include"]) is True
    assert review.loc[2, "Detected number"] == 95
    assert review.loc[2, "Suggested Test Case ID"] == "Sprint3-TC-095"
    assert review.loc[2, "Match type"] == "Sprint + number"
    assert review.loc[2, "Match status"] == "Matched"
    assert bool(review.loc[2, "Include"]) is True
    assert review.loc[3, "Detected number"] == 95
    assert review.loc[3, "Suggested Test Case ID"] == "Sprint3-TC-095"
    assert review.loc[3, "Match type"] == "Sprint + number"
    assert review.loc[3, "Match status"] == "Matched"
    assert bool(review.loc[3, "Include"]) is True


@pytest.mark.parametrize(
    ("filename", "match_type", "match_status", "include"),
    [
        ("Sprint5-TC-050.png", "Sprint + number", "Matched", True),
        ("Sprint 5_TC_050.png", "Sprint + number", "Matched", True),
        ("TC_050.png", "Exact ID", "Matched", True),
        ("050.png", "Sprint + number", "Matched", True),
        ("050(1).png", "Sprint + number", "Matched", True),
        ("050_EVD-01.png", "Sprint + number", "Matched", True),
        ("EVD-050.png", "Evidence ref", "Needs Review", False),
        ("Deposit summary.docx", "Unmatched", "Unmatched", False),
        ("Search no result found.png", "Unmatched", "Unmatched", False),
        ("Privacy Mode masking.png", "Unmatched", "Unmatched", False),
    ],
)
def test_evidence_match_types(filename, match_type, match_status, include):
    tracker = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": ["Sprint5-TC-050"],
                "feature": ["Deposits"],
                "module": ["Credit Card"],
                "status": ["Pass"],
            }
        )
    )

    review = build_evidence_pack_review([FakeUpload(filename)], tracker, selected_sprint="Sprint 5")

    assert review.loc[0, "Match type"] == match_type
    assert review.loc[0, "Match status"] == match_status
    assert bool(review.loc[0, "Include"]) is include


def test_builds_renamed_evidence_zip():
    upload = FakeUpload("evidence 9.jpg", b"image-bytes")
    review = pd.DataFrame(
        [
            {
                "Include": True,
                "Original filename": "evidence 9.jpg",
                "Suggested clean filename": "Sprint2-TC-009_Pass_Deposits.jpg",
                "Matched workbook Test Case ID": "Sprint2-TC-009",
                "Match status": "Matched",
            }
        ]
    )

    zip_bytes = build_renamed_evidence_zip([upload], review)

    with ZipFile(BytesIO(zip_bytes)) as archive:
        assert "Renamed_Evidence/Sprint2-TC-009_Pass_Deposits.jpg" in archive.namelist()
        assert archive.read("Renamed_Evidence/Sprint2-TC-009_Pass_Deposits.jpg") == b"image-bytes"


def test_zip_can_include_unmatched_files_even_when_not_selected():
    upload = FakeUpload("loose evidence.png", b"image-bytes")
    review = pd.DataFrame(
        [
            {
                "Include": False,
                "Original filename": "loose evidence.png",
                "Suggested clean filename": "",
                "Matched workbook Test Case ID": "",
                "Match status": "Unmatched",
            }
        ]
    )

    zip_bytes = build_renamed_evidence_zip([upload], review, include_unmatched=True)

    with ZipFile(BytesIO(zip_bytes)) as archive:
        assert "Renamed_Evidence/Unmatched/loose_evidence.png" in archive.namelist()
        assert archive.read("Renamed_Evidence/Unmatched/loose_evidence.png") == b"image-bytes"


def test_normal_navigation_has_three_pages():
    assert MAIN_NAVIGATION == ["Dashboard", "My Test Cases", "Evidence Pack"]
