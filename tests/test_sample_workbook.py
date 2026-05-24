from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook

from uatflow.column_mapping import apply_column_mapping, infer_column_mapping
from uatflow.metrics import calculate_summary_metrics
from uatflow.normalizer import (
    apply_channel_context,
    detect_available_channels,
    filter_assigned_cases,
    normalize_tracker,
    suggest_channel_for_tester,
)
from uatflow.ui import daily_execution_trend_dataframe, feature_count_dataframe
from uatflow.workbook_loader import get_candidate_sheets, load_workbook_sheets_with_diagnostics


def test_professional_sample_workbook_loads_sprint_tabs():
    workbook_path = Path("sample_data/sample_uat_tracker.xlsx")

    with workbook_path.open("rb") as handle:
        sheets, _diagnostics = load_workbook_sheets_with_diagnostics(handle)

    assert "Overview" not in sheets
    assert {"UG-Test Cases_Sprint_1", "UG-Test Cases_Sprint_2", "UG-Test Cases_Sprint_3"}.issubset(sheets)
    ranked_sprints = get_candidate_sheets(sheets)[:3]
    assert ranked_sprints[0] == "UG-Test Cases_Sprint_3"
    assert set(ranked_sprints) == {"UG-Test Cases_Sprint_1", "UG-Test Cases_Sprint_2", "UG-Test Cases_Sprint_3"}


def test_professional_sample_workbook_has_no_excel_table_parts():
    workbook_path = Path("sample_data/uatflow_professional_sprint_1_to_3_tracker.xlsx")

    workbook = load_workbook(workbook_path)
    assert "Overview" not in workbook.sheetnames
    assert all(not worksheet.tables for worksheet in workbook.worksheets)
    assert all(worksheet.auto_filter.ref != "A1:A1" for worksheet in workbook.worksheets)

    with ZipFile(workbook_path) as archive:
        assert not any(name.startswith("xl/tables/") for name in archive.namelist())


def test_professional_sample_workbook_supports_thando_android_scope():
    workbook_path = Path("sample_data/sample_uat_tracker.xlsx")

    with workbook_path.open("rb") as handle:
        sheets, _diagnostics = load_workbook_sheets_with_diagnostics(handle)

    raw_df = sheets["UG-Test Cases_Sprint_3"]
    mapped = apply_column_mapping(raw_df, infer_column_mapping(list(raw_df.columns)))
    normalized = normalize_tracker(mapped, tester_name="Thando")

    assert "Android" in detect_available_channels(normalized)
    assert suggest_channel_for_tester(normalized, "Thando") == "Android"

    channel_df = apply_channel_context(normalized, "Thando", "Android")
    assigned = filter_assigned_cases(channel_df, "Thando")
    metrics = calculate_summary_metrics(assigned)

    assert len(assigned) > 0
    assert metrics["My assigned cases"] == len(assigned)
    assert metrics["Pass"] + metrics["Fail"] + metrics["No Run"] > 0


def test_professional_sample_workbook_has_uneven_demo_charts():
    workbook_path = Path("sample_data/sample_uat_tracker.xlsx")

    with workbook_path.open("rb") as handle:
        sheets, _diagnostics = load_workbook_sheets_with_diagnostics(handle)

    raw_df = sheets["UG-Test Cases_Sprint_3"]
    mapped = apply_column_mapping(raw_df, infer_column_mapping(list(raw_df.columns)))
    normalized = normalize_tracker(mapped, tester_name="Thando")
    assigned = filter_assigned_cases(apply_channel_context(normalized, "Thando", "Android"), "Thando")

    feature_counts = feature_count_dataframe(assigned)["Cases"].tolist()
    trend_counts = daily_execution_trend_dataframe(assigned).groupby("Label")["Cases"].sum().tolist()

    assert max(feature_counts) > 1
    assert max(trend_counts) > 1
    assert len(set(trend_counts)) > 1
