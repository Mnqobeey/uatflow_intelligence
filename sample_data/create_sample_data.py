"""Create a professional sample UAT workbook and evidence files for UATFlow Intelligence."""

from __future__ import annotations

import base64
import shutil
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from re import sub
from typing import Any

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation


ROOT = Path(__file__).resolve().parent
WORKBOOK_PATH = ROOT / "sample_uat_tracker.xlsx"
PROFESSIONAL_WORKBOOK_PATH = ROOT / "uatflow_professional_sprint_1_to_3_tracker.xlsx"
EVIDENCE_DIR = ROOT / "sample_evidence"

COUNTRY = "UG"
BUILD = "UAT-2026.05"
STATUSES = ["Pass", "Fail", "Blocked", "No Run", "Not Applicable", "Deferred"]
PRIORITIES = ["P1", "P2", "P3", "P4"]
DEVICES = ["WEB", "Android", "IOS", "Harmony"]
USERS_BY_DEVICE = {
    "WEB": ["Amina Ndlovu", "Kabelo Maseko", "Peter Dlamini"],
    "Android": ["Thando Mokoena", "Letho Khumalo", "Musa Patel"],
    "IOS": ["Sandeep Naidoo", "Priya Govender", "Letho Khumalo"],
    "Harmony": ["Nomsa Dube", "Thando Mokoena", "Sandeep Naidoo"],
}
ALL_USERS = sorted({user for users in USERS_BY_DEVICE.values() for user in users})

THEME = {
    "ink": "17202A",
    "muted": "64748B",
    "surface": "FFFFFF",
    "subtle": "F6F8FB",
    "border": "D9E2EC",
    "brand": "0F766E",
    "brand_dark": "134E4A",
    "accent": "2563EB",
    "danger": "DC2626",
    "warning": "F59E0B",
    "success": "16A34A",
}
STATUS_FILLS = {
    "Pass": "DCFCE7",
    "Fail": "FEE2E2",
    "Blocked": "FEF3C7",
    "No Run": "E2E8F0",
    "Not Applicable": "E0F2FE",
    "Deferred": "EDE9FE",
}
STATUS_FONTS = {
    "Pass": "166534",
    "Fail": "991B1B",
    "Blocked": "92400E",
    "No Run": "334155",
    "Not Applicable": "075985",
    "Deferred": "5B21B6",
}


BASE_COLUMNS = [
    "ID",
    "Sprint",
    "Epic",
    "User Story",
    "Test Scenario ID",
    "Test Scenario Name",
    "Test Case ID",
    "Test Case prerequisite",
    "Test Case Description",
    "Test Case steps",
    "Test data",
    "Expected Result",
    "Priority",
    "Risk",
    "Country",
    "Build",
]


def _device_columns() -> list[str]:
    columns: list[str] = []
    for device in DEVICES:
        columns.extend(
            [
                f"{device} Assignee",
                f"{device} Status",
                f"{device} Comment(s)",
                f"{device} Defect ID",
                f"{device} Execution Date",
                f"{device} Evidence Reference",
            ]
        )
    return columns


TRACKER_COLUMNS = BASE_COLUMNS + _device_columns()

