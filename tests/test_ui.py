import pandas as pd

from uatflow.ui import (
    apply_chart_filter,
    apply_quick_case_filter,
    build_feature_bar_chart,
    build_module_bar_chart,
    build_sprint_bar_chart,
    daily_execution_trend_dataframe,
    empty_state_html,
    extract_plotly_selection,
    feature_count_dataframe,
    get_clean_case_display_df,
    has_meaningful_tracker_data,
    has_tracker_identifiers,
    kpi_card_html,
    kpi_grid_html,
    progress_card_html,
    sprint_count_dataframe,
    build_status_pie_chart,
)


def test_extracts_plotly_selection_from_customdata():
    event = {"selection": {"points": [{"customdata": ["Fail"], "x": "Fail"}]}}

    assert extract_plotly_selection(event, "_selected_tester_status") == "Fail"


def test_apply_chart_filter_filters_selected_field():
    df = pd.DataFrame({"module": ["Settings", "Login"], "_selected_tester_status": ["Pass", "Fail"]})

    filtered = apply_chart_filter(df, {"field": "module", "value": "Settings", "label": "Module"})

    assert len(filtered) == 1
    assert filtered.iloc[0]["module"] == "Settings"


def test_clean_case_display_hides_internal_helper_columns():
    df = pd.DataFrame(
        {
            "_row_number": [2],
            "_normalized_tc_id": ["TC_001"],
            "_selected_tester_status": ["Pass"],
            "_missing_evidence": [False],
            "module": ["Settings"],
            "scenario": ["Update details"],
        }
    )

    display = get_clean_case_display_df(df, debug=False)

    assert "_missing_evidence" not in display.columns
    assert "_selected_tester_status" not in display.columns
    assert "Status" in display.columns
    assert display.loc[0, "Status"] == "Pass"


def test_clean_case_display_debug_exposes_internal_helper_columns():
    df = pd.DataFrame(
        {
            "_row_number": [2],
            "_normalized_tc_id": ["TC_001"],
            "_selected_tester_status": ["Pass"],
            "_missing_evidence": [False],
            "module": ["Settings"],
        }
    )

    display = get_clean_case_display_df(df, debug=True)

    assert "_selected_tester_status" in display.columns
    assert "_missing_evidence" in display.columns


def test_quick_filter_no_run():
    df = pd.DataFrame({"_selected_tester_status": ["No Run", "Pass"], "scenario": ["A", "B"]})

    filtered = apply_quick_case_filter(df, "No Run")

    assert len(filtered) == 1
    assert filtered.iloc[0]["scenario"] == "A"


def test_html_card_helpers_return_valid_markup():
    card_markup = kpi_card_html("Pass", 3, "Done", "#16a34a")
    progress_markup = progress_card_html("Execution", 75, "3 of 4", "#2563eb")
    empty_markup = empty_state_html("No records", "Nothing to show")

    assert '<div class="uat-kpi-card"' in card_markup
    assert '<div class="uat-progress-card"' in progress_markup
    assert '<div class="uat-empty-state">' in empty_markup
    assert "Done" not in card_markup
    assert '<div class="uat-progress-metric">3 of 4</div>' in progress_markup
    assert "uat-kpi-helper" not in card_markup
    assert "uat-kpi-helper" not in progress_markup
    assert "\n    <" not in card_markup
    assert "\n    <" not in progress_markup
    assert "\n    <" not in empty_markup


def test_large_kpi_grid_uses_balanced_dashboard_layout():
    cards = [(f"Metric {index}", index, "", "#64748b") for index in range(10)]

    markup = kpi_grid_html(cards)

    assert "uat-kpi-grid-dashboard" in markup


def test_small_kpi_grid_uses_compact_layout():
    cards = [(f"Metric {index}", index, "", "#64748b") for index in range(3)]

    markup = kpi_grid_html(cards)

    assert "uat-kpi-grid-compact" in markup


def test_sprint_chart_treats_sprint_as_category():
    df = pd.DataFrame({"sprint": [3, 3, 3]})

    data = sprint_count_dataframe(df)
    fig = build_sprint_bar_chart(df)

    assert data.loc[0, "Label"] == "Sprint 3"
    assert list(fig.data[0].x) == ["Sprint 3"]
    assert fig.layout.xaxis.type == "category"


def test_status_pie_chart_uses_status_counts():
    fig = build_status_pie_chart({"Pass": 3, "Fail": 1, "No Run": 0})

    assert fig.data[0].type == "pie"
    assert fig.data[0].hole == 0
    assert list(fig.data[0].labels) == ["Pass", "Fail"]
    assert list(fig.data[0].values) == [3, 1]
    assert list(fig.data[0].customdata) == ["Pass", "Fail"]


def test_daily_execution_trend_uses_unambiguous_date_labels():
    df = pd.DataFrame(
        {
            "_execution_day": [pd.Timestamp("2026-05-07").date(), pd.Timestamp("2026-05-08").date()],
            "_selected_tester_status": ["Pass", "Fail"],
        }
    )

    data = daily_execution_trend_dataframe(df)

    assert data["Label"].tolist() == ["7 May 2026", "8 May 2026"]
    assert data["filter_value"].tolist() == ["2026-05-07", "2026-05-08"]


def test_chart_theme_uses_readable_axis_and_legend_colors():
    fig = build_module_bar_chart(pd.DataFrame({"module": ["Credit Card", "Credit Card"]}))

    assert fig.layout.font.color == "#f8fafc"
    assert fig.layout.legend.font.color == "#f8fafc"
    assert fig.layout.xaxis.tickfont.color == "#cbd5e1"
    assert fig.layout.yaxis.gridcolor == "rgba(203, 213, 225, 0.18)"
    assert fig.data[0].marker.color == "#0f766e"
    assert fig.data[0].opacity == 0.88
    assert fig.data[0].textfont.color == "#f8fafc"


def test_user_story_chart_groups_by_feature_not_module():
    df = pd.DataFrame(
        {
            "module": ["Cards", "Cards"],
            "feature": ["Apply card", "Activate card"],
        }
    )

    data = feature_count_dataframe(df)
    fig = build_feature_bar_chart(df)

    assert set(data["Label"]) == {"Apply card", "Activate card"}
    assert set(fig.data[0].x) == {"Apply card", "Activate card"}


def test_non_tracker_sheet_is_not_meaningful_execution_data():
    df = pd.DataFrame(
        {
            "defect_reference": ["BUG-001"],
            "description": ["Display issue"],
            "_selected_tester_status": ["Unknown"],
            "_normalized_status": ["Unknown"],
        }
    )

    assert has_tracker_identifiers(df) is False
    assert has_meaningful_tracker_data(df) is False


def test_tracker_with_test_case_ids_is_meaningful_even_if_status_unknown():
    df = pd.DataFrame({"test_case_id": ["Sprint2-TC-009"], "_selected_tester_status": ["Unknown"]})

    assert has_tracker_identifiers(df) is True
    assert has_meaningful_tracker_data(df) is True


def test_tracker_with_execution_status_is_meaningful_without_identifier():
    df = pd.DataFrame({"scenario": ["Validate login"], "_selected_tester_status": ["Pass"]})

    assert has_tracker_identifiers(df) is False
    assert has_meaningful_tracker_data(df) is True


def test_generic_extracted_id_does_not_make_unknown_sheet_meaningful():
    df = pd.DataFrame({"_normalized_tc_id": ["TC_DR", "TC_DR"], "_selected_tester_status": ["Unknown", "Unknown"]})

    assert has_tracker_identifiers(df) is False
    assert has_meaningful_tracker_data(df) is False
