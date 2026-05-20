from __future__ import annotations

from datetime import date
from io import BytesIO
import re

import pandas as pd
import streamlit as st

from uatflow.column_mapping import apply_column_mapping, infer_column_mapping
from uatflow.config import (
    CANONICAL_STATUSES,
    EVIDENCE_EXTENSIONS,
    FRONTEND_DATE_FORMAT,
    MAIN_NAVIGATION,
    STREAMLIT_DATE_INPUT_FORMAT,
)
from uatflow.docx_pack import build_evidence_pack_docx
from uatflow.evidence import apply_evidence_matches, match_evidence_files
from uatflow.evidence_pack import (
    build_evidence_pack_review,
    build_renamed_evidence_zip,
    infer_sprint_number,
    refresh_evidence_pack_review,
)
from uatflow.metrics import (
    calculate_status_counts,
    calculate_summary_metrics,
    find_blocked_without_remarks,
)
from uatflow.normalizer import (
    GENERIC_CHANNEL,
    add_date_helper_columns,
    apply_channel_context,
    detect_available_channels,
    detect_date_columns,
    detect_tester_field_columns,
    filter_assigned_cases,
    normalize_tracker,
    prepare_current_view,
    resolve_channel_fields,
    suggest_channel_for_tester,
)
from uatflow.structured_evidence_docs import (
    DOCUMENT_MODE_EVIDENCE_BACKED,
    DOCUMENT_MODE_INCLUDE_EMPTY,
    build_structured_evidence_folder_zip,
)
from uatflow.ui import (
    apply_chart_filter,
    apply_quick_case_filter,
    apply_table_search,
    build_daily_execution_trend,
    build_blocked_by_feature_chart,
    build_failed_by_feature_chart,
    build_feature_bar_chart,
    build_status_bar,
    build_status_pie_chart,
    case_table_column_config,
    clear_chart_filter,
    daily_execution_trend_dataframe,
    extract_plotly_selection,
    blocked_feature_dataframe,
    failed_feature_dataframe,
    feature_count_dataframe,
    get_active_chart_filter,
    get_clean_case_display_df,
    has_chart_data,
    has_meaningful_tracker_data,
    has_tracker_identifiers,
    inject_premium_css,
    plotly_chart_config,
    render_empty_state,
    render_export_card,
    render_filter_chip,
    render_info_banner,
    render_kpi_cards,
    render_kpi_grid,
    render_page_header,
    render_sidebar_section,
    set_chart_filter,
    status_count_dataframe,
)
from uatflow.utils import clean_text
from uatflow.workbook_loader import get_candidate_sheets, load_workbook_sheets_with_diagnostics


def _running_under_streamlit() -> bool:
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
    except Exception:
        return False
    return get_script_run_ctx(suppress_warning=True) is not None


if not _running_under_streamlit():
    raise SystemExit("Run this app with `streamlit run app.py`.")


st.set_page_config(page_title="uatflow", layout="wide", initial_sidebar_state="expanded")
inject_premium_css()


def _filter_options(df: pd.DataFrame, column: str) -> list[str]:
    if df.empty or column not in df.columns:
        return ["All"]
    values = sorted({clean_text(value) for value in df[column].tolist() if clean_text(value)})
    return ["All"] + values


def _filter_by_value(df: pd.DataFrame, column: str, selected: str) -> pd.DataFrame:
    if selected == "All" or column not in df.columns:
        return df
    return df[df[column].apply(lambda value: clean_text(value) == selected)].copy()


def _option_index(options: list[str], selected: object, default: int = 0) -> int:
    value = clean_text(selected)
    return options.index(value) if value in options else default


def _infer_country_code(*values: object) -> str:
    for value in values:
        text = clean_text(value)
        if not text:
            continue
        match = re.search(r"(?:^|[^A-Za-z])([A-Z]{2})(?:[-_ ]|$)", text.upper())
        if match:
            return match.group(1)
    return "NA"


def _sprint_label(sprint_number: int | None, selected_sheet: str) -> str:
    if sprint_number is not None:
        return f"Sprint {sprint_number}"
    return clean_text(selected_sheet) or "Unknown"


def _apply_sidebar_filters(
    df: pd.DataFrame,
    sprint_filter: str,
    module_filter: str,
    user_story_filter: str,
    status_filter: str,
) -> pd.DataFrame:
    filtered = _filter_by_value(df, "sprint", sprint_filter)
    filtered = _filter_by_value(filtered, "module", module_filter)
    filtered = _filter_by_value(filtered, "feature", user_story_filter)
    if status_filter != "All" and "_selected_tester_status" in filtered.columns:
        filtered = filtered[filtered["_selected_tester_status"] == status_filter].copy()
    return filtered


def _case_option(row: pd.Series) -> str:
    tc_id = clean_text(row.get("_normalized_tc_id")) or clean_text(row.get("test_case_id")) or f"Row {row.name}"
    scenario = clean_text(row.get("scenario"))
    status = clean_text(row.get("_selected_tester_status"))
    parts = [tc_id]
    if status:
        parts.append(status)
    if scenario:
        parts.append(scenario[:90])
    return " | ".join(parts)