SPRINT_BACKLOG = {
    1: [
        ("Accounts", "Account summary", "view linked account balances on landing"),
        ("Accounts", "Account summary", "open account quick actions from the summary tile"),
        ("Accounts", "Account summary", "refresh balances after profile switch"),
        ("Accounts", "Account details", "open CASA account details from summary"),
        ("Accounts", "Transaction history", "filter transaction history by date"),
        ("Accounts", "Transaction history", "export filtered transaction history"),
        ("Accounts", "Share account details", "share account details from quick actions"),
        ("Payments", "Once-off payment", "capture and approve once-off beneficiary payment"),
        ("Payments", "Once-off payment", "validate payment limit warning"),
        ("Payments", "Proof of payment", "download proof of payment after successful payment"),
        ("Cards", "Debit card controls", "temporarily block an active debit card"),
        ("Cards", "Cheque book request", "submit cheque book request with delivery option"),
        ("Profile", "Login", "login with valid credentials and land on dashboard"),
        ("Profile", "Forgot password", "request password reset link"),
        ("Transfers", "Own account transfer", "transfer between own accounts"),
        ("Notifications", "Alert preferences", "disable SMS account alerts"),
    ],
    2: [
        ("Deposits", "Download advice", "download fixed deposit advice as PDF"),
        ("Deposits", "Download advice", "download advice for matured deposit"),
        ("Deposits", "Maturity instruction", "update maturity instruction"),
        ("Deposits", "New fixed deposit", "open a new fixed deposit"),
        ("Deposits", "New fixed deposit", "validate minimum opening amount"),
        ("Beneficiaries", "Add beneficiary", "add new beneficiary and save"),
        ("Beneficiaries", "Add beneficiary", "approve new beneficiary with OTP"),
        ("Beneficiaries", "Edit beneficiary", "edit beneficiary reference"),
        ("Transfers", "Future dated transfer", "schedule future dated transfer"),
        ("Transfers", "Future dated transfer", "cancel a scheduled future transfer"),
        ("Transfers", "Limit validation", "validate amount above daily transfer limit"),
        ("Cards", "Card statement", "download latest card statement"),
        ("Cards", "Card PIN", "change card PIN from cards menu"),
        ("Settings", "Device management", "remove trusted device from profile"),
        ("Settings", "Contact details", "update mobile number and email address"),
        ("Security", "MFA prompt", "approve login with MFA prompt"),
    ],
    3: [
        ("Credit Card", "Apply for credit card", "start credit card application"),
        ("Credit Card", "Apply for credit card", "validate mandatory fields on application form"),
        ("Credit Card", "Apply for credit card", "submit application with eligible profile"),
        ("Credit Card", "Apply for credit card", "resume saved credit card application"),
        ("Credit Card", "Eligibility check", "validate pre-approved offer message"),
        ("Credit Card", "Replace credit card", "submit replace card request"),
        ("Credit Card", "Replace credit card", "validate delivery address for replacement card"),
        ("Credit Card", "Replace credit card", "cancel replacement request before submission"),
        ("Credit Card", "Credit card limit", "increase temporary card limit"),
        ("Credit Card", "Credit card limit", "validate temporary limit expiry date"),
        ("Credit Card", "Card repayment", "pay credit card bill"),
        ("Credit Card", "Card repayment", "schedule minimum card repayment"),
        ("Credit Card", "Card repayment", "download repayment confirmation"),
        ("Service Requests", "Account confirmation letter", "request account confirmation letter"),
        ("Service Requests", "Account confirmation letter", "validate delivery option warning"),
        ("Service Requests", "Tax certificate", "download tax certificate"),
        ("Settings", "Change language", "change preferred app language"),
        ("Settings", "Privacy mode", "enable privacy mode"),
        ("Settings", "Privacy mode", "disable privacy mode after balance reveal"),
        ("Settings", "Logout feedback", "submit feedback after logout"),
        ("Devices", "Authenticated devices", "view authenticated device list"),
        ("FX", "View FX rates", "view current foreign exchange rates"),
    ],
}

DATE_OFFSETS_BY_SPRINT = {
    1: [0, 0, 1, 2, 2, 2, 4, 5, 5, 8, 8, 8, 12, 13, 13, 16],
    2: [0, 1, 1, 1, 3, 3, 6, 6, 6, 7, 10, 10, 14, 14, 14, 17],
    3: [0, 0, 0, 1, 1, 3, 4, 4, 4, 6, 6, 9, 9, 9, 11, 13, 13, 14, 14, 14, 17, 18],
}


def _slug(value: str) -> str:
    cleaned = sub(r"[^A-Za-z0-9]+", "_", value).strip("_")
    return sub(r"_+", "_", cleaned)


def _status_for(sprint: int, row_number: int, device: str) -> str:
    device_offset = DEVICES.index(device)
    rotation = ["Pass", "Pass", "Fail", "Blocked", "No Run", "Not Applicable", "Deferred"]
    return rotation[(sprint + row_number + device_offset) % len(rotation)]


def _assignee_for(sprint: int, row_number: int, device: str) -> str:
    if device == "Android":
        return "Thando Mokoena"
    if device == "Harmony" and row_number in {2, 5, 8, 11}:
        return "Thando Mokoena"
    users = USERS_BY_DEVICE[device]
    return users[(sprint + row_number + DEVICES.index(device)) % len(users)]


def _comment_for(status: str, device: str, story: str) -> str:
    if status == "Pass":
        return f"{device} execution complete. Expected result observed for {story}."
    if status == "Fail":
        return f"{device} result differs from expected behaviour. Review issue details."
    if status == "Blocked":
        return f"{device} execution blocked by UAT data or environment dependency."
    if status == "No Run":
        return ""
    if status == "Deferred":
        return "Deferred to next execution window after dependency confirmation."
    return "Out of scope for this platform."


