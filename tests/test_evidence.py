import pandas as pd

from uatflow.evidence import (
    apply_evidence_matches,
    extract_tc_id_from_filename,
    match_evidence_files,
    safe_filename,
)
from uatflow.metrics import calculate_progress_metrics, find_missing_evidence
from uatflow.normalizer import normalize_tracker


def test_extracts_tc_id_from_evidence_filename():
    assert extract_tc_id_from_filename("Sprint5_TC_064_pass.png") == "TC_064"


def test_extracts_tc_id_from_common_sprint_filename_patterns():
    assert extract_tc_id_from_filename("Sprint5-TC-001_Change-Language-screen-opened.jpg") == "TC_001"
    assert extract_tc_id_from_filename("Sprint5_TC_001_pass.png") == "TC_001"
    assert extract_tc_id_from_filename("Sprint 5 TC 001 evidence.pdf") == "TC_001"
    assert extract_tc_id_from_filename("TC001.txt") == "TC_001"
    assert extract_tc_id_from_filename("TC_001.png") == "TC_001"
    assert extract_tc_id_from_filename("TC-001.png") == "TC_001"


def test_matches_evidence_file_to_tracker_test_case():
    df = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": ["Sprint 5_TC_064"],
                "module": ["Settings"],
                "status": ["Pass"],
                "evidence_reference": [""],
            }
        ),
        tester_name="Tester A",
    )

    audit = match_evidence_files(["Sprint5_TC_064_pass.png"], df, tester_name="Tester A")

    assert audit.loc[0, "match_status"] == "Matched"
    assert audit.loc[0, "match_type"] == "Sprint + number"
    assert audit.loc[0, "matched_workbook_test_case_id"] == "Sprint 5_TC_064"


def test_matches_numbered_evidence_file_to_unique_tracker_case():
    df = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": ["Sprint 5_TC_009"],
                "module": ["Settings"],
                "status": ["Pass"],
                "evidence_reference": [""],
            }
        ),
        tester_name="Tester A",
    )

    audit = match_evidence_files(["evidence 9.jpg"], df, tester_name="Tester A")

    assert audit.loc[0, "match_status"] == "Matched"
    assert audit.loc[0, "match_type"] == "Sprint + number"
    assert audit.loc[0, "matched_workbook_test_case_id"] == "Sprint 5_TC_009"


def test_uploaded_evidence_matches_update_evidence_metrics():
    df = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": ["Sprint 5_TC_064"],
                "module": ["Settings"],
                "status": ["Pass"],
                "evidence_reference": [""],
            }
        ),
        tester_name="Tester A",
    )
    audit = match_evidence_files(["Sprint5_TC_064_pass.png"], df, tester_name="Tester A")

    updated = apply_evidence_matches(df, audit)
    progress = calculate_progress_metrics(updated)

    assert bool(updated.loc[0, "_has_evidence"]) is True
    assert bool(updated.loc[0, "_missing_evidence"]) is False
    assert updated.loc[0, "_uploaded_evidence_reference"] == "Sprint5_TC_064_pass.png"
    assert updated.loc[0, "_evidence_state"] == "Evidence Found"
    assert find_missing_evidence(updated).empty
    assert progress["evidence_ready"] == 1
    assert progress["evidence_readiness_pct"] == 100.0


def test_numbered_evidence_copy_suffix_is_additional_evidence_for_same_case():
    df = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": ["Sprint 5_TC_009"],
                "module": ["Settings"],
                "status": ["Pass"],
                "evidence_reference": [""],
            }
        ),
        tester_name="Tester A",
    )
    audit = match_evidence_files(["evidence 9.jpg", "evidence 9(1).jpg"], df, tester_name="Tester A")

    updated = apply_evidence_matches(df, audit, evidence_checked=True)
    progress = calculate_progress_metrics(updated)

    assert audit["match_status"].tolist() == ["Matched", "Matched"]
    assert audit["matched_workbook_test_case_id"].tolist() == ["Sprint 5_TC_009", "Sprint 5_TC_009"]
    assert updated.loc[0, "_evidence_state"] == "Evidence Found"
    assert bool(updated.loc[0, "_needs_evidence_review"]) is False
    assert bool(updated.loc[0, "_has_evidence"]) is True
    assert bool(updated.loc[0, "_missing_evidence"]) is False
    assert updated.loc[0, "_uploaded_evidence_reference"] == "evidence 9.jpg, evidence 9(1).jpg"
    assert find_missing_evidence(updated).empty
    assert progress["evidence_ready"] == 1


def test_generates_safe_filenames():
    assert safe_filename("Settings / Privacy Mode: TC 064!") == "Settings_Privacy_Mode_TC_064"
