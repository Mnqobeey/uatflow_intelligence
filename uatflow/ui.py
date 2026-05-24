"""Design-system, chart, filter, and table helpers for UATFlow Intelligence."""

from __future__ import annotations

import html
import re
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from uatflow.config import CANONICAL_STATUSES, FRONTEND_DATE_FORMAT, STATUS_COLOR_MAP, STREAMLIT_FRONTEND_DATE_FORMAT
from uatflow.metrics import (
    calculate_status_counts,
    blocked_cases_by_feature,
    failed_cases_by_feature,
    failed_cases_by_module,
    find_blocked_without_remarks,
    find_failed_without_defects,
    find_missing_evidence,
    missing_evidence_by_module,
)
from uatflow.utils import clean_text, is_blank


CHART_FILTER_KEY = "active_chart_filter"
CHART_HEIGHT = 310
CHART_TEXT_COLOR = "#f8fafc"
CHART_MUTED_COLOR = "#cbd5e1"
CHART_GRID_COLOR = "rgba(203, 213, 225, 0.18)"
CHART_AXIS_COLOR = "rgba(203, 213, 225, 0.32)"
CHART_MODULE_COLOR = "#0f766e"
CHART_SPRINT_COLOR = "#475569"
CHART_BAR_OPACITY = 0.88

ACCENT_COLORS = {
    "neutral": "#64748b",
    "success": "#16a34a",
    "danger": "#dc2626",
    "warning": "#f97316",
    "purple": "#7c3aed",
    "info": "#0f766e",
}

CHART_STATUS_COLOR_MAP = {
    "Pass": "#16a34a",
    "Fail": "#ef4444",
    "Blocked": "#f59e0b",
    "No Run": "#75869a",
    "Not Applicable": "#8aa0b6",
    "Deferred": "#8b5cf6",
    "Unknown": "#a8b2c2",
    "Missing Evidence": "#f97316",
}


