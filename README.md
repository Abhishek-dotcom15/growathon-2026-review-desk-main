# Review Desk

**Growathon 2026 · Problem 4 · AI Customer Feedback Analyzer**

[Open the app](https://growathon-2026-review-desk.vercel.app) · [Read the submission PDF](docs/Review-Desk-Submission.pdf) · [Watch the 91-second demo](https://growathon-2026-review-desk.vercel.app/demo/review-desk-demo.mp4) · [Check the test results](TESTING.md)

A customer likes the mug but waited nine days for it. Which team should act? Review Desk separates the two opinions, counts how often other reviews mention the problem, and produces an improvement report. Each priority names a suggested owner, a first check and a measure to track.

![Review R01 in the public app. The agent identifies praise for the mug and a complaint about delivery in the same sentence.](docs/mixed-review.png)

## Try it in a minute

1. Open the app and select **Explore sample report**. The eight synthetic rows include one duplicate and one blank review. Six reach analysis.
2. On **Delivery**, choose **View 3 supporting reviews**. Check R01, R02 and R06. Select **Back to Delivery priority** and open R04 to see an on-time delivery.
3. Choose **Download report**. The Markdown file includes the evidence, a proposed investigation and the baseline of three delivery complaints in six reviews.
4. To change the input, choose **New analysis → Choose CSV**, upload the second sample and select **Analyze reviews**. [Download the CSV with one extra review](https://raw.githubusercontent.com/Immortal-CyberGuy/growathon-2026-review-desk/main/data/homeware-with-refund.csv)

**Did delivery improve?** Its share fell from 50% to 42.9%, but the same three complaints remain. The seventh review praises the packing and reports an overdue refund. The report gives the returns lead a new task and keeps the original delivery evidence visible.

## How the agent works

- **Read the batch.** The importer validates UTF-8 CSV, handles duplicate IDs and masks common email addresses and phone numbers. A batch can contain up to 50 rows, 2,000 characters per review and 1 MiB in total.
- **Interpret each opinion.** Language rules and a supervised nearest-neighbor model trained on English and Spanish examples assign a topic and polarity to each observation. A validator checks that its quotation appears in the redacted source. Unresolved reviews are flagged for inspection.
- **Rank and review.** Python counts each review once per complaint category. An explicitly blocked action breaks a tie. The app pairs findings with category-specific recommendations. Corrections create new revisions, and dated reviews can be compared across two periods.

The public app runs its classifier in a stateless Python function on Vercel and saves redacted history in the browser’s IndexedDB. The desktop app uses FastAPI and SQLite. It also supports optional Gemini and OpenAI providers.

## Run locally

Use Python 3.12. In PowerShell, from the repository root, run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open [the local workspace](http://127.0.0.1:8764) and choose **Try sample → Analyze reviews**. The included model needs no API key. For macOS and Linux, use `.venv/bin/python` as the virtual environment interpreter. [CSV format, configuration and source guide](docs/GUIDE.md)

## Verification and limits

The release passed 56 backend tests, 50 local browser scenarios and 47 production browser scenarios. Browser coverage includes Chromium, Firefox and WebKit. [Automated verification](https://github.com/Immortal-CyberGuy/growathon-2026-review-desk/actions/workflows/verify.yml)

On two sets of 40 synthetic English reviews, the public model analyzed 36 and 32 respectively. Complaint micro-F1 was 0.781 and 0.667. Indirect wording can lead to a missed or wrong label. A reviewer can inspect the source and record a correction. [Per-language results and errors](TESTING.md) · [Evaluation data](eval/)

## Project materials

[Submission checklist and recording script](SUBMISSION.md) · [Original specification and requirements](IMPLEMENTATION_PLAN.md) · [Browser test guide](qa/README.md) · [Desktop Gemini sample export](demo/sample-report.md)

The interface, review examples, bilingual training data, evaluation labels, report logic and action templates were created for Growathon with AI coding assistance. Runtime dependencies include Python, FastAPI, Uvicorn, Pydantic and SQLite. Tests use unittest, HTTPX, Playwright and axe-core. The screen recording uses Playwright and FFmpeg. [Training examples](feedback/training.tsv) · [Python dependencies](requirements.txt) · [Browser dependencies](qa/package.json)