def _persist_uploaded_workbook(uploaded_file) -> None:
    """Store uploaded workbook bytes outside transient widget state."""
    if uploaded_file is None:
        return
    st.session_state["active_workbook_name"] = uploaded_file.name
    st.session_state["active_workbook_bytes"] = uploaded_file.getvalue()


def _as_upload_list(files: object) -> list[object]:
    if files is None:
        return []
    if isinstance(files, list):
        return files
    if isinstance(files, tuple):
        return list(files)
    return [files]


def _dedupe_uploads(*groups: object) -> list[object]:
    uploads: list[object] = []
    seen: set[tuple[str, object]] = set()
    for group in groups:
        for upload in _as_upload_list(group):
            name = getattr(upload, "name", str(upload))
            size = getattr(upload, "size", None)
            key = (name, size)
            if key in seen:
                continue
            seen.add(key)
            uploads.append(upload)
    return uploads


def _active_workbook_file():
    workbook_bytes = st.session_state.get("active_workbook_bytes")
    workbook_name = st.session_state.get("active_workbook_name")
    if not workbook_bytes or not workbook_name:
        return None
    workbook = BytesIO(workbook_bytes)
    workbook.name = workbook_name
    return workbook


def _rank_candidate_sheets_for_tester(sheets: dict[str, pd.DataFrame], tester_name: str) -> list[str]:
    base_candidates = get_candidate_sheets(sheets)
    scored: list[tuple[int, int, str]] = []

    for base_position, sheet_name in enumerate(base_candidates):
        df = sheets[sheet_name]
        score = len(base_candidates) - base_position
        try:
            mapping = infer_column_mapping(list(df.columns))
            mapped = apply_column_mapping(df, mapping)
            normalized = normalize_tracker(mapped, tester_name=tester_name)
            assigned = filter_assigned_cases(normalized, tester_name)
            fields = detect_tester_field_columns(normalized, tester_name)
            counts = calculate_status_counts(assigned)
            active_statuses = [
                status
                for status, count in counts.items()
                if count > 0 and status != "Unknown"
            ]
            executed_like = counts.get("Pass", 0) + counts.get("Fail", 0) + counts.get("Blocked", 0)

            if fields.get("status"):
                score += 250
            if "module" in mapped.columns:
                score += 30
            if "test_case_id" in mapped.columns:
                score += 30
            score += len(active_statuses) * 35
            score += min(executed_like, 120)
            if len(active_statuses) == 1 and counts.get("No Run", 0) == len(assigned) and len(assigned) > 0:
                score -= 140
        except Exception:
            score -= 100

        scored.append((score, -base_position, sheet_name))

    scored.sort(reverse=True)
    return [sheet_name for _score, _position, sheet_name in scored]


def _preferred_date_column(date_columns: dict[str, str]) -> str | None:
    for key in ["execution_date", "planned_date", "updated_date"]:
        if key in date_columns:
            return str(date_columns[key])
    if date_columns:
        return str(next(iter(date_columns.values())))
    return None


def _date_bounds(df: pd.DataFrame) -> tuple[date | None, date | None]:
    if df.empty or "_execution_date" not in df.columns or df["_execution_date"].isna().all():
        return None, None
    return df["_execution_date"].min().date(), df["_execution_date"].max().date()


def _coerce_date(value: object) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed.date()


def _date_filter_default(stored_value: object, fallback: date, min_date: date | None, max_date: date | None) -> date:
    selected = _coerce_date(stored_value)
    if selected is None:
        return fallback
    if min_date and selected < min_date:
        return fallback
    if max_date and selected > max_date:
        return fallback
    return selected


def _safe_date_range(
    stored_start: object,
    stored_end: object,
    fallback_start: date,
    fallback_end: date,
    min_date: date | None,
    max_date: date | None,
) -> tuple[date, date]:
    start = _date_filter_default(stored_start, fallback_start, min_date, max_date)
    end = _date_filter_default(stored_end, fallback_end, min_date, max_date)
    if start > end:
        return fallback_start, fallback_end
    return start, end


def _source_label(value: object) -> str:
    return clean_text(value) or "-"


def _render_trust_diagnostics(df: pd.DataFrame) -> None:
    sources = getattr(df, "attrs", {}).get("field_sources", {})
    if not isinstance(sources, dict) or not sources:
        return

    st.sidebar.caption(
        "Sources: "
        f"Assignment={_source_label(sources.get('assignment'))}; "
        f"Status={_source_label(sources.get('status'))}; "
        f"Date={_source_label(sources.get('date'))}"
    )
    st.sidebar.caption(
        "Fields: "
        f"Remarks={_source_label(sources.get('remarks'))}; "
        f"Evidence={_source_label(sources.get('evidence'))}; "
        f"Defect={_source_label(sources.get('defect'))}"
    )
    if clean_text(getattr(df, "attrs", {}).get("selected_channel")) == GENERIC_CHANNEL:
        warning = clean_text(getattr(df, "attrs", {}).get("channel_warning"))
        if warning:
            st.sidebar.caption(warning)


