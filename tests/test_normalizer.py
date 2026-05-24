import pandas as pd
import pytest

from uatflow.column_mapping import apply_column_mapping, infer_column_mapping
from uatflow.normalizer import (
    add_date_helper_columns,
    apply_channel_context,
    apply_date_filter,
    apply_report_date_filter,
    detect_date_columns,
    detect_tester_field_columns,
    extract_test_case_id,
    filter_assigned_cases,
    parse_mixed_date,
    parse_date_series,
    normalize_status,
    normalize_tracker,
    prepare_current_view,
    resolve_channel_fields,
)


@pytest.mark.parametrize(
    ("raw_status", "expected"),
    [
        ("PASS", "Pass"),
        ("Passed", "Pass"),
        ("Failed", "Fail"),
        ("FAIL", "Fail"),
        ("Block", "Blocked"),
        ("blocked", "Blocked"),
        ("norun", "No Run"),
        ("not run", "No Run"),
        ("not executed", "No Run"),
        ("N/A", "Not Applicable"),
        ("NA", "Not Applicable"),
        ("Not Applicable", "Not Applicable"),
        ("defer", "Deferred"),
        ("deferred", "Deferred"),
    ],
)
def test_normalizes_status_values(raw_status, expected):
    assert normalize_status(raw_status) == expected


@pytest.mark.parametrize(
    ("raw_id", "expected"),
    [
        ("Sprint 5_TC_064", "TC_064"),
        ("Sprint5-TC-064", "TC_064"),
        ("TC_064", "TC_064"),
    ],
)
def test_extracts_test_case_ids(raw_id, expected):
    assert extract_test_case_id(raw_id) == expected


def test_handles_blank_values():
    assert normalize_status("") == "Unknown"
    assert extract_test_case_id("") is None
    assert extract_test_case_id(None) is None


def test_tester_specific_status_overrides_generic_status():
    raw = pd.DataFrame(
        {
            "Test Case ID": ["TC_001"],
            "Status": ["No Run"],
            "Thando": ["Pass"],
            "Evidence Reference": ["proof.png"],
        }
    )
    mapped = apply_column_mapping(raw, infer_column_mapping(list(raw.columns)))

    normalized = normalize_tracker(mapped, tester_name="Thando")

    assert normalized.loc[0, "_selected_tester_status"] == "Pass"


def test_tester_specific_blank_falls_back_to_generic_status():
    raw = pd.DataFrame(
        {
            "Test Case ID": ["TC_001"],
            "Status": ["Fail"],
            "Thando": [""],
            "Evidence Reference": [""],
        }
    )
    mapped = apply_column_mapping(raw, infer_column_mapping(list(raw.columns)))

    normalized = normalize_tracker(mapped, tester_name="Thando")

    assert normalized.loc[0, "_selected_tester_status"] == "Fail"


def test_tester_specific_blank_status_stays_unknown_when_generic_blank():
    raw = pd.DataFrame(
        {
            "Test Case ID": ["TC_001"],
            "Status": [""],
            "Thando Status": [""],
        }
    )
    mapped = apply_column_mapping(raw, infer_column_mapping(list(raw.columns)))

    normalized = normalize_tracker(mapped, tester_name="Thando")

    assert normalized.loc[0, "_selected_tester_status"] == "Unknown"


def test_assignee_group_detects_nearby_status_column_for_tester():
    df = pd.DataFrame(
        {
            "Harmony Assignee": ["Thando", "Sandeep"],
            "Harmony Status": ["Fail", "Pass"],
            "Harmony Comments": ["Issue observed", "Verified"],
        }
    )

    fields = detect_tester_field_columns(df, "Thando")
    normalized = normalize_tracker(df, tester_name="Thando")

    assert fields["status"] == "Harmony Status"
    assert fields["remarks"] == "Harmony Comments"
    assert normalized.loc[0, "_selected_tester_status"] == "Fail"
    assert normalized["_is_assigned_to_selected_tester"].tolist() == [True, False]


