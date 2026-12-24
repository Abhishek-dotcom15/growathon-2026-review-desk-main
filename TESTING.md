# Verification record

The acceptance reference is the organizer's fourth use case. It asks the agent to analyze customer reviews, identify positive and negative sentiment, categorize complaints and produce an improvement report. The checks below exercise those duties through the UI, HTTP handlers and classifier, using synthetic data.

## What a correct result means

| Requirement | Check | Reference result |
|---|---|---|
| Analyze a collection of reviews | Use the bundled sample and upload the same contents as a CSV. Reconcile received, excluded and analyzed rows. | Eight input rows, one duplicate, one invalid, six eligible, six analyzed. |
| Identify positive and negative sentiment | Inspect the single-polarity reviews, the mixed review R01 and the factual R05. Compare evidence offsets to the original redacted text. | 1 positive, 3 negative, 1 mixed and 1 neutral. Two reviews express praise. Four express a complaint. |
| Categorize complaints | Inspect distinct review IDs per category, including R06, which raises two issues. Repeat one complaint within a review. | Delivery 3/6, checkout 1/6 and packaging 1/6. Checkout wins its tie on an explicit blocker. |
| Produce an improvement report | Open the highest priority, follow its complaint and praise citations, inspect the proposed owner/action/measure, and download the selected revision. | Delivery cites R01, R02 and R06. R04 provides the positive counterexample. The export contains the same count and evidence. |
| Generalize to new input | Upload a new English/Spanish batch through the real interface and exercise the frozen evaluation datasets. | New text is classified at run time. The evaluation records missed labels, mistaken blockers and coverage for each model. |

## Backend verification

The release passed **56 Python tests** on Python 3.12.3, including the desktop application and the production function entry point. Two frozen bilingual evaluations exercise the model independently of the report arithmetic.

- **Intake and privacy.** Test UTF-8, BOM, quoted commas, multiline fields, header and row errors, blank text, conflicting IDs, repeated content, invalid dates and contact redaction. Boundary tests cover exactly 50 and 51 logical rows, 2,000 and 2,001 Unicode characters, and a file of exactly 1 MiB and one byte over. Raw identifiers and test contacts are searched for in stored records and exports.
- **Independent arithmetic.** Forty seeded 50-row batches are checked against a separate first-valid-row duplicate oracle. Sixty more seeded datasets test distinct category counts, blocker tie-breaks, overlapping praise/complaints, counterexamples, coverage and supporting IDs. Seeds are fixed so failures reproduce.
- **Model and recovery.** Validate enum labels, native-language substring offsets, repeated excerpts, neutral cases, abstentions, and real/fabricated quote boundaries. Simulated provider outages exercise repair, quota limits, transport failure, restart, version mismatch and partial reports without incurring live charges.
- **Concurrency and history.** Eight concurrent start requests arrive while the first worker is deliberately held in flight. Only one worker classifies the batch. Two competing corrections to the same revision yield one winner. Older exports remain immutable. Deleting an active run is blocked, and deleting a finished run leaves other runs available.
- **Hosted execution.** Cold-instance tests cover stateless processing, browser checkpoints, retention boundaries, evidence validation, corrections, exports, invalid state, date comparisons and resuming a multi-step batch. Hosted history belongs to a browser profile. Direct access to another profile’s run ID reveals no report.
- **Cross-edition regression.** A 2,000-character review containing short email addresses grew past 2,000 characters after privacy masking. Hosted analysis previously rejected its own saved preview. The fix preserves the original input limit and validates the masked form separately. Desktop and hosted tests now follow the review through analysis, replay and correction. The same checks cover a 500-character correction reason, rejection of 501 raw characters, and a second edit after reopening. A bilingual test tracks one revised opinion through sentiment, prevalence, ranking, dated periods, exports and older snapshots.
- **Model upgrades.** A version-1 analysis can finish after a desktop restart or on a fresh hosted instance running the new release. Tests reopen older completed reports, apply a correction and compare the original export. A fresh batch on the same text uses version 2. A legacy document lacking stored observation spans is reconstructed using its original classifier.

From folder `4`, use the project Python to run:

```shell
python -m pip install -r requirements-dev.txt
python -X utf8 -m unittest discover -s tests -v
python -X utf8 -m eval.run --provider local
python -X utf8 -m eval.run --provider local --dataset field-check --verify
python -X utf8 -m eval.benchmark --provider local
```

## Classification quality

The original labeled set contains 40 English and 16 Spanish reviews. An additional six-item challenge checks ambiguous wording and unsupported languages. A separate authoring pass produced a second set with the same language counts and four balanced sentiment classes per language. Its exact quotes and labels were fixed before scoring. Model development used the training corpus and separate development examples. The candidate was frozen before it was evaluated on either set. These are synthetic reviews labeled with AI assistance. Results on an actual business’s reviews remain unmeasured.