def _frontend_date_label(value: date) -> str:
    return value.strftime(FRONTEND_DATE_FORMAT).lstrip("0")


def _date_scope_label(start_date: date | None, end_date: date | None, quick_range: str, has_dates: bool) -> str:
    if not has_dates:
        return "Date filters disabled"
    if start_date and end_date and start_date == end_date:
        return _frontend_date_label(start_date)
    if start_date and end_date:
        return f"{_frontend_date_label(start_date)} to {_frontend_date_label(end_date)}"
    return "All detected dates"


def _widget_scope_key(*parts: object) -> str:
    raw = "|".join(clean_text(part) for part in parts)
    cleaned = "".join(char if char.isalnum() else "-" for char in raw).strip("-")
    return cleaned[:100] or "default"


def _reset_state_for_tracker_sheet(workbook_name: str, selected_sheet: str) -> None:
    signature = f"{clean_text(workbook_name)}|{clean_text(selected_sheet)}"
    previous_signature = st.session_state.get("tracker_sheet_signature")
    if previous_signature and previous_signature != signature:
        prefixes = (
            "sidebar-evidence-upload-",
            "evidence-pack-page-uploader-",
            "evidence-pack-review-editor",
            "date-range-form-",
            "date-range-input-",
            "date-start-committed-",
            "date-end-committed-",
            "channel-filter-",
            "module-filter-",
            "user-story-filter-",
            "status-filter-",
        )
        exact_keys = {
            "evidence_pack_review_df",
            "evidence_pack_signature",
            "evidence_pack_country",
            "evidence_pack_device",
            "evidence_pack_build_number",
            "structured_evidence_export_scope",
            "structured_evidence_document_mode",
        }
        for key in list(st.session_state.keys()):
            key_text = str(key)
            if key_text in exact_keys or key_text.startswith(prefixes):
                del st.session_state[key]
        clear_chart_filter()
    st.session_state["tracker_sheet_signature"] = signature


def _render_selectable_chart(
    fig,
    data: pd.DataFrame,
    title: str,
    empty_message: str,
    key: str,
    field: str,
    label: str,
    icon: str | None = None,
) -> None:
    st.markdown(f'<div class="uat-chart-heading">{clean_text(title)}</div>', unsafe_allow_html=True)
    if not has_chart_data(data):
        render_empty_state(title, empty_message, icon or "-")
        return

    try:
        selection_event = st.plotly_chart(
            fig,
            use_container_width=True,
            on_select="rerun",
            selection_mode="points",
            key=key,
            config=plotly_chart_config(debug_mode),
        )
    except TypeError:
        st.plotly_chart(fig, use_container_width=True, key=key, config=plotly_chart_config(debug_mode))
        return

    selected_value = extract_plotly_selection(selection_event, field)
    if not selected_value:
        return

    active_filter = get_active_chart_filter()
    if active_filter and active_filter.get("field") == field and active_filter.get("value") == selected_value:
        return
    set_chart_filter(field, selected_value, label)
    st.rerun()


def _render_case_table(df: pd.DataFrame, debug: bool = False) -> None:
    display_df = get_clean_case_display_df(df, debug=debug)
    if display_df.empty:
        render_empty_state("No records", "No records match the active filters.", "i")
    else:
        st.dataframe(
            display_df,
            use_container_width=True,
            hide_index=True,
            column_config=case_table_column_config() if not debug else None,
        )


def _evidence_status_style(value: object) -> str:
    status = clean_text(value)
    if status == "Matched":
        return "background-color: #dcfce7; color: #166534; font-weight: 700;"
    if status == "Unmatched":
        return "background-color: #fee2e2; color: #991b1b; font-weight: 700;"
    return ""


render_sidebar_section("Brand")
st.sidebar.title("uatflow")

render_sidebar_section("Workbook")
sidebar_workbook = st.sidebar.file_uploader(
    "Upload workbook",
    type=["xlsx"],
    label_visibility="collapsed",
    key="sidebar-workbook-upload",
)
if sidebar_workbook is not None:
    _persist_uploaded_workbook(sidebar_workbook)
uploaded_workbook = _active_workbook_file()
if uploaded_workbook is not None:
    st.sidebar.caption(f"Active: {uploaded_workbook.name}")

if uploaded_workbook is None:
    render_page_header("Dashboard")
    render_empty_state(
        "No workbook uploaded yet.",
        "Upload a .xlsx UAT tracker using the panel below or the sidebar to start.",
        "i",
    )
    uploaded_workbook = st.file_uploader(
        "Upload UAT workbook",
        type=["xlsx"],
        key="main-workbook-upload",
    )
    if uploaded_workbook is None:
        st.stop()
    _persist_uploaded_workbook(uploaded_workbook)
    st.rerun()

if not uploaded_workbook.name.lower().endswith(".xlsx"):
    st.error("Unsupported file type. Please upload a `.xlsx` workbook.")
    st.stop()

debug_mode = False

