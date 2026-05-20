import pandas as pd

from uatflow.metrics import (
    calculate_progress_metrics,
    calculate_status_counts,
    calculate_summary_metrics,
    find_failed_without_defects,
    find_missing_evidence,
)
from uatflow.evidence import apply_evidence_matches, match_evidence_files
from uatflow.normalizer import normalize_tracker


def test_calculates_correct_status_counts():
    df = normalize_tracker(pd.DataFrame({"status": ["Pass", "Fail", "Blocked", "No Run", "Pass"]}))

    counts = calculate_status_counts(df)

    assert counts["Pass"] == 2
    assert counts["Fail"] == 1
    assert counts["Blocked"] == 1
    assert counts["No Run"] == 1


def test_workbook_evidence_reference_is_not_missing_evidence_truth():
    df = normalize_tracker(
        pd.DataFrame(
            {
                "status": ["Pass", "Fail", "Blocked", "No Run"],
                "evidence_reference": ["", "", "blocked.png", ""],
            }
        )
    )

    missing = find_missing_evidence(df)

    assert missing.empty
    assert df["_evidence_state"].tolist() == [
        "Evidence not checked yet",
        "Evidence not checked yet",
        "Evidence not checked yet",
        "Not Required",
    ]


def test_missing_evidence_uses_uploaded_file_matches_only():
    df = normalize_tracker(
        pd.DataFrame(
            {
                "test_case_id": ["Sprint5-TC-001", "Sprint5-TC-002"],
                "status": ["Pass", "Fail"],
                "evidence_reference": ["workbook-proof.png", "workbook-proof-2.png"],
            }
        )
    )
    audit = match_evidence_files(["Sprint5-TC-001.png"], df)
    updated = apply_evidence_matches(df, audit, evidence_checked=True)

    missing = find_missing_evidence(updated)

    assert missing["_display_tc_id"].tolist() == ["Sprint5-TC-002"]


def test_finds_failed_rows_without_defect_reference():
    df = normalize_tracker(
        pd.DataFrame(
            {
                "status": ["Fail", "Fail", "Pass"],
                "defect_reference": ["", "DEF-1", ""],
            }
        )
    )

    failed_without_defects = find_failed_without_defects(df)

    assert len(failed_without_defects) == 1
    assert failed_without_defects.iloc[0]["_selected_tester_status"] == "Fail"


def test_metrics_do_not_crash_when_optional_columns_are_missing():
    df = pd.DataFrame({"Unexpected Column": ["value"]})

    summary = calculate_summary_metrics(df)

    assert summary["Total cases"] == 1
    assert summary["Unknown"] == 1


def test_calculates_progress_metrics():
    df = normalize_tracker(
        pd.DataFrame(
            {
                "status": ["Pass", "Fail", "Blocked", "No Run"],
                "evidence_reference": ["proof.png", "", "blocked.png", ""],
            }
        )
    )

    progress = calculate_progress_metrics(df)

    assert progress["executed"] == 3
    assert progress["assigned_cases"] == 4
    assert progress["execution_progress_pct"] == 75.0
    assert progress["evidence_required"] == 3
    assert progress["evidence_ready"] == 0
    assert progress["evidence_readiness_pct"] == 0.0