def _defect_for(status: str, sprint: int, row_number: int, device: str) -> str:
    if status != "Fail":
        return ""
    if (sprint + row_number + DEVICES.index(device)) % 3 == 0:
        return ""
    return f"DR-UAT-{sprint}{row_number:03d}-{device[:2].upper()}"


def _evidence_for(status: str, sprint: int, row_number: int, device: str) -> str:
    if status not in {"Pass", "Fail", "Blocked"}:
        return ""
    if (sprint + row_number + DEVICES.index(device)) % 2:
        return ""
    status_slug = status.lower().replace(" ", "_")
    return f"sample_evidence/Sprint{sprint}_TC_{row_number:03d}_{device.lower()}_{status_slug}.png"


def _execution_date_for(sprint: int, row_number: int, device: str, sprint_start: date) -> date:
    offsets = DATE_OFFSETS_BY_SPRINT[sprint]
    base_offset = offsets[(row_number - 1) % len(offsets)]
    device_shift = {"WEB": 0, "Android": 0, "IOS": 1, "Harmony": 2}[device]
    return sprint_start + timedelta(days=base_offset + device_shift)


def _test_steps(epic: str, story: str, scenario: str) -> str:
    return (
        f"1. Login to the Digital Revive UAT profile. "
        f"2. Navigate to {epic} > {story}. "
        f"3. Execute the scenario to {scenario}. "
        "4. Capture proof and record final result."
    )


def build_tracker_rows() -> dict[int, list[dict[str, Any]]]:
    rows_by_sprint: dict[int, list[dict[str, Any]]] = {}
    for sprint, items in SPRINT_BACKLOG.items():
        sprint_rows: list[dict[str, Any]] = []
        sprint_start = date(2026, 2, 3) + timedelta(days=(sprint - 1) * 31)
        for row_number, (epic, story, scenario) in enumerate(items, start=1):
            tc_id = f"Sprint{sprint}-TC-{row_number:03d}"
            scenario_id = f"TS_DR_{_slug(story)}_{row_number:03d}"
            row: dict[str, Any] = {
                "ID": tc_id,
                "Sprint": sprint,
                "Epic": epic,
                "User Story": story,
                "Test Scenario ID": scenario_id,
                "Test Scenario Name": f"Verify {story} functionality",
                "Test Case ID": tc_id,
                "Test Case prerequisite": "User has a valid UAT profile, seeded account data, and access to the target channel.",
                "Test Case Description": f"Verify user can {scenario}.",
                "Test Case steps": _test_steps(epic, story, scenario),
                "Test data": f"Profile: DEMO-{sprint}{row_number:03d}; Account set: SAFE-SAMPLE",
                "Expected Result": f"The user can {scenario} and the application displays the correct confirmation or validation message.",
                "Priority": PRIORITIES[(row_number + sprint) % len(PRIORITIES)],
                "Risk": ["High", "Medium", "Low"][(row_number + sprint) % 3],
                "Country": COUNTRY,
                "Build": BUILD,
            }
            for device in DEVICES:
                status = _status_for(sprint, row_number, device)
                execution_date = _execution_date_for(sprint, row_number, device, sprint_start)
                row[f"{device} Assignee"] = _assignee_for(sprint, row_number, device)
                row[f"{device} Status"] = status
                row[f"{device} Comment(s)"] = _comment_for(status, device, story)
                row[f"{device} Defect ID"] = _defect_for(status, sprint, row_number, device)
                row[f"{device} Execution Date"] = execution_date
                row[f"{device} Evidence Reference"] = _evidence_for(status, sprint, row_number, device)
            sprint_rows.append(row)
        rows_by_sprint[sprint] = sprint_rows
    return rows_by_sprint


def _style_title_cell(cell, size: int = 16) -> None:
    cell.font = Font(bold=True, color="FFFFFF", size=size)
    cell.fill = PatternFill("solid", fgColor=THEME["brand_dark"])
    cell.alignment = Alignment(vertical="center")


def _style_sheet_base(ws) -> None:
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A2"


def _apply_auto_filter(ws, end_row: int, end_col: int, start_row: int = 1) -> None:
    ws.auto_filter.ref = f"A{start_row}:{get_column_letter(end_col)}{end_row}"


