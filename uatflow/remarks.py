"""Rule-based QA remarks and defect draft generation."""

from __future__ import annotations

from typing import Any

import pandas as pd

from uatflow.normalizer import normalize_status
from uatflow.utils import clean_text, is_blank


def _get(row: pd.Series | dict[str, Any], key: str, default: str = "") -> str:
    value = row.get(key, default)
    return default if is_blank(value) else clean_text(value)


def _scenario(row: pd.Series | dict[str, Any]) -> str:
    return _get(row, "scenario") or _get(row, "test_case_id") or "the test scenario"


def generate_remark(row: pd.Series | dict[str, Any], status: str | None = None) -> str:
    """Generate a concise QA-ready remark for a selected test case."""
    selected_status = normalize_status(
        status
        or _get(row, "_selected_tester_status")
        or _get(row, "_normalized_status")
        or _get(row, "status")
    )
    scenario = _scenario(row)
    expected_result = _get(row, "expected_result", "Pending expected result")
    actual_result = _get(row, "actual_result", "Pending actual result")
    defect_reference = _get(row, "defect_reference", "Pending")

    has_evidence = bool(row.get("_has_evidence", False)) if hasattr(row, "get") else False
    evidence_sentence = "Evidence captured." if has_evidence else "Evidence pending."

    if selected_status == "Pass":
        return f"Verified successfully. {scenario} works as expected. {evidence_sentence}"
    if selected_status == "Fail":
        return (
            "Validation failed. "
            f"Expected: {expected_result}. "
            f"Actual: {actual_result}. "
            f"Defect reference: {defect_reference}."
        )
    if selected_status == "Blocked":
        blocker = actual_result if actual_result != "Pending actual result" else "Pending blocker details"
        return f"Execution blocked. Unable to validate {scenario}. Reason: {blocker}."
    if selected_status == "No Run":
        return "Not executed yet. Test case remains pending for execution."
    if selected_status == "Not Applicable":
        return "Marked as not applicable for the current test scope."
    if selected_status == "Deferred":
        return "Execution deferred. To be validated in a later test window."
    return "Status is not confirmed. Please update execution status before final reporting."


def suggest_severity(row: pd.Series | dict[str, Any]) -> str:
    """Suggest defect severity using simple QA domain rules."""
    text = " ".join(
        [
            _get(row, "module"),
            _get(row, "feature"),
            _get(row, "scenario"),
            _get(row, "actual_result"),
            _get(row, "expected_result"),
        ]
    ).casefold()

    high_terms = [
        "submission",
        "login",
        "payment",
        "card replacement",
        "replace credit card",
        "transfer",
        "critical business flow",
        "unable to proceed",
        "blocked from continuing",
    ]
    low_terms = ["cosmetic", "spacing", "typo", "alignment", "font", "colour", "color"]
    medium_terms = ["display", "masking", "label", "confirmation", "validation", "message"]

    if any(term in text for term in high_terms):
        return "High"
    if any(term in text for term in low_terms):
        return "Low"
    if any(term in text for term in medium_terms):
        return "Medium"
    return "Medium"


def generate_defect_draft(row: pd.Series | dict[str, Any]) -> dict[str, str]:
    """Generate a structured defect draft for failed cases."""
    scenario = _scenario(row)
    module = _get(row, "module", "Module")
    steps = _get(row, "steps", "Refer to the UAT test steps in the tracker.")
    expected_result = _get(row, "expected_result", "Expected result is pending in the tracker.")
    actual_result = _get(row, "actual_result", "Actual result requires update.")
    evidence = _get(row, "evidence_reference", "Evidence pending")

    return {
        "Defect title": f"{module}: {scenario}",
        "Description": f"During UAT execution, {scenario} did not meet the expected result.",
        "Steps to reproduce": steps,
        "Expected result": expected_result,
        "Actual result": actual_result,
        "Evidence": evidence,
        "Suggested severity": suggest_severity(row),
    }