try:
    sheets, _ = load_workbook_sheets_with_diagnostics(uploaded_workbook)
    if not sheets or all(df.empty for df in sheets.values()):
        st.warning("The uploaded workbook appears to be empty.")
        st.stop()

    workbook_scope_key = _widget_scope_key(uploaded_workbook.name)
    render_sidebar_section("Scope")
    with st.sidebar.form(key=f"scope-filter-form-{workbook_scope_key}"):
        pending_tester_name = st.text_input(
            "Tester name",
            value=clean_text(st.session_state.get("scope_filter_tester", "Tester A")) or "Tester A",
        )
        candidate_sheets = _rank_candidate_sheets_for_tester(sheets, pending_tester_name)
        pending_selected_sheet = st.selectbox(
            "Tracker sheet",
            candidate_sheets,
            index=_option_index(candidate_sheets, st.session_state.get("scope_filter_sheet")),
        )

        pending_raw_df = sheets[pending_selected_sheet]
        pending_mapping = infer_column_mapping(list(pending_raw_df.columns))
        pending_mapped_df = apply_column_mapping(pending_raw_df, pending_mapping)
        pending_normalized_df = normalize_tracker(pending_mapped_df, tester_name=pending_tester_name)

        st.markdown('<div class="uat-sidebar-section">FILTERS</div>', unsafe_allow_html=True)
        pending_channels = detect_available_channels(pending_normalized_df)
        pending_channel_default = st.session_state.get("scope_filter_channel")
        if clean_text(pending_channel_default) not in pending_channels:
            pending_channel_default = suggest_channel_for_tester(pending_normalized_df, pending_tester_name)
        pending_channel_filter = st.selectbox(
            "Channel / Platform",
            pending_channels,
            index=_option_index(pending_channels, pending_channel_default),
        )
        pending_channel_df = apply_channel_context(pending_normalized_df, pending_tester_name, pending_channel_filter)
        pending_assigned_df = filter_assigned_cases(pending_channel_df, pending_tester_name)

        pending_module_options = _filter_options(pending_assigned_df, "module")
        pending_module_filter = st.selectbox(
            "Epic",
            pending_module_options,
            index=_option_index(pending_module_options, st.session_state.get("scope_filter_module")),
        )
        pending_story_base_df = _filter_by_value(pending_assigned_df, "module", pending_module_filter)
        pending_user_story_options = _filter_options(pending_story_base_df, "feature")
        pending_user_story_filter = st.selectbox(
            "User Story",
            pending_user_story_options,
            index=_option_index(pending_user_story_options, st.session_state.get("scope_filter_user_story")),
        )
        pending_status_options = ["All"] + CANONICAL_STATUSES
        pending_status_filter = st.selectbox(
            "Status",
            pending_status_options,
            index=_option_index(pending_status_options, st.session_state.get("scope_filter_status")),
        )

        pending_channel_fields = resolve_channel_fields(pending_channel_df, pending_channel_filter, pending_tester_name)
        if pending_channel_filter == GENERIC_CHANNEL:
            pending_date_columns = detect_date_columns(pending_assigned_df)
        else:
            pending_date_columns = {}
        if pending_channel_fields.get("execution_date"):
            pending_date_columns["execution_date"] = str(pending_channel_fields["execution_date"])
        pending_selected_date_column = _preferred_date_column(pending_date_columns) if pending_date_columns else None
        pending_start_date: date | None = None
        pending_end_date: date | None = None
        if pending_selected_date_column:
            pending_date_prepared_df = add_date_helper_columns(pending_assigned_df, pending_selected_date_column)
            min_date, max_date = _date_bounds(pending_date_prepared_df)
            fallback_start = min_date or date.today()
            fallback_end = max_date or fallback_start
            previous_sheet = clean_text(st.session_state.get("scope_filter_sheet"))
            if previous_sheet and previous_sheet != clean_text(pending_selected_sheet):
                default_start = fallback_start
                default_end = fallback_end
            else:
                default_start, default_end = _safe_date_range(
                    st.session_state.get("scope_filter_start_date"),
                    st.session_state.get("scope_filter_end_date"),
                    fallback_start,
                    fallback_end,
                    min_date,
                    max_date,
                )
            pending_date_range = st.date_input(
                "Date range",
                value=(default_start, default_end),
                format=STREAMLIT_DATE_INPUT_FORMAT,
                key=(
                    "date-range-input-"
                    f"{_widget_scope_key(uploaded_workbook.name, pending_selected_sheet, pending_selected_date_column, min_date, max_date)}"
                ),
            )
            if isinstance(pending_date_range, tuple):
                pending_start_date = pending_date_range[0] if len(pending_date_range) >= 1 else None
                pending_end_date = pending_date_range[1] if len(pending_date_range) >= 2 else pending_start_date
            else:
                pending_start_date = pending_date_range
                pending_end_date = pending_date_range
        else:
            st.caption("Date filters disabled")

        apply_scope_filters = st.form_submit_button("Apply filters", use_container_width=True)

    if apply_scope_filters:
        if pending_start_date and pending_end_date and pending_start_date > pending_end_date:
            st.sidebar.error("Start date must be on or before end date.")
        else:
            st.session_state["scope_filter_tester"] = pending_tester_name
            st.session_state["scope_filter_sheet"] = pending_selected_sheet
            st.session_state["scope_filter_channel"] = pending_channel_filter
            st.session_state["scope_filter_module"] = pending_module_filter
            st.session_state["scope_filter_user_story"] = pending_user_story_filter
            st.session_state["scope_filter_status"] = pending_status_filter
            st.session_state["scope_filter_start_date"] = pending_start_date
            st.session_state["scope_filter_end_date"] = pending_end_date
            clear_chart_filter()
            st.rerun()

    tester_name = clean_text(st.session_state.get("scope_filter_tester", pending_tester_name)) or "Tester A"
    selected_sheet = clean_text(st.session_state.get("scope_filter_sheet", pending_selected_sheet)) or pending_selected_sheet
    if selected_sheet not in sheets:
        selected_sheet = pending_selected_sheet
    _reset_state_for_tracker_sheet(uploaded_workbook.name, selected_sheet)
    sheet_scope_key = _widget_scope_key(uploaded_workbook.name, selected_sheet)

    raw_df = sheets[selected_sheet]
    if raw_df.empty:
        st.warning("The selected sheet does not contain usable tracker rows.")
        st.stop()

    raw_columns = list(raw_df.columns)
    mapping = infer_column_mapping(raw_columns)
    mapped_df = apply_column_mapping(raw_df, mapping)
    normalized_df = normalize_tracker(mapped_df, tester_name=tester_name)

