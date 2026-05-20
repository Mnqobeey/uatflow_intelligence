"""Dashboard metrics and audit queries."""

from __future__ import annotations

import pandas as pd

from uatflow.config import CANONICAL_STATUSES
from uatflow.normalizer import normalize_status, requires_evidence
from uatflow.utils import clean_text, is_blank


def _status_series(df: pd.DataFrame) -> pd.Series:
    if df is None or df.empty:
        return pd.Series(dtype="object")
    if "_selected_tester_status" in df.columns:
        return df["_selected_tester_status"].apply(normalize_status)
    if "_normalized_status" in df.columns:
        return df["_normalized_status"].apply(normalize_status)
    if "status" in df.columns:
        return df["status"].apply(normalize_status)
    return pd.Series(["Unknown"] * len(df), index=df.index)


def calculate_status_counts(df: pd.DataFrame) -> dict[str, int]:
    """Return canonical status counts without failing on missing columns."""
    statuses = _status_series(df)
    counts = statuses.value_counts().to_dict()
    return {status: int(counts.get(status, 0)) for status in CANONICAL_STATUSES}


def _blank_mask(df: pd.DataFrame, column_name: str) -> pd.Series:
    if column_name not in df.columns:
        return pd.Series([True] * len(df), index=df.index)
    return df[column_name].apply(is_blank)


def find_missing_evidence(df: pd.DataFrame) -> pd.DataFrame:
    """Rows where uploaded evidence is required but not confirmed."""
    if df is None or df.empty:
        return pd.DataFrame()

    if "_missing_evidence" in df.columns:
        return df[df["_missing_evidence"].astype(bool)].copy()

    statuses = _status_series(df)
    if "_has_evidence" in df.columns:
        has_evidence = df["_has_evidence"].fillna(False).astype(bool)
    else:
        has_evidence = pd.Series(False, index=df.index)
    return df[statuses.apply(requires_evidence) & ~has_evidence].copy()


def find_failed_without_defects(df: pd.DataFrame) -> pd.DataFrame:
    """Rows with failed selected status and no defect reference."""
    if df is None or df.empty:
        return pd.DataFrame()
    statuses = _status_series(df)
    if "_has_defect" in df.columns:
        defect_blank = ~df["_has_defect"].astype(bool)
    else:
        defect_blank = _blank_mask(df, "defect_reference")
    return df[(statuses == "Fail") & defect_blank].copy()


def find_blocked_without_remarks(df: pd.DataFrame) -> pd.DataFrame:
    """Rows with blocked selected status and no useful remarks."""
    if df is None or df.empty:
        return pd.DataFrame()
    statuses = _status_series(df)
    if "_selected_remarks" in df.columns:
        remarks_blank = df["_selected_remarks"].apply(is_blank)
    else:
        remarks_blank = _blank_mask(df, "remarks")
    return df[(statuses == "Blocked") & remarks_blank].copy()


def calculate_summary_metrics(df: pd.DataFrame) -> dict[str, int]:
    """Calculate dashboard metrics from the selected tracker view."""
    total_cases = 0 if df is None else len(df)
    assigned_cases = (
        int(df["_is_assigned_to_selected_tester"].sum())
        if df is not None and "_is_assigned_to_selected_tester" in df.columns
        else total_cases
    )
    status_counts = calculate_status_counts(df)

    summary = {
        "Total cases": total_cases,
        "My assigned cases": assigned_cases,
        "Missing evidence": len(find_missing_evidence(df)),
        "Failed without defect reference": len(find_failed_without_defects(df)),
        "Blocked without remarks": len(find_blocked_without_remarks(df)),
        "No Run cases": status_counts.get("No Run", 0),
    }
    summary.update(status_counts)
    return summary


def calculate_progress_metrics(df: pd.DataFrame) -> dict[str, float | int]:
    """Calculate executive progress KPIs from the selected tracker view."""
    total_cases = 0 if df is None else len(df)
    assigned_cases = (
        int(df["_is_assigned_to_selected_tester"].sum())
        if df is not None and "_is_assigned_to_selected_tester" in df.columns
        else total_cases
    )
    status_counts = calculate_status_counts(df)
    executed = status_counts.get("Pass", 0) + status_counts.get("Fail", 0) + status_counts.get("Blocked", 0)
    execution_progress_pct = (executed / assigned_cases * 100) if assigned_cases else 0.0

    if df is None or df.empty:
        evidence_required = 0
        evidence_ready = 0
    elif "_requires_evidence" in df.columns:
        required_mask = df["_requires_evidence"].astype(bool)
        evidence_required = int(required_mask.sum())
        if "_has_evidence" in df.columns:
            evidence_ready = int((required_mask & df["_has_evidence"].astype(bool)).sum())
        else:
            evidence_ready = 0
    else:
        statuses = _status_series(df)
        required_mask = statuses.apply(requires_evidence)
        evidence_required = int(required_mask.sum())
        if "_has_evidence" in df.columns:
            evidence_ready = int((required_mask & df["_has_evidence"].fillna(False).astype(bool)).sum())
        else:
            evidence_ready = 0

    evidence_readiness_pct = (evidence_ready / evidence_required * 100) if evidence_required else 0.0

    return {
        "executed": executed,
        "assigned_cases": assigned_cases,
        "execution_progress_pct": round(execution_progress_pct, 1),
        "evidence_required": evidence_required,
        "evidence_ready": evidence_ready,
        "evidence_readiness_pct": round(evidence_readiness_pct, 1),
    }


def cases_by_column(df: pd.DataFrame, column_name: str) -> pd.DataFrame:
    """Return case counts by a column, or an empty dataframe if unavailable."""
    if df is None or df.empty or column_name not in df.columns:
        return pd.DataFrame(columns=[column_name, "Cases"])

    grouped = (
        df[column_name]
        .apply(lambda value: clean_text(value) or "Unspecified")
        .value_counts(dropna=False)
        .rename_axis(column_name)
        .reset_index(name="Cases")
    )
    return grouped


def failed_cases_by_module(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty or "module" not in df.columns:
        return pd.DataFrame(columns=["module", "Cases"])
    failed = df[_status_series(df) == "Fail"]
    return cases_by_column(failed, "module")


def missing_evidence_by_module(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty or "module" not in df.columns:
        return pd.DataFrame(columns=["module", "Cases"])
    return cases_by_column(find_missing_evidence(df), "module")


def failed_cases_by_feature(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty or "feature" not in df.columns:
        return pd.DataFrame(columns=["feature", "Cases"])
    failed = df[_status_series(df) == "Fail"]
    return cases_by_column(failed, "feature")


def blocked_cases_by_feature(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty or "feature" not in df.columns:
        return pd.DataFrame(columns=["feature", "Cases"])
    blocked = df[_status_series(df) == "Blocked"]
    return cases_by_column(blocked, "feature")