def inject_design_system_css() -> None:
    """Inject the theme-aware UATFlow design system."""
    st.markdown(
        """
        <style>
        :root {
            --uat-bg: #0f1419;
            --uat-surface: #171d23;
            --uat-surface-soft: #202832;
            --uat-border: #2e3844;
            --uat-text: #f8fafc;
            --uat-muted: #a8b4c4;
            --uat-primary: #0f766e;
            --uat-primary-soft: rgba(20, 184, 166, 0.20);
            --uat-success: #16a34a;
            --uat-danger: #dc2626;
            --uat-warning: #f97316;
            --uat-info: #2563eb;
            --uat-purple: #7c3aed;
            --uat-slate: #64748b;
            --uat-shadow: 0 14px 32px rgba(0, 0, 0, 0.26);
            --uat-radius: 8px;
            --uat-control-bg: #202832;
            --uat-control-text: #f8fafc;
            --uat-sidebar-bg: #0f1419;
            --uat-sidebar-surface: #171d23;
            --uat-sidebar-border: #2e3844;
            --uat-sidebar-text: #f8fafc;
            --uat-sidebar-muted: #a8b4c4;
        }
        @media (prefers-color-scheme: dark) {
            :root {
                --uat-bg: #0f1419;
                --uat-surface: #171d23;
                --uat-surface-soft: #202832;
                --uat-border: #2e3844;
                --uat-text: #f8fafc;
                --uat-muted: #a8b4c4;
                --uat-primary-soft: rgba(20, 184, 166, 0.20);
                --uat-shadow: 0 14px 32px rgba(0, 0, 0, 0.26);
                --uat-control-bg: #202832;
                --uat-control-text: #f8fafc;
                --uat-sidebar-bg: #0f1419;
                --uat-sidebar-surface: #171d23;
                --uat-sidebar-border: #2e3844;
                --uat-sidebar-text: #f8fafc;
                --uat-sidebar-muted: #a8b4c4;
            }
        }
        .stApp {
            background: var(--uat-bg);
            color: var(--uat-text);
        }
        header[data-testid="stHeader"] {
            background: transparent !important;
            height: 0 !important;
            min-height: 0 !important;
            pointer-events: none !important;
        }
        header[data-testid="stHeader"] * {
            visibility: visible !important;
        }
        header[data-testid="stHeader"] button,
        [data-testid="collapsedControl"] button {
            background: rgba(15, 23, 42, 0.84) !important;
            border: 1px solid var(--uat-border) !important;
            color: var(--uat-text) !important;
            border-radius: 8px !important;
            box-shadow: var(--uat-shadow);
        }
        header[data-testid="stHeader"] svg,
        [data-testid="collapsedControl"] svg {
            color: var(--uat-text) !important;
            fill: var(--uat-text) !important;
        }
        [data-testid="collapsedControl"] {
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            z-index: 999999 !important;
        }
        div[data-testid="stToolbar"],
        div[data-testid="stDecoration"],
        .stDeployButton,
        button[title="Deploy"] {
            display: none !important;
            visibility: hidden !important;
        }
        .block-container {
            max-width: 1380px;
            padding-top: 0.35rem;
            padding-bottom: 2rem;
        }
        h1, h2, h3, h4, h5, h6, p, label, span {
            letter-spacing: 0;
        }

        section[data-testid="stSidebar"] {
            background: var(--uat-sidebar-bg);
            border-right: 1px solid var(--uat-sidebar-border);
        }
        section[data-testid="stSidebar"] .block-container {
            padding: 1.1rem 0.9rem 1.3rem;
        }
        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3,
        section[data-testid="stSidebar"] label,
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] span {
            color: var(--uat-sidebar-text);
        }
        section[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
        section[data-testid="stSidebar"] small {
            color: var(--uat-sidebar-muted);
        }
        section[data-testid="stSidebar"] hr {
            margin: 0.85rem 0;
            border-color: var(--uat-sidebar-border);
        }
        .uat-brand {
            display: flex;
            align-items: center;
            gap: 0.65rem;
            padding: 0.2rem 0 0.45rem;
        }
        .uat-brand-mark {
            width: 2rem;
            height: 2rem;
            border-radius: 8px;
            background: var(--uat-primary);
            color: #ffffff;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-size: 0.95rem;
            font-weight: 840;
        }
        .uat-brand-name {
            color: var(--uat-sidebar-text);
            font-size: 1rem;
            font-weight: 840;
            line-height: 1.05;
        }
        .uat-brand-subtitle {
            color: var(--uat-sidebar-muted);
            font-size: 0.72rem;
            font-weight: 680;
            margin-top: 0.12rem;
        }
        .uat-sidebar-section {
            color: var(--uat-sidebar-muted);
            font-size: 0.72rem;
            font-weight: 780;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            margin: 0.95rem 0 0.25rem;
        }
        .uat-sidebar-note,
        .uat-sidebar-upload-summary {
            background: var(--uat-sidebar-surface);
            border: 1px solid var(--uat-sidebar-border);
            border-radius: 8px;
            color: var(--uat-sidebar-muted);
            padding: 0.65rem 0.7rem;
            font-size: 0.8rem;
            line-height: 1.35;
            margin: 0.45rem 0;
        }
        .uat-sidebar-upload-summary strong {
            color: var(--uat-sidebar-text);
        }

        section[data-testid="stSidebar"] [data-testid="stTextInput"] input,
        section[data-testid="stSidebar"] [data-testid="stDateInput"] input,
        section[data-testid="stSidebar"] div[data-baseweb="select"] > div {
            background: rgba(255, 255, 255, 0.08) !important;
            border: 1px solid var(--uat-sidebar-border) !important;
            border-radius: 8px !important;
            color: var(--uat-sidebar-text) !important;
            min-height: 2.35rem;
            box-shadow: none !important;
        }
        section[data-testid="stSidebar"] input::placeholder {
            color: var(--uat-sidebar-muted) !important;
        }
        section[data-testid="stSidebar"] div[data-baseweb="select"] span,
        section[data-testid="stSidebar"] div[data-baseweb="select"] svg {
            color: var(--uat-sidebar-text) !important;
            fill: var(--uat-sidebar-text) !important;
        }
        section[data-testid="stSidebar"] [data-testid="stFileUploader"] {
            background: var(--uat-sidebar-surface);
            border: 1px solid var(--uat-sidebar-border);
            border-radius: 8px;
            padding: 0.75rem;
            margin-top: 0.35rem;
        }
        section[data-testid="stSidebar"] [data-testid="stFileUploader"] section {
            background: rgba(255, 255, 255, 0.05);
            border: 1px dashed rgba(255, 255, 255, 0.25);
            border-radius: 8px;
            color: var(--uat-sidebar-text);
        }
        section[data-testid="stSidebar"] [data-testid="stFileUploaderFile"] {
            background: rgba(255, 255, 255, 0.08) !important;
            border: 1px solid var(--uat-sidebar-border) !important;
            border-radius: 8px !important;
            color: var(--uat-sidebar-text) !important;
        }
        section[data-testid="stSidebar"] [data-testid="stFileUploaderFile"] div,
        section[data-testid="stSidebar"] [data-testid="stFileUploaderFile"] span,
        section[data-testid="stSidebar"] [data-testid="stFileUploaderFile"] small {
            color: var(--uat-sidebar-text) !important;
        }
        section[data-testid="stSidebar"] [data-testid="stFileUploaderFile"] svg {
            color: var(--uat-sidebar-text) !important;
            fill: var(--uat-sidebar-text) !important;
        }
        section[data-testid="stSidebar"] [data-testid="stFileUploader"] button,
        section[data-testid="stSidebar"] .stDownloadButton button,
        section[data-testid="stSidebar"] .stButton button {
            background: rgba(255, 255, 255, 0.09) !important;
            border: 1px solid var(--uat-sidebar-border) !important;
            color: var(--uat-sidebar-text) !important;
            border-radius: 8px !important;
            font-weight: 680 !important;
        }
        section[data-testid="stSidebar"] [data-testid="stExpander"] {
            background: var(--uat-sidebar-surface);
            border: 1px solid var(--uat-sidebar-border);
            border-radius: 8px;
            overflow: hidden;
            margin-top: 0.45rem;
        }
        section[data-testid="stSidebar"] [data-testid="stExpander"] details summary {
            font-weight: 720;
            color: var(--uat-sidebar-text);
        }
        section[data-testid="stSidebar"] ::-webkit-scrollbar {
            width: 9px;
        }
        section[data-testid="stSidebar"] ::-webkit-scrollbar-thumb {
            background: rgba(148, 163, 184, 0.32);
            border-radius: 999px;
        }

        .uat-page-header {
            margin: 0 0 0.65rem;
        }
        .uat-page-title {
            font-size: 1.65rem;
            line-height: 1.15;
            font-weight: 820;
            color: var(--uat-text);
            margin: 0;
        }
        .uat-page-subtitle {
            color: var(--uat-muted);
            font-size: 0.95rem;
            margin-top: 0.25rem;
        }
        .uat-scope-card,
        .uat-kpi-card,
        .uat-progress-card,
        .uat-empty-state,
        .uat-info-banner,
        .uat-export-card {
            background: var(--uat-surface);
            border: 1px solid var(--uat-border);
            border-radius: var(--uat-radius);
            box-shadow: var(--uat-shadow);
        }
        .uat-scope-card {
            padding: 0.75rem 0;
            margin: 0.15rem 0 0.75rem;
            background: transparent;
            border-width: 0 0 1px;
            border-radius: 0;
            box-shadow: none;
        }
        .uat-scope-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(145px, 1fr));
            gap: 0.7rem 0.9rem;
        }
        .uat-scope-label {
            color: var(--uat-muted);
            font-size: 0.68rem;
            text-transform: uppercase;
            font-weight: 780;
            letter-spacing: 0.05em;
            margin-bottom: 0.12rem;
        }
        .uat-scope-value {
            color: var(--uat-text);
            font-size: 0.88rem;
            font-weight: 700;
            overflow-wrap: anywhere;
        }
        .uat-progress-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
            gap: 0.75rem;
            margin-bottom: 0.8rem;
        }
        .uat-progress-card {
            padding: 0.9rem 1rem;
        }
        .uat-progress-row {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            gap: 1rem;
            margin-bottom: 0.45rem;
        }
        .uat-progress-title {
            color: var(--uat-text);
            font-weight: 760;
        }
        .uat-progress-value {
            color: var(--uat-text);
            font-weight: 820;
            font-size: 1.2rem;
        }
        .uat-progress-track {
            height: 9px;
            background: var(--uat-surface-soft);
            border-radius: 999px;
            overflow: hidden;
            border: 1px solid var(--uat-border);
        }
        .uat-progress-fill {
            height: 100%;
            border-radius: 999px;
            background: var(--accent);
        }
        .uat-progress-metric {
            color: var(--uat-muted);
            font-size: 0.72rem;
            font-weight: 680;
            margin-top: 0.42rem;
            overflow-wrap: anywhere;
        }
        .uat-kpi-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 0.75rem;
            margin: 0.8rem 0 0.9rem;
        }
        .uat-kpi-grid-dashboard {
            grid-template-columns: repeat(5, minmax(0, 1fr));
            gap: 0.72rem;
        }
        .uat-kpi-grid-compact {
            grid-template-columns: repeat(auto-fit, minmax(155px, 220px));
            justify-content: start;
        }
        .uat-kpi-card {
            padding: 0.78rem 0.88rem;
            border-left: 4px solid var(--accent);
            min-height: 76px;
            display: flex;
            flex-direction: column;
            justify-content: center;
        }
        .uat-kpi-label {
            color: var(--uat-muted);
            font-size: 0.66rem;
            line-height: 1.25;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.045em;
            min-height: 1.55rem;
            display: flex;
            align-items: flex-start;
        }
        .uat-kpi-value {
            color: var(--uat-text);
            font-size: 1.42rem;
            line-height: 1.05;
            font-weight: 840;
            margin-top: 0.2rem;
        }
        .uat-kpi-helper {
            color: var(--uat-muted);
            font-size: 0.74rem;
            line-height: 1.28;
            margin-top: 0.25rem;
        }
        .uat-panel-title {
            color: var(--uat-text);
            font-size: 1rem;
            font-weight: 780;
            margin: 0.65rem 0 0.35rem;
        }
        .uat-chart-heading {
            color: var(--uat-text);
            font-weight: 780;
            font-size: 0.94rem;
            margin: 0.15rem 0 0.1rem;
        }
        div[data-testid="stPlotlyChart"] {
            background: var(--uat-surface);
            border: 1px solid var(--uat-border);
            border-radius: var(--uat-radius);
            box-shadow: var(--uat-shadow);
            padding: 0.55rem 0.55rem 0.25rem;
        }
        .uat-empty-state {
            padding: 0.95rem 1rem;
            background: var(--uat-surface-soft);
            box-shadow: none;
            min-height: 96px;
            display: flex;
            gap: 0.75rem;
            align-items: flex-start;
            margin: 0.35rem 0 0.7rem;
        }
        .uat-empty-icon {
            width: 30px;
            height: 30px;
            border-radius: 999px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            background: var(--uat-primary-soft);
            color: var(--uat-primary);
            font-weight: 820;
            flex: 0 0 auto;
        }
        .uat-empty-title {
            color: var(--uat-text);
            font-weight: 780;
            margin-bottom: 0.12rem;
        }
        .uat-empty-message {
            color: var(--uat-muted);
            font-size: 0.86rem;
            line-height: 1.35;
        }
        .uat-filter-banner {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.8rem;
            padding: 0.72rem 0.85rem;
            background: color-mix(in srgb, var(--accent) 12%, var(--uat-surface));
            border: 1px solid color-mix(in srgb, var(--accent) 35%, var(--uat-border));
            border-radius: var(--uat-radius);
            color: var(--uat-text);
            margin: 0.35rem 0 0.85rem;
        }
        .uat-filter-banner strong {
            color: var(--accent);
        }
        .uat-info-banner {
            padding: 0.78rem 0.9rem;
            background: color-mix(in srgb, var(--uat-primary) 8%, var(--uat-surface));
            border-color: color-mix(in srgb, var(--uat-primary) 24%, var(--uat-border));
            color: var(--uat-text);
            margin: 0.5rem 0 0.8rem;
            font-size: 0.9rem;
        }
        .uat-export-card {
            padding: 0.95rem 1rem;
            margin-bottom: 0.75rem;
            min-height: 122px;
        }
        .uat-export-title {
            font-weight: 780;
            color: var(--uat-text);
            margin-bottom: 0.2rem;
        }
        .uat-export-helper {
            color: var(--uat-muted);
            font-size: 0.85rem;
            line-height: 1.35;
            margin-bottom: 0.7rem;
        }
        .uat-status-badge {
            display: inline-flex;
            align-items: center;
            padding: 0.18rem 0.52rem;
            border-radius: 999px;
            font-size: 0.76rem;
            font-weight: 760;
            background: color-mix(in srgb, var(--badge-color) 12%, var(--uat-surface));
            color: var(--badge-color);
            border: 1px solid color-mix(in srgb, var(--badge-color) 26%, var(--uat-border));
        }
        .uat-stepper {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 0.55rem;
            margin: 0.55rem 0 0.9rem;
        }
        .uat-step {
            display: flex;
            align-items: center;
            gap: 0.55rem;
            color: var(--uat-muted);
            background: var(--uat-surface);
            border: 1px solid var(--uat-border);
            border-radius: 8px;
            padding: 0.62rem 0.7rem;
        }
        .uat-step span {
            width: 1.45rem;
            height: 1.45rem;
            border-radius: 999px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            background: var(--uat-surface-soft);
            color: var(--uat-muted);
            font-size: 0.78rem;
            font-weight: 820;
        }
        .uat-step strong {
            font-size: 0.8rem;
            color: var(--uat-text);
        }
        .uat-step-active span,
        .uat-step-done span {
            background: var(--uat-primary);
            color: #ffffff;
        }
        .stTabs [data-baseweb="tab-list"] {
            gap: 0.3rem;
            background: var(--uat-surface-soft);
            padding: 0.3rem;
            border: 1px solid var(--uat-border);
            border-radius: 8px;
            margin-bottom: 0.75rem;
        }
        .stTabs [data-baseweb="tab"] {
            border-radius: 6px;
            padding: 0.48rem 0.85rem;
            font-weight: 720;
            color: var(--uat-muted);
        }
        .stTabs [aria-selected="true"] {
            background: var(--uat-surface);
            box-shadow: 0 5px 14px rgba(15, 23, 42, 0.08);
            color: var(--uat-text);
        }
        [data-testid="stRadio"] > div {
            display: flex;
            gap: 0.3rem;
            background: var(--uat-surface-soft);
            padding: 0.3rem;
            border: 1px solid var(--uat-border);
            border-radius: 8px;
            margin-bottom: 0.75rem;
        }
        [data-testid="stRadio"] label {
            min-width: 7.5rem;
            min-height: 2.15rem;
            border-radius: 6px;
            padding: 0.48rem 0.85rem;
            cursor: pointer;
            justify-content: center;
        }
        [data-testid="stRadio"] label:has(input:checked) {
            background: var(--uat-surface);
            box-shadow: 0 5px 14px rgba(15, 23, 42, 0.08);
        }
        div.stButton > button,
        div.stDownloadButton > button {
            border-radius: 8px;
            border: 1px solid var(--uat-border);
            background: var(--uat-surface);
            color: var(--uat-text);
            font-weight: 720;
            min-height: 2.35rem;
        }
        div.stButton > button:hover,
        div.stDownloadButton > button:hover {
            border-color: var(--uat-primary);
            color: var(--uat-primary);
            box-shadow: 0 8px 20px rgba(15, 118, 110, 0.14);
        }
        div[data-testid="stDataFrame"] {
            border: 1px solid var(--uat-border);
            border-radius: var(--uat-radius);
            overflow: hidden;
            box-shadow: var(--uat-shadow);
        }
        div[data-testid="stDataFrame"] [role="grid"],
        div[data-testid="stDataEditor"] [role="grid"] {
            background: var(--uat-surface) !important;
        }
        div[data-testid="stDataEditor"] {
            border: 1px solid var(--uat-border);
            border-radius: var(--uat-radius);
            overflow: hidden;
            box-shadow: var(--uat-shadow);
        }
        [data-testid="stSelectbox"] label,
        [data-testid="stTextInput"] label,
        [data-testid="stDateInput"] label,
        [data-testid="stFileUploader"] label {
            font-size: 0.78rem;
            font-weight: 720;
            color: var(--uat-muted);
        }
        @media (max-width: 1180px) {
            .uat-kpi-grid-dashboard {
                grid-template-columns: repeat(3, minmax(0, 1fr));
            }
        }
        @media (max-width: 760px) {
            .uat-kpi-grid-dashboard,
            .uat-kpi-grid,
            .uat-kpi-grid-compact {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def inject_premium_css() -> None:
    """Backward-compatible alias used by app.py."""
    inject_design_system_css()


def _escape(value: Any) -> str:
    return html.escape(clean_text(value))


def render_html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def page_header_html(title: str, subtitle: str = "") -> str:
    subtitle_html = f'<div class="uat-page-subtitle">{_escape(subtitle)}</div>' if clean_text(subtitle) else ""
    return f'<div class="uat-page-header"><h1 class="uat-page-title">{_escape(title)}</h1>{subtitle_html}</div>'


def render_page_header(title: str, subtitle: str = "") -> None:
    render_html(page_header_html(title, subtitle))


def sidebar_section_html(title: str) -> str:
    return f'<div class="uat-sidebar-section">{_escape(title)}</div>'


def render_sidebar_section(title: str) -> None:
    st.sidebar.markdown(sidebar_section_html(title), unsafe_allow_html=True)


def sidebar_note_html(message: str) -> str:
    return f'<div class="uat-sidebar-note">{_escape(message)}</div>'


def render_sidebar_note(message: str) -> None:
    st.sidebar.markdown(sidebar_note_html(message), unsafe_allow_html=True)


def sidebar_file_summary_html(files: list[Any] | None) -> str:
    if not files:
        return '<div class="uat-sidebar-upload-summary"><strong>No evidence files.</strong></div>'
    names = [_escape(getattr(file, "name", str(file))) for file in files[:3]]
    extra = f"<br>+ {len(files) - 3} more file(s)" if len(files) > 3 else ""
    return (
        f'<div class="uat-sidebar-upload-summary"><strong>{len(files)} evidence file(s) uploaded.</strong>'
        f'<br>{"<br>".join(names)}{extra}</div>'
    )


def render_sidebar_file_summary(files: list[Any] | None) -> None:
    st.sidebar.markdown(sidebar_file_summary_html(files), unsafe_allow_html=True)


def _scope_item(label: str, value: Any) -> str:
    return (
        "<div>"
        f'<div class="uat-scope-label">{_escape(label)}</div>'
        f'<div class="uat-scope-value">{_escape(value) or "All"}</div>'
        "</div>"
    )


def scope_card_html(scope_items: dict[str, Any]) -> str:
    items = "".join(_scope_item(label, value) for label, value in scope_items.items())
    return f'<div class="uat-scope-card"><div class="uat-scope-grid">{items}</div></div>'


def render_scope_card(scope_items: dict[str, Any]) -> None:
    render_html(scope_card_html(scope_items))


def kpi_card_html(label: str, value: Any, helper: str = "", accent: str = ACCENT_COLORS["neutral"]) -> str:
    return (
        f'<div class="uat-kpi-card" style="--accent:{accent}">'
        f'<div class="uat-kpi-label">{_escape(label)}</div>'
        f'<div class="uat-kpi-value">{_escape(value)}</div></div>'
    )


def render_kpi_card(label: str, value: Any, helper: str, accent: str) -> None:
    render_html(kpi_card_html(label, value, helper, accent))


def kpi_grid_html(cards: list[tuple[str, Any, str, str]]) -> str:
    if len(cards) >= 8:
        grid_class = "uat-kpi-grid uat-kpi-grid-dashboard"
    elif len(cards) <= 3:
        grid_class = "uat-kpi-grid uat-kpi-grid-compact"
    else:
        grid_class = "uat-kpi-grid"
    return f'<div class="{grid_class}">{"".join(kpi_card_html(*card) for card in cards)}</div>'


def render_kpi_grid(cards: list[tuple[str, Any, str, str]]) -> None:
    render_html(kpi_grid_html(cards))


def render_kpi_cards(metrics: dict[str, int], progress_metrics: dict[str, float | int] | None = None) -> None:
    cards = [
        ("Total cases", metrics.get("Total cases", 0), "Rows in current scope", ACCENT_COLORS["neutral"]),
        ("My assigned", metrics.get("My assigned cases", 0), "Tester-scoped cases", ACCENT_COLORS["info"]),
        ("Pass", metrics.get("Pass", 0), "Completed successfully", STATUS_COLOR_MAP["Pass"]),
        ("Fail", metrics.get("Fail", 0), "Needs defect/admin action", STATUS_COLOR_MAP["Fail"]),
        ("Blocked", metrics.get("Blocked", 0), "Needs blocker resolution", STATUS_COLOR_MAP["Blocked"]),
        ("No Run", metrics.get("No Run", 0), "Pending execution", STATUS_COLOR_MAP["No Run"]),
        ("Not Applicable", metrics.get("Not Applicable", 0), "Out of current scope", STATUS_COLOR_MAP["Not Applicable"]),
    ]
    if metrics.get("Deferred", 0):
        cards.append(("Deferred", metrics.get("Deferred", 0), "Moved to a later window", STATUS_COLOR_MAP["Deferred"]))
    cards.append(
        (
            "Blocked without remarks",
            metrics.get("Blocked without remarks", 0),
            "Blocked cases missing blocker detail",
            STATUS_COLOR_MAP["Blocked"],
        )
    )
    render_kpi_grid(cards)


def progress_card_html(title: str, pct: float, helper: str, accent: str) -> str:
    width = max(0, min(float(pct), 100))
    helper_markup = f'<div class="uat-progress-metric">{_escape(helper)}</div>' if helper else ""
    return (
        f'<div class="uat-progress-card" style="--accent:{accent}">'
        f'<div class="uat-progress-row"><div class="uat-progress-title">{_escape(title)}</div>'
        f'<div class="uat-progress-value">{width:.1f}%</div></div>'
        f'<div class="uat-progress-track"><div class="uat-progress-fill" style="width:{width:.1f}%"></div></div>'
        f'{helper_markup}</div>'
    )


def render_progress_card(title: str, pct: float, helper: str, accent: str) -> None:
    render_html(progress_card_html(title, pct, helper, accent))


def render_progress_cards(progress_metrics: dict[str, float | int]) -> None:
    execution_pct = float(progress_metrics.get("execution_progress_pct", 0))
    evidence_pct = float(progress_metrics.get("evidence_readiness_pct", 0))
    cards = [
        progress_card_html(
            "Execution progress",
            execution_pct,
            f"{progress_metrics.get('executed', 0)} executed of {progress_metrics.get('assigned_cases', 0)} assigned",
            ACCENT_COLORS["info"],
        ),
        progress_card_html(
            "Evidence readiness",
            evidence_pct,
            f"{progress_metrics.get('evidence_ready', 0)} ready of {progress_metrics.get('evidence_required', 0)} required",
            STATUS_COLOR_MAP["Missing Evidence"],
        ),
    ]
    render_html(f'<div class="uat-progress-grid">{"".join(cards)}</div>')


def status_badge_html(status: Any) -> str:
    status_text = clean_text(status) or "Unknown"
    color = STATUS_COLOR_MAP.get(status_text, STATUS_COLOR_MAP["Unknown"])
    return f'<span class="uat-status-badge" style="--badge-color:{color}">{_escape(status_text)}</span>'


def render_status_badge(status: Any) -> None:
    render_html(status_badge_html(status))


def filter_chip_html(label: str, value: Any, accent: str | None = None) -> str:
    color = accent or STATUS_COLOR_MAP.get(clean_text(value), STATUS_COLOR_MAP["Missing Evidence"])
    return (
        f'<div class="uat-filter-banner" style="--accent:{color}">'
        f'<div><strong>Active chart filter:</strong> {_escape(label)} = {_escape(value)}</div></div>'
    )


def render_filter_chip(label: str, value: Any, accent: str | None = None) -> None:
    render_html(filter_chip_html(label, value, accent))


def stepper_html(steps: list[str], active_step: int = 1) -> str:
    items = []
    for index, step in enumerate(steps, start=1):
        state = "active" if index == active_step else "done" if index < active_step else "pending"
        items.append(
            f'<div class="uat-step uat-step-{state}"><span>{index}</span><strong>{_escape(step)}</strong></div>'
        )
    return f'<div class="uat-stepper">{"".join(items)}</div>'


def render_stepper(steps: list[str], active_step: int = 1) -> None:
    render_html(stepper_html(steps, active_step))


def empty_state_html(title: str, message: str, icon: str | None = None) -> str:
    icon_text = _escape(icon or "i")
    return (
        f'<div class="uat-empty-state"><div class="uat-empty-icon">{icon_text}</div><div>'
        f'<div class="uat-empty-title">{_escape(title)}</div>'
        f'<div class="uat-empty-message">{_escape(message)}</div></div></div>'
    )


def render_empty_state(title: str, message: str, icon: str | None = None) -> None:
    render_html(empty_state_html(title, message, icon))


def info_banner_html(message: str) -> str:
    return f'<div class="uat-info-banner">{_escape(message)}</div>'


def render_info_banner(message: str) -> None:
    render_html(info_banner_html(message))


def section_card_html(title: str, body: str = "") -> str:
    body_html = f'<div class="uat-export-helper">{_escape(body)}</div>' if clean_text(body) else ""
    return f'<div class="uat-export-card"><div class="uat-export-title">{_escape(title)}</div>{body_html}</div>'


def render_section_card(title: str, body: str = "") -> None:
    render_html(section_card_html(title, body))


def export_card_html(title: str, helper: str) -> str:
    return section_card_html(title, helper)


def render_export_card(title: str, helper: str) -> None:
    render_html(export_card_html(title, helper))


def status_count_dataframe(counts: dict[str, int]) -> pd.DataFrame:
    rows = [
        {"Status": status, "Cases": int(counts.get(status, 0))}
        for status in CANONICAL_STATUSES
        if counts.get(status, 0) > 0
    ]
    return pd.DataFrame(rows, columns=["Status", "Cases"])


def has_chart_data(data: pd.DataFrame | None, value_column: str | None = "Cases") -> bool:
    if data is None or data.empty:
        return False
    if value_column and value_column in data.columns:
        return pd.to_numeric(data[value_column], errors="coerce").fillna(0).sum() > 0
    return len(data) > 0


def _has_nonblank_values(df: pd.DataFrame, columns: list[str]) -> bool:
    for column in columns:
        if column in df.columns and df[column].apply(lambda value: bool(clean_text(value))).any():
            return True
    return False


def _looks_like_specific_case_id(value: Any) -> bool:
    text = clean_text(value).upper()
    if not text:
        return False
    if re.fullmatch(r"TC_[A-Z]{1,5}", text):
        return False
    if re.fullmatch(r"TC[\s_-]*\d{1,6}", text):
        return True
    if re.search(r"SPRINT\s*\d+[\s_-]*TC[\s_-]*\d{1,6}", text):
        return True
    if re.search(r"\d{2,6}", text) and ("TC" in text or "TEST" in text or "CASE" in text):
        return True
    return len(text) >= 8 and bool(re.search(r"\d", text))


def _has_specific_case_identifier_values(df: pd.DataFrame, columns: list[str]) -> bool:
    for column in columns:
        if column in df.columns and df[column].apply(_looks_like_specific_case_id).any():
            return True
    return False


def _has_non_unknown_status(df: pd.DataFrame) -> bool:
    status_columns = ["_selected_tester_status", "_normalized_status", "status"]
    meaningful_statuses = set(CANONICAL_STATUSES) - {"Unknown"}
    for column in status_columns:
        if column not in df.columns:
            continue
        values = df[column].apply(clean_text)
        if values.isin(meaningful_statuses).any():
            return True
    return False


def has_tracker_identifiers(df: pd.DataFrame | None) -> bool:
    """Return True when the current sheet has recognizable UAT case identifiers."""
    if df is None or df.empty:
        return False
    if _has_nonblank_values(df, ["test_case_id", "_source_test_case_id"]):
        return True
    return _has_specific_case_identifier_values(df, ["_normalized_tc_id", "_display_tc_id"])


def has_meaningful_tracker_data(df: pd.DataFrame | None) -> bool:
    """Return True when the current view is safe to summarize as UAT execution data."""
    if df is None or df.empty:
        return False
    return has_tracker_identifiers(df) or _has_non_unknown_status(df)


def _theme_plot_layout(fig: go.Figure, height: int = CHART_HEIGHT) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=12, r=12, t=14, b=54),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=CHART_TEXT_COLOR, family="Arial", size=12),
        legend=dict(
            orientation="h",
            y=-0.20,
            x=0,
            font=dict(color=CHART_TEXT_COLOR, size=11),
            title=dict(text="", font=dict(color=CHART_TEXT_COLOR)),
            bgcolor="rgba(0,0,0,0)",
        ),
        hoverlabel=dict(bgcolor="#111827", bordercolor="#334155", font_color="#f8fafc"),
        uniformtext=dict(minsize=10, mode="hide"),
    )
    fig.update_xaxes(
        tickfont=dict(color=CHART_MUTED_COLOR, size=11),
        title_font=dict(color=CHART_MUTED_COLOR, size=12),
        gridcolor=CHART_GRID_COLOR,
        zeroline=False,
        linecolor=CHART_AXIS_COLOR,
        showline=False,
        ticks="",
        automargin=True,
    )
    fig.update_yaxes(
        tickfont=dict(color=CHART_MUTED_COLOR, size=11),
        title_font=dict(color=CHART_MUTED_COLOR, size=12),
        gridcolor=CHART_GRID_COLOR,
        zeroline=False,
        linecolor=CHART_AXIS_COLOR,
        showline=False,
        ticks="",
        automargin=True,
    )
    return fig


def _categorical_count_by_column(df: pd.DataFrame, column_name: str, labeler=None) -> pd.DataFrame:
    if df is None or df.empty or column_name not in df.columns:
        return pd.DataFrame(columns=["Label", "Cases", "filter_value"])
    values = df[column_name].apply(lambda value: clean_text(value) or "Unspecified")
    grouped = values.value_counts().rename_axis("filter_value").reset_index(name="Cases")
    grouped["Label"] = grouped["filter_value"].apply(labeler or (lambda value: value))
    grouped["Label"] = grouped["Label"].astype(str)
    grouped["filter_value"] = grouped["filter_value"].astype(str)
    return grouped


def _sprint_label(value: Any) -> str:
    text = clean_text(value) or "Unspecified"
    if text.casefold().startswith("sprint"):
        return text
    try:
        number = float(text)
        if number.is_integer():
            return f"Sprint {int(number)}"
    except ValueError:
        pass
    if re.fullmatch(r"\d+", text):
        return f"Sprint {text}"
    return text


def module_count_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    return _categorical_count_by_column(df, "module")


def feature_count_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    return _categorical_count_by_column(df, "feature")


def sprint_count_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    return _categorical_count_by_column(df, "sprint", _sprint_label)


def missing_evidence_module_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    data = missing_evidence_by_module(df)
    if data.empty:
        return pd.DataFrame(columns=["Label", "Cases", "filter_value"])
    return data.rename(columns={"module": "filter_value"}).assign(
        Label=lambda frame: frame["filter_value"].apply(lambda value: clean_text(value) or "Unspecified").astype(str),
        filter_value=lambda frame: frame["filter_value"].apply(lambda value: clean_text(value) or "Unspecified").astype(str),
    )


def failed_module_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    data = failed_cases_by_module(df)
    if data.empty:
        return pd.DataFrame(columns=["Label", "Cases", "filter_value"])
    return data.rename(columns={"module": "filter_value"}).assign(
        Label=lambda frame: frame["filter_value"].apply(lambda value: clean_text(value) or "Unspecified").astype(str),
        filter_value=lambda frame: frame["filter_value"].apply(lambda value: clean_text(value) or "Unspecified").astype(str),
    )


def failed_feature_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    data = failed_cases_by_feature(df)
    if data.empty:
        return pd.DataFrame(columns=["Label", "Cases", "filter_value"])
    return data.rename(columns={"feature": "filter_value"}).assign(
        Label=lambda frame: frame["filter_value"].apply(lambda value: clean_text(value) or "Unspecified").astype(str),
        filter_value=lambda frame: frame["filter_value"].apply(lambda value: clean_text(value) or "Unspecified").astype(str),
    )


def blocked_feature_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    data = blocked_cases_by_feature(df)
    if data.empty:
        return pd.DataFrame(columns=["Label", "Cases", "filter_value"])
    return data.rename(columns={"feature": "filter_value"}).assign(
        Label=lambda frame: frame["filter_value"].apply(lambda value: clean_text(value) or "Unspecified").astype(str),
        filter_value=lambda frame: frame["filter_value"].apply(lambda value: clean_text(value) or "Unspecified").astype(str),
    )


def build_status_donut(counts: dict[str, int]) -> go.Figure:
    data = status_count_dataframe(counts)
    colors = [CHART_STATUS_COLOR_MAP.get(status, CHART_STATUS_COLOR_MAP["Unknown"]) for status in data["Status"]]
    fig = go.Figure(
        data=[
            go.Pie(
                labels=data["Status"],
                values=data["Cases"],
                hole=0.64,
                marker=dict(colors=colors, line=dict(color="rgba(15,23,42,0.95)", width=2)),
                customdata=data["Status"],
                textinfo="percent",
                textposition="inside",
                insidetextfont=dict(color="#f8fafc", size=12),
                hovertemplate="%{label}: %{value} cases<extra></extra>",
                sort=False,
                showlegend=True,
            )
        ]
    )
    return _theme_plot_layout(fig)


def build_status_pie_chart(counts: dict[str, int]) -> go.Figure:
    data = status_count_dataframe(counts)
    colors = [CHART_STATUS_COLOR_MAP.get(status, CHART_STATUS_COLOR_MAP["Unknown"]) for status in data["Status"]]
    fig = go.Figure(
        data=[
            go.Pie(
                labels=data["Status"],
                values=data["Cases"],
                hole=0,
                marker=dict(colors=colors, line=dict(color="rgba(15,23,42,0.95)", width=2)),
                customdata=data["Status"],
                textinfo="percent",
                textposition="inside",
                insidetextfont=dict(color="#f8fafc", size=12),
                hovertemplate="%{label}: %{value} cases<extra></extra>",
                sort=False,
                showlegend=True,
            )
        ]
    )
    return _theme_plot_layout(fig)


def build_status_bar(counts: dict[str, int]) -> go.Figure:
    data = status_count_dataframe(counts)
    fig = go.Figure(
        data=[
            go.Bar(
                x=data["Status"],
                y=data["Cases"],
                marker=dict(
                    color=[CHART_STATUS_COLOR_MAP.get(status, CHART_STATUS_COLOR_MAP["Unknown"]) for status in data["Status"]],
                    line=dict(color="rgba(255,255,255,0.08)", width=1),
                ),
                opacity=CHART_BAR_OPACITY,
                customdata=data["Status"],
                text=data["Cases"],
                textposition="outside",
                textfont=dict(color=CHART_TEXT_COLOR, size=11),
                width=[0.46] * len(data),
                hovertemplate="%{x}: %{y} cases<extra></extra>",
            )
        ]
    )
    fig.update_xaxes(title_text="", type="category", showgrid=False)
    fig.update_yaxes(title_text="Cases", gridcolor=CHART_GRID_COLOR)
    return _theme_plot_layout(fig)


def _bar_from_dataframe(data: pd.DataFrame, color: str) -> go.Figure:
    bar_width = 0.42 if len(data) <= 1 else 0.52
    fig = go.Figure(
        data=[
            go.Bar(
                x=data["Label"],
                y=data["Cases"],
                marker=dict(color=color, line=dict(color="rgba(255,255,255,0.08)", width=1)),
                opacity=CHART_BAR_OPACITY,
                customdata=data["filter_value"],
                text=data["Cases"],
                textposition="outside",
                textfont=dict(color=CHART_TEXT_COLOR, size=11),
                width=[bar_width] * len(data),
                hovertemplate="%{x}: %{y} cases<extra></extra>",
            )
        ]
    )
    fig.update_xaxes(title_text="", type="category", showgrid=False)
    fig.update_yaxes(title_text="Cases", gridcolor=CHART_GRID_COLOR)
    return _theme_plot_layout(fig)


def build_module_bar_chart(df: pd.DataFrame) -> go.Figure:
    return _bar_from_dataframe(module_count_dataframe(df), CHART_MODULE_COLOR)


def build_feature_bar_chart(df: pd.DataFrame) -> go.Figure:
    return _bar_from_dataframe(feature_count_dataframe(df), CHART_MODULE_COLOR)


def build_sprint_bar_chart(df: pd.DataFrame) -> go.Figure:
    fig = _bar_from_dataframe(sprint_count_dataframe(df), CHART_SPRINT_COLOR)
    fig.update_xaxes(type="category", categoryorder="array")
    return fig


def build_missing_evidence_by_module_chart(df: pd.DataFrame) -> go.Figure:
    return _bar_from_dataframe(missing_evidence_module_dataframe(df), CHART_STATUS_COLOR_MAP["Missing Evidence"])


def build_failed_by_module_chart(df: pd.DataFrame) -> go.Figure:
    return _bar_from_dataframe(failed_module_dataframe(df), CHART_STATUS_COLOR_MAP["Fail"])


def build_failed_by_feature_chart(df: pd.DataFrame) -> go.Figure:
    return _bar_from_dataframe(failed_feature_dataframe(df), CHART_STATUS_COLOR_MAP["Fail"])


def build_blocked_by_feature_chart(df: pd.DataFrame) -> go.Figure:
    return _bar_from_dataframe(blocked_feature_dataframe(df), CHART_STATUS_COLOR_MAP["Blocked"])


def daily_execution_trend_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty or "_execution_day" not in df.columns:
        return pd.DataFrame(columns=["Execution Date", "Label", "Status", "Cases", "filter_value"])
    working = df[df["_execution_day"].notna()].copy()
    if working.empty:
        return pd.DataFrame(columns=["Execution Date", "Label", "Status", "Cases", "filter_value"])
    status_column = "_selected_tester_status" if "_selected_tester_status" in working.columns else "_normalized_status"
    trend = (
        working.groupby(["_execution_day", status_column], dropna=False)
        .size()
        .reset_index(name="Cases")
        .rename(columns={"_execution_day": "Execution Date", status_column: "Status"})
    )
    trend["Execution Date"] = pd.to_datetime(trend["Execution Date"])
    trend["Label"] = trend["Execution Date"].dt.strftime(FRONTEND_DATE_FORMAT).str.replace(r"^0", "", regex=True)
    trend["filter_value"] = trend["Execution Date"].dt.date.astype(str)
    return trend


def build_daily_execution_trend(df: pd.DataFrame) -> go.Figure:
    data = daily_execution_trend_dataframe(df)
    fig = px.bar(
        data,
        x="Label",
        y="Cases",
        color="Status",
        color_discrete_map=CHART_STATUS_COLOR_MAP,
        custom_data=["filter_value"],
        text="Cases",
    )
    fig.update_traces(
        opacity=CHART_BAR_OPACITY,
        textfont=dict(color="#f8fafc", size=11),
        marker_line=dict(color="rgba(255,255,255,0.08)", width=1),
        hovertemplate="%{x}: %{y} cases<extra></extra>",
    )
    fig.update_xaxes(title_text="", showgrid=False, type="category", categoryorder="array")
    fig.update_yaxes(title_text="Cases", gridcolor=CHART_GRID_COLOR)
    fig.update_layout(legend_traceorder="normal")
    return _theme_plot_layout(fig)


def plotly_chart_config(debug: bool = False) -> dict[str, bool]:
    return {"displayModeBar": bool(debug), "responsive": True}


def render_chart_or_empty(
    fig: go.Figure,
    data: pd.DataFrame,
    title: str,
    empty_message: str,
    icon: str | None = None,
    key: str | None = None,
    debug: bool = False,
) -> Any:
    render_html(f'<div class="uat-chart-heading">{_escape(title)}</div>')
    if not has_chart_data(data):
        render_empty_state(title, empty_message, icon or "-")
        return None
    return st.plotly_chart(
        fig,
        use_container_width=True,
        key=key,
        config=plotly_chart_config(debug),
    )


def extract_plotly_selection(selection_event: Any, field_name: str) -> str | None:
    if not selection_event:
        return None
    data = selection_event.to_dict() if hasattr(selection_event, "to_dict") else selection_event
    if not isinstance(data, dict):
        return None
    selection = data.get("selection", data)
    selection = selection.to_dict() if hasattr(selection, "to_dict") else selection
    if not isinstance(selection, dict):
        return None
    points = selection.get("points") or data.get("points") or []
    if not points:
        return None
    first = points[0].to_dict() if hasattr(points[0], "to_dict") else points[0]
    if not isinstance(first, dict):
        return None
    customdata = first.get("customdata")
    if isinstance(customdata, (list, tuple)) and customdata:
        return clean_text(customdata[0])
    if customdata is not None:
        return clean_text(customdata)
    for key in [field_name, "label", "x", "y"]:
        if first.get(key) is not None:
            return clean_text(first[key])
    return None


def set_chart_filter(field: str, value: str, label: str) -> None:
    st.session_state[CHART_FILTER_KEY] = {"field": field, "value": value, "label": label}


def clear_chart_filter() -> None:
    st.session_state.pop(CHART_FILTER_KEY, None)


def get_active_chart_filter() -> dict[str, str] | None:
    active_filter = st.session_state.get(CHART_FILTER_KEY)
    return active_filter if isinstance(active_filter, dict) else None


def apply_chart_filter(df: pd.DataFrame, chart_filter: dict[str, str] | None = None) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    active_filter = chart_filter or st.session_state.get(CHART_FILTER_KEY)
    if not active_filter:
        return df.copy()
    field = active_filter.get("field")
    value = active_filter.get("value")
    if not field or value is None or field not in df.columns:
        return df.copy()
    return df[df[field].apply(lambda cell: clean_text(cell) == clean_text(value))].copy()


def apply_table_search(df: pd.DataFrame, query: str) -> pd.DataFrame:
    if df is None or df.empty or not clean_text(query):
        return df.copy() if df is not None else pd.DataFrame()
    search_columns = [
        "_display_tc_id",
        "_normalized_tc_id",
        "test_case_id",
        "scenario",
        "module",
        "feature",
        "remarks",
        "_selected_remarks",
        "defect_reference",
        "_selected_defect_reference",
    ]
    available = [column for column in search_columns if column in df.columns]
    if not available:
        return df.copy()
    needle = clean_text(query).casefold()
    mask = pd.Series(False, index=df.index)
    for column in available:
        mask = mask | df[column].apply(lambda value: needle in clean_text(value).casefold())
    return df[mask].copy()


def apply_quick_case_filter(df: pd.DataFrame, filter_name: str) -> pd.DataFrame:
    if df is None or df.empty or filter_name == "All cases":
        return df.copy() if df is not None else pd.DataFrame()
    if filter_name == "Needs evidence":
        return find_missing_evidence(df)
    if filter_name == "Failed without defect":
        return find_failed_without_defects(df)
    if filter_name == "Blocked without remarks":
        return find_blocked_without_remarks(df)
    if filter_name == "No Run":
        if "_selected_tester_status" not in df.columns:
            return pd.DataFrame(columns=df.columns)
        return df[df["_selected_tester_status"] == "No Run"].copy()
    if filter_name == "Executed only":
        if "_selected_tester_status" not in df.columns:
            return pd.DataFrame(columns=df.columns)
        return df[df["_selected_tester_status"].isin(["Pass", "Fail", "Blocked"])].copy()
    if filter_name == "Open admin issues only":
        issue_indexes = set(find_missing_evidence(df).index)
        issue_indexes.update(find_failed_without_defects(df).index)
        issue_indexes.update(find_blocked_without_remarks(df).index)
        return df.loc[df.index.intersection(issue_indexes)].copy()
    return df.copy()


def _first_present(row: pd.Series, columns: list[str]) -> Any:
    for column in columns:
        if column in row.index and not is_blank(row.get(column)):
            return row.get(column)
    return ""


def get_clean_case_display_df(df: pd.DataFrame, debug: bool = False) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    if debug:
        return df.copy()
    rows: list[dict[str, Any]] = []
    for _idx, row in df.iterrows():
        rows.append(
            {
                "Row": _first_present(row, ["_row_number", "_excel_row_number"]),
                "Test Case ID": _first_present(row, ["_display_tc_id", "test_case_id", "_normalized_tc_id"]),
                "Normalized ID": _first_present(row, ["_normalized_tc_id"]),
                "Sprint": _first_present(row, ["sprint"]),
                "Epic": _first_present(row, ["module"]),
                "User Story": _first_present(row, ["feature"]),
                "Scenario": _first_present(row, ["scenario"]),
                "Status": _first_present(row, ["_selected_tester_status", "_normalized_status", "status"]),
                "Remarks": _first_present(row, ["_selected_remarks", "remarks"]),
                "Uploaded Evidence": _first_present(row, ["_uploaded_evidence_reference"]),
                "Evidence State": _first_present(row, ["_evidence_state"]),
                "Evidence Reference": _first_present(row, ["_selected_evidence_reference", "evidence_reference"]),
                "Defect Reference": _first_present(row, ["_selected_defect_reference", "defect_reference"]),
                "Execution Date": _first_present(row, ["_execution_day"]),
            }
        )
    display_df = pd.DataFrame(rows)
    for column in list(display_df.columns):
        if display_df[column].apply(is_blank).all():
            display_df = display_df.drop(columns=[column])
    return display_df


def case_table_column_config() -> dict[str, Any]:
    return {
        "Row": st.column_config.NumberColumn("Row", width="small"),
        "Test Case ID": st.column_config.TextColumn("Test Case ID", width="medium"),
        "Normalized ID": st.column_config.TextColumn("Normalized ID", width="small"),
        "Sprint": st.column_config.TextColumn("Sprint", width="small"),
        "Epic": st.column_config.TextColumn("Epic", width="medium"),
        "User Story": st.column_config.TextColumn("User Story", width="medium"),
        "Scenario": st.column_config.TextColumn("Scenario", width="large"),
        "Status": st.column_config.TextColumn("Status", width="small"),
        "Remarks": st.column_config.TextColumn("Remarks", width="large"),
        "Uploaded Evidence": st.column_config.TextColumn("Uploaded Evidence", width="medium"),
        "Evidence State": st.column_config.TextColumn("Evidence State", width="small"),
        "Evidence Reference": st.column_config.TextColumn("Evidence Reference", width="medium"),
        "Defect Reference": st.column_config.TextColumn("Defect Reference", width="medium"),
        "Execution Date": st.column_config.DateColumn(
            "Execution Date",
            format=STREAMLIT_FRONTEND_DATE_FORMAT,
            width="small",
        ),
    }


def render_evidence_status_counts(total: int, matched: int, unmatched: int, workbook_refs: int, missing: int) -> None:
    cards = [
        ("Uploaded files", total, "Files uploaded for audit", ACCENT_COLORS["info"]),
        ("Matched files", matched, "Filename ID matched workbook", STATUS_COLOR_MAP["Pass"]),
        ("Unmatched files", unmatched, "Needs filename or scope review", STATUS_COLOR_MAP["Fail"] if unmatched else ACCENT_COLORS["neutral"]),
        ("Evidence-required refs", workbook_refs, "Pass/Fail/Blocked cases in scope", ACCENT_COLORS["neutral"]),
        ("Missing evidence", missing, "Evidence-required cases missing proof", STATUS_COLOR_MAP["Missing Evidence"]),
    ]
    render_kpi_grid(cards)