except Exception as exc:  # pragma: no cover - UI guardrail
    st.error("I could not read this workbook. Please confirm it is a valid `.xlsx` tracker.")
    st.stop()

available_channels = detect_available_channels(normalized_df)
suggested_channel = suggest_channel_for_tester(normalized_df, tester_name)
channel_filter = clean_text(st.session_state.get("scope_filter_channel")) or suggested_channel
if channel_filter not in available_channels:
    channel_filter = suggested_channel if suggested_channel in available_channels else available_channels[0]
channel_df = apply_channel_context(normalized_df, tester_name, channel_filter)
assignment_warning = clean_text(channel_df.attrs.get("tester_assignment_warning"))
assigned_df = filter_assigned_cases(channel_df, tester_name)
if assigned_df.empty:
    render_info_banner(assignment_warning or f"No rows found for tester: {tester_name}.")

sprint_filter = "All"
module_options = _filter_options(assigned_df, "module")
module_filter = clean_text(st.session_state.get("scope_filter_module", "All"))
if module_filter not in module_options:
    module_filter = "All"
story_base_df = _filter_by_value(assigned_df, "module", module_filter)
user_story_options = _filter_options(story_base_df, "feature")
user_story_filter = clean_text(st.session_state.get("scope_filter_user_story", "All"))
if user_story_filter not in user_story_options:
    user_story_filter = "All"
status_filter = clean_text(st.session_state.get("scope_filter_status", "All"))
if status_filter not in ["All"] + CANONICAL_STATUSES:
    status_filter = "All"

channel_fields = resolve_channel_fields(channel_df, channel_filter, tester_name)
if channel_filter == GENERIC_CHANNEL:
    date_columns = detect_date_columns(assigned_df)
else:
    date_columns = {}
if channel_fields.get("execution_date"):
    date_columns["execution_date"] = str(channel_fields["execution_date"])
selected_date_column: str | None = None
quick_range = "All dates"
start_date: date | None = None
end_date: date | None = None
date_scope = "Date filters disabled"

if date_columns:
    selected_date_column = _preferred_date_column(date_columns)
    date_prepared_df = add_date_helper_columns(assigned_df, selected_date_column)
    min_date, max_date = _date_bounds(date_prepared_df)
    fallback_start = min_date or date.today()
    fallback_end = max_date or fallback_start
    start_date, end_date = _safe_date_range(
        st.session_state.get("scope_filter_start_date"),
        st.session_state.get("scope_filter_end_date"),
        fallback_start,
        fallback_end,
        min_date,
        max_date,
    )
    date_scope = _date_scope_label(start_date, end_date, quick_range, True)

active_chart_filter = get_active_chart_filter()
scope_df, filtered_df = prepare_current_view(
    normalized_df,
    tester_name=tester_name,
    channel=channel_filter,
    sprint_filter=sprint_filter,
    module_filter=module_filter,
    user_story_filter=user_story_filter,
    status_filter=status_filter,
    date_column=selected_date_column,
    start_date=start_date,
    end_date=end_date,
    chart_filter=active_chart_filter,
)
has_execution_data = has_meaningful_tracker_data(filtered_df)
evidence_pack_match_df = assigned_df.copy()
has_evidence_pack_data = has_tracker_identifiers(evidence_pack_match_df)

_render_trust_diagnostics(channel_df)