def _apply_tracker_styles(ws, row_count: int) -> None:
    header_fill = PatternFill("solid", fgColor=THEME["ink"])
    header_font = Font(bold=True, color="FFFFFF", size=10)
    thin = Side(style="thin", color=THEME["border"])
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border

    widths = {
        "A": 17,
        "B": 9,
        "C": 18,
        "D": 24,
        "E": 22,
        "F": 28,
        "G": 18,
        "H": 34,
        "I": 42,
        "J": 46,
        "K": 24,
        "L": 44,
        "M": 10,
        "N": 10,
        "O": 10,
        "P": 13,
    }
    for column, width in widths.items():
        ws.column_dimensions[column].width = width
    for index in range(17, ws.max_column + 1):
        header = ws.cell(row=1, column=index).value or ""
        ws.column_dimensions[get_column_letter(index)].width = 16 if "Comment" not in str(header) else 32

    for row in ws.iter_rows(min_row=2, max_row=row_count + 1, max_col=ws.max_column):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = border
            if cell.column in {21, 27, 33, 39}:
                cell.number_format = "dd/mm/yyyy"

    for row_index in range(2, row_count + 2):
        ws.row_dimensions[row_index].height = 42
        if row_index % 2 == 0:
            for cell in ws[row_index]:
                cell.fill = PatternFill("solid", fgColor=THEME["subtle"])

    status_validation = DataValidation(type="list", formula1=f'"{",".join(STATUSES)}"', allow_blank=True)
    user_validation = DataValidation(type="list", formula1=f'"{",".join(ALL_USERS)}"', allow_blank=True)
    ws.add_data_validation(status_validation)
    ws.add_data_validation(user_validation)

    for column_index, header in enumerate(TRACKER_COLUMNS, start=1):
        letter = get_column_letter(column_index)
        data_range = f"{letter}2:{letter}{row_count + 1}"
        if str(header).endswith("Status"):
            status_validation.add(data_range)
            for status, fill in STATUS_FILLS.items():
                ws.conditional_formatting.add(
                    data_range,
                    FormulaRule(
                        formula=[f'{letter}2="{status}"'],
                        fill=PatternFill("solid", fgColor=fill),
                        font=Font(bold=True, color=STATUS_FONTS[status]),
                    ),
                )
        elif str(header).endswith("Assignee"):
            user_validation.add(data_range)


def _apply_simple_table_styles(ws, date_headers: set[str] | None = None) -> None:
    date_headers = date_headers or set()
    header_fill = PatternFill("solid", fgColor=THEME["ink"])
    header_font = Font(bold=True, color="FFFFFF", size=10)
    thin = Side(style="thin", color=THEME["border"])
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border

    status_columns: list[str] = []
    for column_index, cell in enumerate(ws[1], start=1):
        letter = get_column_letter(column_index)
        header = str(cell.value or "")
        ws.column_dimensions[letter].width = 16 if "Comment" not in header and "Description" not in header else 42
        if header in date_headers or "Date" in header:
            for row_index in range(2, ws.max_row + 1):
                ws.cell(row=row_index, column=column_index).number_format = "dd/mm/yyyy"
        if "Status" in header:
            status_columns.append(letter)

    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, max_col=ws.max_column):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = border

    for letter in status_columns:
        data_range = f"{letter}2:{letter}{ws.max_row}"
        for status, fill in STATUS_FILLS.items():
            ws.conditional_formatting.add(
                data_range,
                FormulaRule(
                    formula=[f'{letter}2="{status}"'],
                    fill=PatternFill("solid", fgColor=fill),
                    font=Font(bold=True, color=STATUS_FONTS[status]),
                ),
            )


def _write_tracker_sheet(wb: Workbook, sheet_name: str, rows: list[dict[str, Any]], tab_color: str) -> None:
    ws = wb.create_sheet(sheet_name)
    ws.sheet_properties.tabColor = tab_color
    _style_sheet_base(ws)
    ws.append(TRACKER_COLUMNS)
    for row in rows:
        ws.append([row.get(column, "") for column in TRACKER_COLUMNS])
    _apply_tracker_styles(ws, len(rows))
    _apply_auto_filter(ws, len(rows) + 1, len(TRACKER_COLUMNS))


def _status_counts(rows_by_sprint: dict[int, list[dict[str, Any]]]) -> dict[int, Counter[str]]:
    counts: dict[int, Counter[str]] = {}
    for sprint, rows in rows_by_sprint.items():
        counter: Counter[str] = Counter()
        for row in rows:
            for device in DEVICES:
                counter[str(row[f"{device} Status"])] += 1
        counts[sprint] = counter
    return counts


