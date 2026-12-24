# Review Desk user and developer guide

[Project overview](../README.md) · [Verification results](../TESTING.md) · [Submission guide](../SUBMISSION.md)

## Use the public app

Choose **Explore sample report** to run the homeware example. On the Delivery priority, choose **View 3 supporting reviews** to read the three affected reviews with the relevant phrases highlighted. **Back to Delivery priority** takes you to the same control. Select **R04** on the card to check the contrasting on-time delivery. To analyze a new batch, choose **Choose CSV**, inspect the redacted preview and select **Analyze reviews**.

The Vercel edition runs the included bilingual classifier in a stateless Python function. An upload goes to the function for intake and redaction. Each browser profile stores its own redacted workspace and report revisions in IndexedDB. Reopening the same browser restores its history. Clearing site data removes that history, and a different browser starts with its own workspace. A Markdown download is portable. The desktop edition below also supports live Gemini or OpenAI and SQLite storage.

New public and desktop local runs use classifier version 2. Existing version-1 runs keep their original classifier when resumed or reopened, so an upgrade preserves the meaning of their evidence and prior exports.

## Run locally

Tested on Windows with Python 3.12. From the repository root, run these PowerShell commands. Activation is optional when using the virtual environment’s Python directly.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open [Review Desk on this computer](http://127.0.0.1:8764). Choose **Try sample → Local classifier → Analyze reviews**. The default mode uses an included bilingual model and works offline after installation. On macOS or Linux the equivalent interpreter is `.venv/bin/python`. Use `python app.py --port 8765` with your chosen interpreter to change the port.

To use **Google Gemini** or **OpenAI**, supply the corresponding process environment variable before starting the server. For example, this PowerShell prompt masks the Gemini key during entry.

```powershell
$reviewKey = Read-Host 'Gemini API key' -AsSecureString
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new('', $reviewKey).Password
.\.venv\Scripts\python.exe app.py
```

| Mode | Configuration and behavior |
|---|---|
| Local classifier | No key or model download. Uses a supervised nearest-neighbor classifier trained on the included English and Spanish examples, with rules for clause boundaries, negation and explicit blockers. |
| Google Gemini | Reads `GEMINI_API_KEY`. Defaults to `gemini-3.5-flash-lite`. Set `GEMINI_MODEL` to choose a compatible model accessible to your account. The original six-review sample was verified against the live service. |
| OpenAI | Reads `OPENAI_API_KEY`. Defaults to `gpt-4o-mini`. Set `OPENAI_MODEL` for a compatible Chat Completions model supporting strict JSON Schema. Its request/response handling was tested with a simulated service. |

On desktop, select a cloud mode explicitly and inspect the redacted preview before authorizing transmission. Cloud modes send the review text and its opaque display ID to the selected service. Quota, access and network failures produce an inspectable partial run. **Run history → Open report → Resume analysis** continues the same provider and version when available.

## Working with reviews

| CSV field | Meaning |
|---|---|
| `text` | Required. UTF-8 review text, up to 2,000 characters. Fields may contain quoted commas and newlines. |
| `review_id` | Optional source identifier. Within one batch, repeated IDs with identical normalized text count once. A changed text under the same ID is flagged as a conflict. Rows without IDs retain separate identities. |
| `date` | Optional ISO date such as `2026-12-20`. An invalid date excludes that row from period comparisons while preserving eligible text for classification. |

The per-run limits are **50 data rows and 1 MiB**. Other columns are ignored. Source references such as R01 are assigned in accepted-row order. The evidence index includes the logical CSV data row so an authorized owner can locate the source. English and Spanish reviews can appear in the same file. Coverage and error rates vary with the model and wording.

- **Overview** ranks complaint categories by distinct affected reviews, then explicit blockers, then category ID. A single review can count in two categories. The overall count of reviews with complaints counts it once. Positive, negative, mixed and neutral are mutually exclusive review labels.
- **Evidence** opens exact excerpts and the redacted review. Filter by review, category, polarity or analysis state. Correct a category or polarity with a reason to generate a new revision.
- **Compare periods** shows counts and rates for two inclusive, non-overlapping date ranges in the same report. Each rate uses that period’s analyzed denominator. Fewer than ten analyzed reviews triggers the small-sample label.
- **Revisions** opens prior results, correction history and downloads. Each Markdown export contains coverage, evidence, proposed improvements and limitations. Delete a run from history to remove its records and snapshots from the app.

## Execution and storage

The two editions share CSV intake, evidence validation, category definitions, report arithmetic, corrections and Markdown generation.

**Public edition.** The browser sends the upload to a stateless Python function on Vercel. The function returns a redacted preview and processes up to eight reviews per analysis step. The browser saves the redacted document and report revisions in IndexedDB. Resuming a batch continues from its validated results. The current public classifier works without an account or provider key.

**Desktop edition.** FastAPI and Uvicorn serve the web interface and run the selected provider. One worker processes each active batch. A per-run lock and SQLite transactions protect saved reviews and report revisions. A transient provider error allows one retry per run. An invalid observation gets one repair attempt. The attempt budget is twice the eligible review count plus one. When the run pauses, the report identifies remaining work.

The desktop database defaults to `.local/reviews.sqlite3`. Set `FEEDBACK_DB` to an alternate path for a separate workspace. Deleting a run removes its saved data from that workspace. Downloaded copies and any provider retention settings are managed separately.

## Source guide

| Location | Responsibility |
|---|---|
| [app.py](../app.py), [web/](../web/) | Local server, background work, preview, reports, history and accessible browser controls |
| [api/index.py](../api/index.py), [feedback/hosted.py](../feedback/hosted.py), [web/hosted.js](../web/hosted.js) | Hosted HTTP actions, saved checkpoints, version selection and browser storage |
| [feedback/intake.py](../feedback/intake.py) | CSV limits, row identity, redaction and optional dates |
| [feedback/classifier.py](../feedback/classifier.py), [feedback/local_model.py](../feedback/local_model.py) | Live model adapters, offline classifier and shared evidence validator |
| [feedback/runner.py](../feedback/runner.py), [feedback/store.py](../feedback/store.py) | Bounded execution, persistence, resume, corrections and snapshots |
| [feedback/report.py](../feedback/report.py), [feedback/taxonomy.py](../feedback/taxonomy.py) | Ranking, rates, period comparison, ownership suggestions and export |
| [tests/](../tests/), [eval/](../eval/), [qa/](../qa/) | Backend tests, labeled evaluations and browser workflows |

## Model evaluation

For a live evaluation, configure the key and run `python -X utf8 -m eval.run --provider gemini` with the project interpreter. This explicitly sends the 62 synthetic evaluation reviews to Gemini and can consume provider quota. The runner spaces cloud requests, checkpoints each completed review under `.local/`, and resumes after an interruption when you repeat the command. Changing the model, schema version or labeled data requires a fresh checkpoint.

### Desktop sample

Gemini analyzed all six accepted reviews in six calls (3,086 reported tokens) in 17.4 seconds. Both live Gemini and the offline classifier returned 1 positive, 3 negative, 1 mixed and 1 neutral review. Delivery led with 3/6, followed by checkout and packaging at 1/6 each. Inspection of the live excerpts confirmed each category and polarity. R03’s two negative excerpts counted as one blocked checkout review. [Live sample report](../demo/sample-report.md)

### Synthetic evaluation

The held-out set includes 40 English reviews, 16 Spanish reviews and a separate six-item ambiguity/unsupported-language challenge. Reference labels were authored with AI assistance before evaluating either model. No complete holdout review duplicates a training or demo review after normalizing case and punctuation. Sentiment uses four-class macro-F1. Complaint micro-F1 counts distinct negative review/category pairs. Abstaining on an eligible review incurs a missed prediction. These scores describe these small synthetic sets. Independent human annotation and a sample of real customer language would be needed for a field evaluation.

| Model | Language | Analyzed coverage | Sentiment macro-F1 | Complaint micro-F1 |
|---|---|---:|---:|---:|
| Gemini | English | 40/40 (100%) | 0.975 | 1.000 |
| Gemini | Spanish | 16/16 (100%) | 1.000 | 1.000 |
| Public model v2 | English | 36/40 (90.0%) | 0.814 | 0.781 |
| Public model v2 | Spanish | 15/16 (93.8%) | 0.902 | 0.933 |

Gemini met all three English quality targets in the plan and routed all six challenge reviews to inspection. It labeled “There were no problems with the delivery” as neutral, missing the intended praise. It also marked an unanswered Spanish support message as an explicit blocker, even though the reviewer did not say they could not complete a task. Both examples illustrate why an owner can inspect evidence before acting. [Gemini evaluation results](../eval/results-gemini.json)

On the original English set the public model met the 90% coverage and 0.80 sentiment targets. Complaint F1 fell short of the 0.80 target. It withheld “The teapot pours cleanly without dripping,” which the reference label treats as product praise. It sent four of six ambiguity/language challenges for inspection and interpreted the other two as positive. [Public-model results](../eval/results-local.json)

A separate AI-assisted authoring task produced 40 English and 16 Spanish synthetic reviews, balanced by sentiment in each language. The labels were fixed before scoring. Model development used separate examples. On this second set v2 analyzed 32/40 English reviews (sentiment F1 0.659, complaints F1 0.667) and 13/16 Spanish reviews (0.617, 0.667). In one case it interpreted delivery to the wrong street as positive. The Evidence tab lets a reviewer find and correct errors like this one. [Independent verification set](../eval/field-check.jsonl) · [Scores and individual errors](../eval/results-local-field-check.json)

On a Windows AMD64 laptop with Python 3.12.3, three runs of the public model in desktop mode measured a median of **0.0011 seconds** for 50-row CSV construction and intake (range 0.0011–0.0032), and **0.168 seconds** for a ten-review analysis including SQLite and report generation (range 0.159–0.193). Browser rendering and cloud latency are outside this local timing measurement.