render_sidebar_section("Evidence")
evidence_files = st.sidebar.file_uploader(
    "Upload evidence files",
    type=EVIDENCE_EXTENSIONS,
    accept_multiple_files=True,
    label_visibility="collapsed",
    key=f"sidebar-evidence-upload-{sheet_scope_key}",
)
page_evidence_upload_key = f"evidence-pack-page-uploader-{sheet_scope_key}"
evidence_pack_state_files = st.session_state.get(page_evidence_upload_key)
available_evidence_files = _dedupe_uploads(evidence_files, evidence_pack_state_files)
if available_evidence_files:
    st.sidebar.caption(f"{len(available_evidence_files)} evidence file(s) available")

evidence_audit_df = match_evidence_files(available_evidence_files, filtered_df, tester_name=tester_name)
evidence_pack_audit_df = match_evidence_files(available_evidence_files, evidence_pack_match_df, tester_name=tester_name)
filtered_df = apply_evidence_matches(filtered_df, evidence_audit_df, evidence_checked=bool(available_evidence_files))
blocked_without_remarks_df = find_blocked_without_remarks(filtered_df)
summary_metrics = calculate_summary_metrics(filtered_df)

if (
    has_evidence_pack_data
    and available_evidence_files
    and not evidence_pack_audit_df.empty
    and int((evidence_pack_audit_df["match_status"] == "Matched").sum()) == 0
):
    render_info_banner(
        "Evidence uploaded, but none matched the selected sheet, tester, and channel scope. Check filename test case IDs."
    )

current_page = st.radio(
    "Navigation",
    MAIN_NAVIGATION,
    horizontal=True,
    label_visibility="collapsed",
    key="main-navigation",
)

if current_page == "Dashboard":
    render_page_header("Dashboard")
    if active_chart_filter:
        render_filter_chip(active_chart_filter.get("label", "Filter"), active_chart_filter.get("value", ""))
        if st.button("Clear chart filter", key="clear-chart-filter", type="secondary"):
            clear_chart_filter()
            st.rerun()

    if filtered_df.empty:
        message = "No records match the current filters."
        if active_chart_filter:
            message = "No records match the active chart filter and sidebar filters. Clear the chart filter to see the wider scope."
        render_empty_state("No records match the current filters.", message, "i")
        if active_chart_filter and st.button("Clear chart filter", key="clear-empty-dashboard-filter", type="secondary"):
            clear_chart_filter()
            st.rerun()
    elif not has_execution_data:
        render_empty_state(
            "No UAT execution data detected for this sheet.",
            "The selected sheet does not contain recognizable test cases or execution statuses. Select a UAT tracker sheet to view dashboard metrics.",
            "i",
        )
    else:
        render_kpi_cards(summary_metrics)

        status_counts = calculate_status_counts(filtered_df)
        status_data = status_count_dataframe(status_counts)
        feature_data = feature_count_dataframe(filtered_df)
        trend_data = daily_execution_trend_dataframe(filtered_df)
        failed_feature_data = failed_feature_dataframe(filtered_df)
        blocked_feature_data = blocked_feature_dataframe(filtered_df)

        status_pie_col, status_bar_col, story_col = st.columns(3)
        with status_pie_col:
            _render_selectable_chart(
                build_status_pie_chart(status_counts),
                status_data,
                "Status Split",
                "No status records in the current scope.",
                "status-pie-chart",
                "_selected_tester_status",
                "Status",
            )
        with status_bar_col:
            _render_selectable_chart(
                build_status_bar(status_counts),
                status_data,
                "Test Cases by Status",
                "No status records in the current scope.",
                "status-bar-chart",
                "_selected_tester_status",
                "Status",
            )
        with story_col:
            _render_selectable_chart(
                build_feature_bar_chart(filtered_df),
                feature_data,
                "Test Cases by User Story",
                "No user story data available in the current scope.",
                "feature-bar-chart",
                "feature",
                "User Story",
            )

        _render_selectable_chart(
            build_daily_execution_trend(filtered_df),
            trend_data,
            "Daily Execution Trend",
            "No execution dates available in the current scope.",
            "daily-execution-trend",
            "_execution_day",
            "Execution Date",
        )

        failed_col, blocked_col = st.columns(2)
        with failed_col:
            _render_selectable_chart(
                build_failed_by_feature_chart(filtered_df),
                failed_feature_data,
                "Failed Test Cases by User Story",
                "No failed cases in the current scope.",
                "failed-feature-chart",
                "feature",
                "User Story",
                "!",
            )
        with blocked_col:
            _render_selectable_chart(
                build_blocked_by_feature_chart(filtered_df),
                blocked_feature_data,
                "Blocked Test Cases by User Story",
                "No blocked cases in the current scope.",
                "blocked-feature-chart",
                "feature",
                "User Story",
                "!",
            )

        st.markdown('<div class="uat-panel-title">Urgent Attention</div>', unsafe_allow_html=True)
        urgent_tabs = st.tabs(
            [
                f"Blocked Without Remarks ({len(blocked_without_remarks_df)})",
                f"No Run ({summary_metrics.get('No Run', 0)})",
            ]
        )
        with urgent_tabs[0]:
            if blocked_without_remarks_df.empty:
                render_empty_state(
                    "No blocked cases without remarks.",
                    "No blocked cases without remarks in the current scope.",
                    "i",
                )
            else:
                _render_case_table(blocked_without_remarks_df, debug=debug_mode)
        with urgent_tabs[1]:
            if "_selected_tester_status" in filtered_df.columns:
                no_run_df = filtered_df[filtered_df["_selected_tester_status"] == "No Run"].copy()
            else:
                no_run_df = pd.DataFrame()
            if no_run_df.empty:
                render_empty_state("No No Run cases.", "No No Run cases in the current scope.", "i")
            else:
                _render_case_table(no_run_df, debug=debug_mode)

        with st.expander("View filtered test cases", expanded=False):
            search_col, quick_col = st.columns([2, 1])
            with search_col:
                search_text = st.text_input(
                    "Search cases",
                    value="",
                    placeholder="Search",
                    key="dashboard-case-search",
                )
            with quick_col:
                quick_case_filter = st.selectbox(
                    "Quick filter",
                    [
                        "All cases",
                        "Blocked without remarks",
                        "No Run",
                        "Executed only",
                    ],
                    key="dashboard-case-quick-filter",
                )
            visible_df = apply_quick_case_filter(apply_table_search(filtered_df, search_text), quick_case_filter)
            _render_case_table(visible_df, debug=debug_mode)

