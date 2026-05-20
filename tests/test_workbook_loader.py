import pandas as pd

from uatflow.column_mapping import apply_column_mapping, infer_column_mapping
from uatflow.normalizer import normalize_tracker
from uatflow.workbook_loader import clean_raw_dataframe


def test_two_row_grouped_header_reconstructs_tester_columns():
    raw = pd.DataFrame(
        [
            ["Sprint", "Module", "Scenario", "Tester A", "", "", "Tester B", "", ""],
            ["", "", "", "Status", "Evidence", "Remarks", "Status", "Evidence", "Remarks"],
            ["Sprint 5", "Settings", "Update details", "Pass", "EVD-001", "Verified", "No Run", "", ""],
        ]
    )

    cleaned = clean_raw_dataframe(raw)

    assert list(cleaned.columns)[:9] == [
        "Sprint",
        "Module",
        "Scenario",
        "Tester A Status",
        "Tester A Evidence",
        "Tester A Remarks",
        "Tester B Status",
        "Tester B Evidence",
        "Tester B Remarks",
    ]

    mapped = apply_column_mapping(cleaned, infer_column_mapping(list(cleaned.columns)))
    normalized = normalize_tracker(mapped, tester_name="Tester A")

    assert normalized.loc[0, "_selected_tester_status"] == "Pass"
    assert bool(normalized.loc[0, "_has_workbook_evidence"]) is True
    assert bool(normalized.loc[0, "_has_evidence"]) is False
    assert bool(normalized.loc[0, "_missing_evidence"]) is False
    assert normalized.loc[0, "_excel_row_number"] == 3