def test_missing_evidence_only_applies_to_evidence_required_statuses():
    df = pd.DataFrame(
        {
            "status": ["Pass", "Fail", "Blocked", "No Run", "Not Applicable", "Deferred"],
            "evidence_reference": ["", "", "", "", "", ""],
        }
    )

    normalized = normalize_tracker(df, tester_name="Thando")

    assert normalized["_missing_evidence"].tolist() == [False, False, False, False, False, False]
    assert normalized["_evidence_state"].tolist() == [
        "Evidence not checked yet",
        "Evidence not checked yet",
        "Evidence not checked yet",
        "Not Required",
        "Not Required",
        "Not Required",
    ]


def test_tester_not_present_does_not_fall_back_to_all_rows():
    df = pd.DataFrame(
        {
            "Assignee": ["Sandeep", "Priya"],
            "Status": ["Pass", "Fail"],
            "Test Case ID": ["TC_001", "TC_002"],
        }
    )
    mapped = apply_column_mapping(df, infer_column_mapping(list(df.columns)))
    normalized = normalize_tracker(mapped, tester_name="Thando")

    assigned = filter_assigned_cases(normalized, "Thando")

    assert assigned.empty
    assert normalized["_is_assigned_to_selected_tester"].tolist() == [False, False]


def test_raw_values_are_preserved_after_mapping_and_normalization():
    raw = pd.DataFrame(
        {
            "Test Case ID": ["TC_001"],
            "Status": ["No Run"],
            "Thando": ["Pass"],
            "Evidence Reference": ["proof.png"],
        }
    )
    mapped = apply_column_mapping(raw, infer_column_mapping(list(raw.columns)))

    normalized = normalize_tracker(mapped, tester_name="Thando")

    assert "Status" in normalized.columns
    assert "Thando" in normalized.columns
    assert normalized.loc[0, "Status"] == "No Run"
    assert normalized.loc[0, "Thando"] == "Pass"


def test_display_test_case_id_keeps_meaningful_workbook_value():
    df = pd.DataFrame(
        {
            "ID": ["Sprint3-TC-001"],
            "test_case_id": ["TC_DR_Apply for credit card_001"],
            "status": ["Pass"],
        }
    )

    normalized = normalize_tracker(df, tester_name="Thando")

    assert normalized.loc[0, "_normalized_tc_id"] == "TC_001"
    assert normalized.loc[0, "_display_tc_id"] == "TC_DR_Apply for credit card_001"


def test_detects_and_parses_execution_dates():
    df = pd.DataFrame({"Execution Date": ["07/05/2026", "08/05/2026"], "status": ["Pass", "Fail"]})

    detected = detect_date_columns(df)
    normalized = add_date_helper_columns(df, detected["execution_date"])

    assert detected["execution_date"] == "Execution Date"
    assert str(normalized.loc[0, "_execution_day"]) == "2026-05-07"
    assert normalized.loc[0, "_execution_month"] == "2026-05"


def test_ambiguous_numeric_execution_dates_use_day_first_standard():
    df = pd.DataFrame({"Execution Date": ["5/7/2026", "5/8/2026"], "status": ["Pass", "Fail"]})

    normalized = add_date_helper_columns(df, "Execution Date")

    assert normalized["_execution_day"].astype(str).tolist() == ["2026-07-05", "2026-08-05"]
    assert normalized["_execution_month"].tolist() == ["2026-07", "2026-08"]


def test_applies_date_filter():
    df = pd.DataFrame(
        {
            "Execution Date": ["06/05/2026", "07/05/2026", "08/05/2026"],
            "status": ["Pass", "Fail", "Blocked"],
        }
    )

    filtered = apply_date_filter(df, "Execution Date", "2026-05-07", "2026-05-07")

    assert len(filtered) == 1
    assert filtered.iloc[0]["status"] == "Fail"


def test_applies_inclusive_two_day_date_filter():
    df = pd.DataFrame(
        {
            "Execution Date": ["06/05/2026", "07/05/2026", "08/05/2026", "09/05/2026"],
            "status": ["No Run", "Pass", "Fail", "Blocked"],
        }
    )

    filtered = apply_date_filter(df, "Execution Date", "2026-05-07", "2026-05-08")

    assert filtered["status"].tolist() == ["Pass", "Fail"]
    assert filtered["_execution_day"].astype(str).tolist() == ["2026-05-07", "2026-05-08"]