def _device_counts(rows_by_sprint: dict[int, list[dict[str, Any]]]) -> dict[int, dict[str, int]]:
    counts: dict[int, dict[str, int]] = {}
    for sprint, rows in rows_by_sprint.items():
        counts[sprint] = {device: sum(1 for row in rows if row.get(f"{device} Assignee")) for device in DEVICES}
    return counts


def _write_daily_coverage(wb: Workbook, rows_by_sprint: dict[int, list[dict[str, Any]]]) -> None:
    ws = wb.create_sheet("Daily Coverage")
    ws.sheet_properties.tabColor = THEME["accent"]
    headers = ["Date", "Country", "Channel", "Platform", "User Journey", "Test Case ID", "Status", "Owner", "Defect ID", "Priority", "Notes"]
    ws.append(headers)
    for sprint, rows in rows_by_sprint.items():
        for row in rows:
            for device in DEVICES:
                status = row[f"{device} Status"]
                ws.append(
                    [
                        row[f"{device} Execution Date"],
                        COUNTRY,
                        "UI (Web)" if device == "WEB" else "Mobile",
                        "iOS" if device == "IOS" else device,
                        row["User Story"],
                        row["Test Case ID"],
                        status,
                        row[f"{device} Assignee"],
                        row[f"{device} Defect ID"],
                        row["Priority"],
                        row[f"{device} Comment(s)"],
                    ]
                )
    _style_sheet_base(ws)
    _apply_simple_table_styles(ws, {"Date"})
    _apply_auto_filter(ws, ws.max_row, len(headers))


def _write_channel_summary(wb: Workbook, rows_by_sprint: dict[int, list[dict[str, Any]]]) -> None:
    ws = wb.create_sheet("Channel Summary")
    ws.sheet_properties.tabColor = "475569"
    headers = ["Sprint", "Platform", "Assigned", "Pass", "Fail", "Blocked", "No Run", "Executed", "Pass %"]
    ws.append(headers)
    for sprint, rows in rows_by_sprint.items():
        for device in DEVICES:
            statuses = Counter(str(row[f"{device} Status"]) for row in rows)
            executed = statuses["Pass"] + statuses["Fail"] + statuses["Blocked"]
            pass_pct = statuses["Pass"] / executed if executed else 0
            ws.append([sprint, device, len(rows), statuses["Pass"], statuses["Fail"], statuses["Blocked"], statuses["No Run"], executed, pass_pct])
    _style_sheet_base(ws)
    for cell in ws[1]:
        cell.fill = PatternFill("solid", fgColor=THEME["ink"])
        cell.font = Font(bold=True, color="FFFFFF")
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        row[-1].number_format = "0.0%"
    _apply_auto_filter(ws, ws.max_row, len(headers))
    for column in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(column)].width = 14


def _write_individual_tracker(wb: Workbook, rows_by_sprint: dict[int, list[dict[str, Any]]]) -> None:
    ws = wb.create_sheet("Individual Tracker")
    ws.sheet_properties.tabColor = "7C3AED"
    headers = ["Tester", "Sprint", "Platform", "Assigned", "Executed", "No Run", "Passed", "Failed", "Blocked", "NA", "Deferred"]
    ws.append(headers)
    tracker: dict[tuple[str, int, str], Counter[str]] = defaultdict(Counter)
    for sprint, rows in rows_by_sprint.items():
        for row in rows:
            for device in DEVICES:
                key = (row[f"{device} Assignee"], sprint, device)
                tracker[key][row[f"{device} Status"]] += 1
    for (tester, sprint, device), counts in sorted(tracker.items()):
        assigned = sum(counts.values())
        executed = counts["Pass"] + counts["Fail"] + counts["Blocked"]
        ws.append(
            [
                tester,
                sprint,
                device,
                assigned,
                executed,
                counts["No Run"],
                counts["Pass"],
                counts["Fail"],
                counts["Blocked"],
                counts["Not Applicable"],
                counts["Deferred"],
            ]
        )
    _style_sheet_base(ws)
    for cell in ws[1]:
        cell.fill = PatternFill("solid", fgColor=THEME["ink"])
        cell.font = Font(bold=True, color="FFFFFF")
    _apply_auto_filter(ws, ws.max_row, len(headers))
    for column in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(column)].width = 15


