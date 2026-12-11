# UATFlow Intelligence

[![CI](https://github.com/Mnqobeey/uatflow_intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/Mnqobeey/uatflow_intelligence/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.56-FF4B4B?logo=streamlit&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-3.0-150458?logo=pandas&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A QA operations dashboard for teams that run user acceptance testing (UAT) from Excel trackers. It reads a tracker as it is, even with inconsistent headers, merged header rows or mixed date formats. It then shows progress, flags missing evidence and builds the daily report and evidence pack that testers usually put together by hand.

**Live demo:** [uatflow-intelligence.streamlit.app](https://uatflow-intelligence.streamlit.app). Try it with the [sample tracker](https://github.com/Mnqobeey/uatflow_intelligence/raw/main/sample_data/sample_uat_tracker.xlsx), using tester **Avery** on platform **Android**. The app may take a few seconds to wake up.

## Why it exists

Excel UAT trackers are everywhere, but no two look alike. Reporting on them means hours of filtering, cross-checking screenshots against test case IDs and rewriting status notes. UATFlow automates that reporting while leaving the tracker itself untouched.

## Features

- **Robust workbook loading.** Detects the header row, handles two-level headers and makes duplicate column names unique.
- **Column inference.** Maps varied headings such as *TC ID*, *Case ID* or *Test Cycle* to a canonical schema, with diagnostics showing how each column was matched.
- **Normalisation.** Standardises statuses (Pass, Fail, Blocked, No Run, and so on), tester names, channels and mixed date formats.
- **Progress metrics.** Execution and pass rates by status, tester, sprint and platform.
- **Quality gates.** Flags failed cases without a defect reference, blocked cases without remarks and executed cases without evidence.
- **Evidence matching.** Pairs screenshot files with test case IDs by filename and proposes consistent, sprint-aware names.
- **Evidence packs.** Exports a renamed evidence ZIP and a structured Word (`.docx`) evidence document.
- **Reporting helpers.** Drafts daily status remarks, suggests defect severity and builds defect report outlines.

## Screenshots

![Dashboard](docs/screenshots/dashboard.png)

![My Test Cases](docs/screenshots/my-test-cases.png)

![Evidence Pack](docs/screenshots/evidence-pack.png)

## Architecture

The Streamlit UI (`app.py`, `uatflow/ui.py`) is a thin layer. All parsing and business rules live in plain Python modules that can be tested on their own:

| Module | Responsibility |
| --- | --- |
| `workbook_loader.py` | Reads `.xlsx` files, detects header rows and flattens multi-row headers |
| `column_mapping.py` | Scores raw column names against synonym lists to infer the canonical schema |
| `normalizer.py` | Cleans statuses, dates, testers and channels, and filters assigned cases |
| `metrics.py` | Status counts, progress percentages and quality-gate checks |
| `evidence.py` | Extracts test case IDs from filenames and matches evidence to rows |
| `evidence_pack.py` | Sprint inference, evidence renaming and ZIP export |
| `docx_pack.py`, `structured_evidence_docs.py` | Builds Word evidence documents |
| `remarks.py` | Status remarks, severity suggestions and defect drafts |
| `config.py` | Canonical statuses, navigation and date formats |

## Getting started

```bash
pip install -r requirements.txt
streamlit run app.py
```

Then upload the sample tracker `sample_data/sample_uat_tracker.xlsx` and choose tester **Avery** on platform **Android**.

To regenerate the sample data:

```bash
python sample_data/create_sample_data.py
```

## Testing

```bash
pytest
```

The test suite covers workbook loading, column mapping, normalisation, metrics, evidence matching, document generation and UI helpers. It runs on every push through GitHub Actions.

## Data privacy

All processing runs locally and nothing is sent to an external service. The repository contains only generated sample data. Real trackers, evidence and generated reports are excluded by `.gitignore`.

## License

[MIT](LICENSE)