@pytest.mark.parametrize(
    "raw_value",
    ["2026/04/20", "20/04/2026", "2026-04-20", "20 Apr 2026", "Apr 20 2026", "20-Apr-2026"],
)
def test_parse_mixed_date_common_formats(raw_value):
    assert str(parse_mixed_date(raw_value).date()) == "2026-04-20"


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("12/05/2026", "2026-05-12"),
        ("05/12/2026", "2026-12-05"),
        ("2026/12/05", "2026-05-12"),
        ("2026/04/20", "2026-04-20"),
        ("2026-05-12", "2026-05-12"),
        ("5/12/26", "2026-12-05"),
    ],
)
def test_numeric_dates_use_day_month_order_when_ambiguous(raw_value, expected):
    assert str(parse_mixed_date(raw_value).date()) == expected


@pytest.mark.parametrize("raw_value", ["05/13/2026", "2026/13/31", "2026-13-05"])
def test_numeric_dates_reject_invalid_month_position(raw_value):
    assert pd.isna(parse_mixed_date(raw_value))


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("22/04//2026", "2026-04-22"),
        ("24/042026", "2026-04-24"),
        ("7/5/20226", "2026-05-07"),
    ],
)
def test_parse_mixed_date_real_tracker_typos(raw_value, expected):
    assert str(parse_mixed_date(raw_value).date()) == expected


def test_parse_mixed_date_excel_serial():
    assert str(parse_mixed_date(46132).date()) == "2026-04-20"


def test_parse_date_series_handles_mixed_valid_and_invalid_values():
    parsed = parse_date_series(pd.Series(["2026/04/20", "not a date", 46132]))

    assert parsed.notna().tolist() == [True, False, True]


def test_parse_date_series_empty_stays_datetimelike():
    parsed = parse_date_series(pd.Series([], dtype=object))

    assert str(parsed.dtype).startswith("datetime64")
    assert parsed.dt.date.tolist() == []


def test_add_date_helper_columns_handles_empty_selected_date_column():
    df = pd.DataFrame({"Execution Date": pd.Series([], dtype=object), "status": pd.Series([], dtype=object)})

    normalized = add_date_helper_columns(df, "Execution Date")

    assert normalized.empty
    assert "_execution_day" in normalized.columns
    assert str(normalized["_execution_date"].dtype).startswith("datetime64")


def test_apply_report_date_filter():
    df = pd.DataFrame({"Execution Date": ["2026/04/20", "2026/04/21"], "status": ["Pass", "Fail"]})

    filtered = apply_report_date_filter(df, "2026-04-20", "Execution Date")

    assert len(filtered) == 1
    assert filtered.iloc[0]["status"] == "Pass"


def test_harmony_channel_prefers_harmony_execution_date():
    df = normalize_tracker(
        pd.DataFrame(
            {
                "Harmony Assignee": ["Thando"],
                "Harmony Status": ["Pass"],
                "Harmony Execution Date": ["29/04/2026"],
                "Android Execution Date": ["23/04/2026"],
            }
        ),
        tester_name="Thando",
    )

    channel_df = apply_channel_context(df, tester_name="Thando", channel="Harmony")
    fields = resolve_channel_fields(channel_df, "Harmony", "Thando")

    assert fields["execution_date"] == "Harmony Execution Date"
    assert str(channel_df.loc[0, "_execution_day"]) == "2026-04-29"


def test_prepare_current_view_applies_manual_date_when_quick_range_is_all_dates():
    df = normalize_tracker(
        pd.DataFrame(
            {
                "Assignee": ["Thando", "Thando"],
                "Status": ["Pass", "Fail"],
                "Execution Date": ["17/04/2026", "20/04/2026"],
                "Test Case ID": ["TC_001", "TC_002"],
            }
        ),
        tester_name="Thando",
    )

    scope_df, filtered_df = prepare_current_view(
        df,
        tester_name="Thando",
        channel="Generic",
        date_column="Execution Date",
        start_date="2026-04-20",
        end_date="2026-04-20",
    )

    assert len(scope_df) == 2
    assert filtered_df["_display_tc_id"].tolist() == ["TC_002"]