| Data and model | English coverage | English sentiment / complaint F1 | Spanish coverage | Spanish sentiment / complaint F1 |
|---|---:|---:|---:|---:|
| Original set · previous public model | 30/40 | 0.593 / 0.722 | 15/16 | 0.826 / 0.857 |
| Original set · current public model | 36/40 | 0.814 / 0.781 | 15/16 | 0.902 / 0.933 |
| Second set · previous public model | 29/40 | 0.479 / 0.471 | 10/16 | 0.525 / 0.625 |
| Second set · current public model | 32/40 | 0.659 / 0.667 | 13/16 | 0.617 / 0.667 |
| Original set · live desktop Gemini | 40/40 | 0.975 / 1.000 | 16/16 | 1.000 / 1.000 |

Coverage counts reviews accepted into the report. Sentiment uses macro-F1 across positive, negative, mixed and neutral. Complaint micro-F1 counts distinct review/category pairs. On the second English set the public model treated a parcel delivered to a different street as a positive experience. The source and correction controls make that error inspectable. Original-set English complaint F1 also remains below the proposed 0.80 quality target. OpenAI protocol tests use simulated responses. [Original public-model results](eval/results-local.json) · [Independent public-model results](eval/results-local-field-check.json) · [Gemini results](eval/results-gemini.json)

## Browser and release verification

The browser suite drives the application through visible controls and checks actual downloaded files. It exercises upload, keyboard navigation, mixed sentiment, evidence filters, corrections, period comparison, earlier revisions, bad inputs, cloud consent, paused-run recovery and deletion. The hosted tests also exercise separate visitors, competing tabs, refresh persistence and offline download. Accessibility scans cover intake, preview, overview, general evidence, evidence opened from a priority, comparison, revisions and history. The scans measure the specified rules and keyboard behaviors.

| Tested surface | Measured outcome |
|---|---|
| Desktop app through real browser engines | **50/50 scenario groups** passed across Chromium 149 (22), Firefox 151 (14) and WebKit 26.5 (14). |
| Public Vercel production alias, signed out | **47/47 scenario groups** passed on the same three engines (21, 13, 13). This includes CSV import, classification, the new priority-to-evidence journey, revision selection, downloads and a distinct visitor profile. |
| Public cross-tab and storage behavior | **15/15 checks** passed, five per engine. Verified reload/resume, visitor isolation, one winning correction, selected revision download and deletion. |
| Visitor upgrading from the earlier public release | **3/3 engines** restored a synthetic IndexedDB fixture captured from the actual v1 site at eight of nine reviews. Each finished review nine with v1, preserved the older report and Markdown, then classified an identical new complaint as billing with v2. |
| Accessibility and layout | Chromium's automated WCAG A/AA rule scan reported **zero detected violations** on each of eight screens in both editions, including the filtered evidence screen. Geometry checks covered 320–1920 CSS pixels. Keyboard tests activate a ranked finding, inspect its three sources, recover from an empty filter and restore focus to the originating control. |
| Public release assets | An anonymous client read the GitHub source, performed a complete analysis on the Vercel URL and verified the actual ranked counts and evidence. The MP4 supports HTTP byte ranges and matched the local recording byte for byte. |
| Maximum supported batch on production | Two signed-out runs each processed 50 synthetic reviews of exactly 2,000 characters in seven analysis steps. Preparation plus analysis took 6.81 and 7.73 seconds on the public site. All 50 sets of observations matched the corresponding desktop runs (1.18 and 2.58 seconds). Delivery accounted for 26 reviews, checkout eight and packaging eight. [Capacity measurement](qa/results-production-capacity.json) |

Each result file identifies the engine, scenario and outcome. The accessibility arrays name the audited screens and report the number of rules passed. [Desktop browser results](qa/results-local.json) · [Public browser results](qa/results-hosted.json) · [Public storage results](qa/results-production-storage.json) · [Public model-upgrade results](qa/results-production-upgrade.json)

Cross-platform testing exposed two differences. First, an early HTTP 413 could arrive while a client was still transmitting, so the hosted boundary test now checks the declared length before sending a body and separately sends a full valid 1 MiB request. Second, Linux font metrics caused the navigation to exceed a 320-pixel viewport. The navigation now wraps, and the browser suite checks that Run history stays visible and tappable at this width with a wide fallback font.

```shell
cd qa
npm ci
npx playwright install chromium firefox webkit
npm test
node browser.cjs --hosted --base-url https://growathon-2026-review-desk.vercel.app
node hosted-storage.cjs https://growathon-2026-review-desk.vercel.app chromium,firefox,webkit results-production-storage.json
node hosted-upgrade.cjs https://growathon-2026-review-desk.vercel.app
cd ..
python qa/verify_release.py
python qa/capacity.py https://growathon-2026-review-desk.vercel.app
```

To exercise the serverless edition on a local machine, run `node build-hosted.mjs` and `python -m api.index --port 8765` from the project root. Point the hosted browser commands at `http://127.0.0.1:8765`. The release verifier is for a public deployment and checks anonymously readable source, HTTP health, the complete sample workflow, report content, MP4 byte-range playback and the actual video bytes. [Release verifier](qa/verify_release.py)

## What the tests cannot establish

These synthetic cases do not establish accuracy on a particular shop's real reviews. A matching excerpt proves the source text exists. Its interpretation, the likely cause and any proposed intervention still deserve human review. No real customer records or provider secrets are required for the acceptance suite. Publication on Vercel verifies public playback there. Organizer-specific hosting and submitting the official Google Form are covered separately. [Submission checklist](SUBMISSION.md)
