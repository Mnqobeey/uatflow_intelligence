# UATFlow Intelligence

UATFlow Intelligence is a local dashboard for testers who manage UAT work in Excel.

It helps you see what is assigned, what has passed or failed, what still needs evidence, and what can be copied into daily QA reporting.

## What It Does

- Opens an Excel UAT tracker.
- Shows progress by status, tester, sprint, and platform.
- Highlights missing evidence and incomplete notes.
- Matches evidence files to test case IDs.
- Creates daily report notes and export files.
- Includes safe sample data for trying the app without a real project tracker.

## Screenshots

![Dashboard](docs/screenshots/dashboard.png)

![My Test Cases](docs/screenshots/my-test-cases.png)

![Evidence Pack](docs/screenshots/evidence-pack.png)

## Run Locally

```powershell
cd uatflow_intelligence
pip install -r requirements.txt
streamlit run app.py
```

Then upload the sample tracker:

```text
sample_data/sample_uat_tracker.xlsx
```

Use this sample tester and platform:

```text
Tester: Avery
Platform: Android
```

## Sample Data

The repository includes generated sample trackers and evidence images. They are demo files only and do not contain a real client tracker.

```powershell
python sample_data/create_sample_data.py
```

## Run Tests

```powershell
pytest
```

## Privacy

Keep real project trackers, evidence packs, generated reports, and local Streamlit secrets out of Git. The `.gitignore` file is set up for that workflow.
