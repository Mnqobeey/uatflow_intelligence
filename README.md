# UATFlow Intelligence

UATFlow Intelligence is a local Streamlit tool for reviewing Excel-based UAT trackers. It helps QA teams see execution progress, evidence gaps, failed cases without defect references, and daily reporting notes from one dashboard.

## What It Does

- Upload and review `.xlsx` UAT tracker files locally.
- Detect common tracker columns, including tester-specific status columns.
- Filter by tester, sheet, platform, epic, user story, status, and date range.
- Match uploaded evidence files to test case IDs.
- Export filtered case lists, audit files, daily reports, and evidence pack outputs.

## Setup

```powershell
pip install -r requirements.txt
```

## Run

```powershell
streamlit run app.py
```

Open the Streamlit URL, upload your tracker, enter the tester name, and apply the filters.

## Tests

```powershell
pytest
```

## Data Safety

Do not commit client workbooks, screenshots, generated evidence packs, logs, or local storage. The repository is configured to ignore those files by default.