def _write_defects(wb: Workbook, rows_by_sprint: dict[int, list[dict[str, Any]]]) -> None:
    ws = wb.create_sheet("Defects")
    ws.sheet_properties.tabColor = THEME["danger"]
    headers = [
        "Test case ID",
        "Issue Description",
        "Country",
        "Platform",
        "Priority",
        "Severity",
        "Assigned To",
        "Defect status",
        "Date Reported",
        "Defect Raised by",
        "Closure Date",
        "Comment",
    ]
    ws.append(headers)
    for _sprint, rows in rows_by_sprint.items():
        for row in rows:
            for device in DEVICES:
                defect_id = row[f"{device} Defect ID"]
                if not defect_id:
                    continue
                ws.append(
                    [
                        row["Test Case ID"],
                        f"{defect_id}: {row[f'{device} Comment(s)']}",
                        COUNTRY,
                        device,
                        row["Priority"],
                        "High" if row["Priority"] in {"P1", "P2"} else "Medium",
                        row[f"{device} Assignee"],
                        "Ready for retest" if row["Priority"] == "P1" else "Open",
                        row[f"{device} Execution Date"],
                        row[f"{device} Assignee"],
                        "",
                        "Sample defect record for tracker validation.",
                    ]
                )
    _style_sheet_base(ws)
    _apply_simple_table_styles(ws, {"Date Reported", "Closure Date"})
    _apply_auto_filter(ws, ws.max_row, len(headers))


def _write_lists(wb: Workbook) -> None:
    ws = wb.create_sheet("_Lists")
    ws.sheet_properties.tabColor = "94A3B8"
    ws.append(["Statuses", "Priorities", "Platforms", "Users"])
    max_rows = max(len(STATUSES), len(PRIORITIES), len(DEVICES), len(ALL_USERS))
    for index in range(max_rows):
        ws.append(
            [
                STATUSES[index] if index < len(STATUSES) else "",
                PRIORITIES[index] if index < len(PRIORITIES) else "",
                DEVICES[index] if index < len(DEVICES) else "",
                ALL_USERS[index] if index < len(ALL_USERS) else "",
            ]
        )
    for cell in ws[1]:
        cell.fill = PatternFill("solid", fgColor=THEME["ink"])
        cell.font = Font(bold=True, color="FFFFFF")
    for column in range(1, 5):
        ws.column_dimensions[get_column_letter(column)].width = 22
    ws.sheet_state = "hidden"


def create_workbook(path: Path = WORKBOOK_PATH) -> Path:
    rows_by_sprint = build_tracker_rows()
    wb = Workbook()
    wb.remove(wb.active)
    _write_tracker_sheet(wb, "UG-Test Cases_Sprint_1", rows_by_sprint[1], THEME["brand"])
    _write_tracker_sheet(wb, "UG-Test Cases_Sprint_2", rows_by_sprint[2], THEME["accent"])
    _write_tracker_sheet(wb, "UG-Test Cases_Sprint_3", rows_by_sprint[3], "7C3AED")
    _write_daily_coverage(wb, rows_by_sprint)
    _write_channel_summary(wb, rows_by_sprint)
    _write_individual_tracker(wb, rows_by_sprint)
    _write_defects(wb, rows_by_sprint)
    _write_lists(wb)
    wb.save(path)
    return path


def create_evidence_files(rows_by_sprint: dict[int, list[dict[str, Any]]] | None = None) -> None:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    for existing_file in EVIDENCE_DIR.iterdir():
        if existing_file.is_file():
            existing_file.unlink()

    png_bytes = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
    )
    tracker_rows = rows_by_sprint or build_tracker_rows()
    filenames: list[str] = []
    for sprint in sorted(tracker_rows, reverse=True):
        rows = tracker_rows[sprint]
        for row in rows:
            for device in ["Android", "Harmony"]:
                reference = str(row.get(f"{device} Evidence Reference") or "")
                if reference:
                    filenames.append(Path(reference).name)

    filenames = list(dict.fromkeys(filenames))[:12] + ["Unmatched_TC_999.png"]
    for filename in filenames:
        (EVIDENCE_DIR / filename).write_bytes(png_bytes)


def main() -> None:
    rows_by_sprint = build_tracker_rows()
    workbook_path = create_workbook(WORKBOOK_PATH)
    shutil.copyfile(workbook_path, PROFESSIONAL_WORKBOOK_PATH)
    create_evidence_files(rows_by_sprint)
    print(f"Created {workbook_path}")
    print(f"Created {PROFESSIONAL_WORKBOOK_PATH}")
    print(f"Created sample evidence files in {EVIDENCE_DIR}")


if __name__ == "__main__":
    main()
