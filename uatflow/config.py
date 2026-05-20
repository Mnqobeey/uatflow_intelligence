"""Shared configuration for UATFlow Intelligence."""

CANONICAL_COLUMNS = [
    "sprint",
    "module",
    "feature",
    "scenario",
    "suite_id",
    "test_case_id",
    "preconditions",
    "steps",
    "test_data",
    "expected_result",
    "actual_result",
    "tester",
    "status",
    "remarks",
    "evidence_reference",
    "defect_reference",
    "execution_date",
    "planned_date",
    "updated_date",
]

CANONICAL_STATUSES = [
    "Pass",
    "Fail",
    "Blocked",
    "No Run",
    "Not Applicable",
    "Deferred",
    "Unknown",
]

EVIDENCE_REQUIRED_STATUSES = {"Pass", "Fail", "Blocked"}

EVIDENCE_EXTENSIONS = ["png", "jpg", "jpeg", "pdf", "docx", "xlsx", "txt"]

MAIN_NAVIGATION = ["Dashboard", "My Test Cases", "Evidence Pack"]

SYSTEM_DATE_FORMAT = "%d/%m/%Y"
FRONTEND_DATE_FORMAT = "%d %B %Y"
STREAMLIT_DATE_INPUT_FORMAT = "DD/MM/YYYY"
STREAMLIT_FRONTEND_DATE_FORMAT = "D MMMM YYYY"

STATUS_COLOR_MAP = {
    "Pass": "#16a34a",
    "Fail": "#dc2626",
    "Blocked": "#f59e0b",
    "No Run": "#64748b",
    "Not Applicable": "#7891a6",
    "Deferred": "#7c3aed",
    "Unknown": "#9ca3af",
    "Missing Evidence": "#ea580c",
}