if current_page == "My Test Cases":
    render_page_header("My Test Cases")
    if filtered_df.empty:
        render_empty_state("No records match the current filters.", "Adjust the sidebar filters to view assigned cases.", "i")
    else:
        search_col, quick_col = st.columns([2, 1])
        with search_col:
            my_search_text = st.text_input(
                "Search cases",
                value="",
                placeholder="Search",
                key="my-cases-search",
            )
        with quick_col:
            my_quick_case_filter = st.selectbox(
                "Quick filter",
                [
                    "All cases",
                    "Blocked without remarks",
                    "No Run",
                    "Executed only",
                ],
                key="my-cases-quick-filter",
            )
        my_visible_df = apply_quick_case_filter(apply_table_search(filtered_df, my_search_text), my_quick_case_filter)
        _render_case_table(my_visible_df, debug=debug_mode)

if current_page == "Evidence Pack":
    render_page_header("Evidence Pack")
    if not has_evidence_pack_data:
        render_empty_state(
            "Evidence matching is unavailable for this sheet.",
            "The selected sheet does not contain recognizable test case IDs. Select a UAT tracker sheet before building an evidence pack.",
            "i",
        )
    else:
        sprint_context = selected_sheet
        sprint_number = infer_sprint_number(evidence_pack_match_df, sprint_context, selected_sheet)
        inferred_country = _infer_country_code(uploaded_workbook.name, selected_sheet)
        country_default = clean_text(st.session_state.get("evidence_pack_country")) or inferred_country

        scope_card_items = [
            ("Sprint", _sprint_label(sprint_number, selected_sheet), "Current tracker sheet", "#3b82f6"),
            ("Country", country_default, "Evidence folder metadata", "#16a34a"),
            ("Channel", channel_filter, "Active filter scope", "#64748b"),
            ("Tester", tester_name, "Assigned user scope", "#4f7ea8"),
        ]
        render_kpi_grid(scope_card_items)

        meta_col_1, meta_col_2, meta_col_3 = st.columns(3)
        with meta_col_1:
            evidence_country = st.text_input("Country", value=country_default, key="evidence_pack_country")
        with meta_col_2:
            evidence_device = st.text_input("Device / Channel", value=channel_filter, key="evidence_pack_device")
        with meta_col_3:
            evidence_build_number = st.text_input("Build Number", value="", key="evidence_pack_build_number")

        page_uploads = st.file_uploader(
            "Upload evidence files",
            type=EVIDENCE_EXTENSIONS,
            accept_multiple_files=True,
            key=page_evidence_upload_key,
        )
        pack_files = _dedupe_uploads(page_uploads, evidence_files)
        render_kpi_grid([("Uploaded", len(pack_files), "Files ready for review", "#3b82f6")])

        if not pack_files:
            render_empty_state("No evidence files uploaded yet.", "Upload evidence files.", "i")
        else:
                initial_review = build_evidence_pack_review(
                    pack_files,
                    evidence_pack_match_df,
                    sprint_context,
                    selected_sheet,
                )
                file_signature = "|".join(
                    [
                        uploaded_workbook.name,
                        selected_sheet,
                        tester_name,
                        channel_filter,
                        *[getattr(file, "name", str(file)) for file in pack_files],
                    ]
                )
                review_state_key = "evidence_pack_review_df"
                signature_key = "evidence_pack_signature"
                if st.session_state.get(signature_key) != file_signature:
                    st.session_state[review_state_key] = initial_review
                    st.session_state[signature_key] = file_signature

                review_df = st.session_state.get(review_state_key, initial_review)
                matched_count = int((review_df["Match status"] == "Matched").sum()) if not review_df.empty else 0
                unmatched_count = int((review_df["Match status"] == "Unmatched").sum()) if not review_df.empty else 0
                included_count = int(review_df["Include"].sum()) if "Include" in review_df.columns else 0
                render_kpi_grid(
                    [
                        ("Matched", matched_count, "Automatic workbook matches", "#16a34a"),
                        ("Unmatched", unmatched_count, "Needs review or override", "#f97316"),
                        ("Included", included_count, "Selected for output", "#3b82f6"),
                    ]
                )

                workbook_options = [""]
                if not evidence_pack_match_df.empty:
                    workbook_options.extend(
                        sorted(
                            {
                                clean_text(row.get("_display_tc_id")) or clean_text(row.get("_normalized_tc_id"))
                                for _index, row in evidence_pack_match_df.iterrows()
                                if clean_text(row.get("_display_tc_id")) or clean_text(row.get("_normalized_tc_id"))
                            }
                        )
                    )

                review_editor_df = review_df.drop(columns=["_file_index", "Workbook Test Case ID"], errors="ignore")
                edited_review = st.data_editor(
                    review_editor_df,
                    use_container_width=True,
                    hide_index=True,
                    key="evidence-pack-review-editor",
                    column_config={
                        "Include": st.column_config.CheckboxColumn("Include"),
                        "Detected number": st.column_config.NumberColumn("Detected number", min_value=0, step=1),
                        "Matched workbook Test Case ID": st.column_config.SelectboxColumn(
                            "Matched workbook Test Case ID",
                            options=workbook_options,
                        ),
                        "Evidence Test Case ID": st.column_config.TextColumn("Evidence Test Case ID"),
                        "Matched User Story": st.column_config.TextColumn("Matched User Story", width="large"),
                        "Epic": st.column_config.TextColumn("Epic"),
                        "Match confidence": st.column_config.TextColumn("Match confidence"),
                        "Match reason": st.column_config.TextColumn("Match reason", width="large"),
                        "Suggested clean filename": st.column_config.TextColumn("Suggested clean filename", width="large"),
                    },
                    disabled=[
                        "Original filename",
                        "Suggested Test Case ID",
                        "Matched User Story",
                        "User Story / Feature",
                        "Epic",
                        "Status",
                        "Match type",
                        "Match status",
                        "Match confidence",
                        "Match reason",
                        "Evidence state",
                    ],
                )
                edited_review["_file_index"] = range(len(edited_review))
                edited_review = refresh_evidence_pack_review(edited_review, evidence_pack_match_df, review_editor_df)
                st.session_state[review_state_key] = edited_review

                include_unmatched = st.checkbox("Include unmatched files in /Unmatched folder", value=False)
                export_scope_options = [
                    "Current filtered scope",
                    "All assigned rows for selected user",
                    "Full selected sheet",
                ]
                scope_col_1, scope_col_2 = st.columns(2)
                with scope_col_1:
                    structured_export_scope = st.selectbox(
                        "Export scope",
                        export_scope_options,
                        index=0,
                        key="structured_evidence_export_scope",
                    )
                with scope_col_2:
                    structured_document_mode = st.selectbox(
                        "Document mode",
                        [DOCUMENT_MODE_EVIDENCE_BACKED, DOCUMENT_MODE_INCLUDE_EMPTY],
                        index=0,
                        key="structured_evidence_document_mode",
                    )

                if structured_export_scope == "All assigned rows for selected user":
                    structured_tracker_df = assigned_df
                elif structured_export_scope == "Full selected sheet":
                    structured_tracker_df = channel_df
                else:
                    structured_tracker_df = filtered_df

                output_col_1, output_col_2, output_col_3 = st.columns(3)
                with output_col_1:
                    zip_bytes = build_renamed_evidence_zip(pack_files, edited_review, include_unmatched=include_unmatched)
                    st.download_button(
                        "Download renamed evidence ZIP",
                        data=zip_bytes,
                        file_name="renamed_evidence.zip",
                        mime="application/zip",
                        key="renamed-evidence-zip",
                    )
                with output_col_2:
                    docx_metadata = {
                        "tester_name": tester_name,
                        "country": evidence_country,
                        "device": evidence_device,
                        "build_number": evidence_build_number,
                        "project_folder": "UAT Evidence Pack",
                        "sprint": sprint_context,
                        "sheet_name": selected_sheet,
                        "scope": f"{selected_sheet} | {structured_export_scope} | {date_scope}",
                    }
                    docx_bytes = build_evidence_pack_docx(edited_review, pack_files, docx_metadata)
                    st.download_button(
                        "Download evidence pack DOCX",
                        data=docx_bytes,
                        file_name="evidence_pack_summary.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        key="evidence-pack-docx",
                    )
                with output_col_3:
                    structured_zip_bytes = build_structured_evidence_folder_zip(
                        edited_review,
                        structured_tracker_df,
                        pack_files,
                        docx_metadata,
                        document_mode=structured_document_mode,
                    )
                    st.download_button(
                        "Download User Story evidence folder",
                        data=structured_zip_bytes,
                        file_name="user_story_evidence_folder.zip",
                        mime="application/zip",
                        key="structured-evidence-folder-zip",
                    )
