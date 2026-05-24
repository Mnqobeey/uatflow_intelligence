# UATFlow Intelligence

UATFlow Intelligence is a local QA productivity tool that helps testers reduce manual UAT administration by tracking execution progress, detecting missing evidence, and generating reporting outputs from Excel-based UAT trackers.

## Problem It Solves

UAT execution is often managed in Excel trackers with varying column names, tester-specific status columns, evidence references, remarks, and defect references. UATFlow Intelligence turns those trackers into a local dashboard so a tester can quickly understand assigned work, execution status, missing evidence, open defect admin, and daily reporting notes.

## Features

- Upload a `.xlsx` UAT tracker and select the relevant sheet.
- Infer flexible column mappings from common UAT tracker headers.
- Detect tester-specific status columns such as `Thando`, `Thando Status`, or `Status - Thando`.
- Use tester-specific status values ahead of generic `Status` when available.
- Preserve original workbook columns and add normalized helper columns for analysis.
- Calculate dashboard metrics, status breakdowns, missing evidence, failed cases without defects, and blocked cases without remarks.
- Match uploaded evidence filenames to test case IDs.
- Suggest clean evidence filenames without renaming files automatically.
- Generate professional QA remarks and defect drafts using rule-based templates.
- Generate a copy-ready daily UAT report.
- Export filtered cases, audit CSVs, daily TXT reports, and a multi-sheet Excel report.

## Screenshots

![Dashboard](docs/screenshots/dashboard.png)

![My Test Cases](docs/screenshots/my-test-cases.png)

![Evidence Pack](docs/screenshots/evidence-pack.png)

## Setup

```powershell
cd uatflow_intelligence
pip install -r requirements.txt
```

## Run The App

```powershell
streamlit run app.py
```

Then upload:

```text
sample_data/sample_uat_tracker.xlsx
```

The same generated workbook is also available as:

```text
sample_data/uatflow_professional_sprint_1_to_3_tracker.xlsx
```

Use tester name:

```text
Thando
```

Use channel:

```text
Android
```

## Run Tests

```powershell
pytest
```

## Generate Sample Data

The repository includes a script that creates representative sample data only:

```powershell
python sample_data/create_sample_data.py
```

This creates:

- `sample_data/sample_uat_tracker.xlsx`
- `sample_data/uatflow_professional_sprint_1_to_3_tracker.xlsx`
- `sample_data/sample_evidence/*.png`

## Expected Workbook Columns

The app works best with columns similar to:

- Sprint
- Module / Area
- Feature / Sub-feature
- Test Scenario
- Test Suite ID
- Test Case ID
- Preconditions
- Test Steps
- Test Data
- Expected Result
- Actual Result
- Tester / Assigned To
- Status
- Remarks
- Evidence Reference
- Defect Reference

It also supports tester-specific columns such as:

- Thando
- Thando Status
- Status - Thando
- Thando Execution Status

And platform-specific tracker groups such as:

- Android Assignee
- Android Status
- Android Comment(s)
- Android Defect ID
- Android Execution Date
- Android Evidence Reference

## Column Mapping

UATFlow Intelligence uses synonym-based column mapping. It normalizes case, spaces, punctuation, underscores, and hyphens before matching workbook headers to canonical fields such as `test_case_id`, `expected_result`, `status`, `remarks`, and `evidence_reference`.

Unmapped columns are preserved. The app shows mapping diagnostics so users can review detected fields, missing fields, raw columns used, and unmapped columns before relying on the dashboard.

## Status Precedence

If a tester-specific status column exists for the selected tester, that value takes precedence over the generic `Status` column.

Example:

```text
Status = No Run
Thando = Pass
```

For tester `Thando`, UATFlow Intelligence uses `Pass` as `_selected_tester_status`. The raw `Status` and raw `Thando` values remain visible.

## Missing Evidence Logic

Missing evidence is calculated only for statuses where evidence is expected:

- Pass
- Fail
- Blocked

No Run, Not Applicable, Deferred, and Unknown cases are not counted as missing evidence.

## Evidence Matching

Evidence files are matched by extracting test case IDs from filenames. For example:

```text
Sprint5_TC_064_pass.png
```

matches tracker values such as:

```text
Sprint 5_TC_064
Sprint5-TC-064
TC_064
```

Files are not renamed automatically. The Evidence Audit export includes suggested clean filenames for review.
