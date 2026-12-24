# Growathon 2026 · Use case 4 · AI Customer Feedback Analyzer

**Review Desk helps a shop owner decide what to investigate first.** It turns a batch of reviews into ranked improvements with an owner, a next step and excerpts the owner can inspect. The report also shows praise, conflicting experiences and how much of the input the agent could analyze.

This document preserves the original design priorities, acceptance criteria and proposed build sequence. The architecture and setup sections describe the shipped public and desktop editions. The verification record reports actual results against the quality targets. [Open Review Desk](https://growathon-2026-review-desk.vercel.app) · [Submission PDF](docs/Review-Desk-Submission.pdf) · [Recording script and submission guide](SUBMISSION.md) · [Verification record](TESTING.md)

The homeware sample in section 8 gives a quick acceptance check. Import eight rows, reconcile six analyzed reviews, and export a report identifying late delivery in three of those six. The sample exercises all three assigned tasks and produces the requested improvement report.

| To answer this question | Read |
|---|---|
| What did the organizer ask for, and how will this be judged? | [Assignment and criteria](#1-the-assignment-and-the-submission) · [All 30 cases](#2-what-the-other-29-statements-tell-us) |
| Why build this particular agent, and what should the user see? | [Product decision](#3-product-decision-and-user-journey) · [Functional requirements](#4-functional-requirements-and-acceptance) |
| How should the model, validation, counting and report generation work? | [Classifier contract](#5-input-model-decisions-and-category-definitions) · [Architecture](#6-runtime-architecture-and-failure-behavior) · [Counting rules](#7-counting-rules-and-the-improvement-report) |
| What does a correct result look like? | [Worked example](#8-worked-example-and-expected-report) |
| How reliable should it be, and how do I test it? | [Quality targets](#9-non-functional-requirements) · [Tests and evaluation](#10-verification-and-evaluation) |
| What do I implement first, show on camera and submit? | [Build sequence](#11-implementation-sequence-for-one-participant) · [Demo and submission](#12-demonstration-and-submission) |

## 1. The assignment and the submission

The controlling design input is **case 4, AI Customer Feedback Analyzer**, in *Growathon 2026 Business Use Cases*, page 1, under **Customer Service and Sales**. The business problem is the volume of reviews a team would otherwise read manually. The assigned tasks are to analyze reviews, identify positive and negative sentiment, and categorize complaints. The named output is **an improvement report**. Page 5 lists the participant deliverables. The accompanying participant instructions supply the event rules, evaluation criteria and deadline. The source is the organizer-supplied Growathon_2026_Use_Cases.pdf.

| Organizer expectation | What it means for this entry |
|---|---|
| Individual participation and originality | The participant owns the project, implements it during the official event window and can walk through the decisions. Author the sample reviews, category definitions, report logic and demonstration. Credit libraries, templates, datasets or earlier code actually used. |
| Technology and AI-tool choice | Any language, framework, model or API is allowed. AI coding assistance is allowed. A single explainable agent with a few Python functions can meet the brief. |
| Working implementation or partial submission | Page 5 asks to show a working implementation. The participant instructions also accept prototypes and partial work. Preserve a small runnable path, demonstrate its actual behavior and describe any unfinished features accurately. |
| Demonstration and description | Explain the business problem, approach, tools and how the agent works. Record the screen showing a run from reviews to report. Page 5 names a Google Drive link. The participant instructions also allow YouTube. Drive with “Anyone with the link can view” satisfies both descriptions. |
| Access, channel and time | Give evaluators access to the GitHub repository and demo. Submit through the official **submission** Google Form before **6:00 PM IST on 24 December 2026**. The participant instructions say that form will be shared during the event. Late entries may be excluded. |
| Ethics and follow-up | Use synthetic or authorized reviews. Keep credentials out of source control, video and exports. Growiota reviews submissions and shortlists participants for the next round. Be ready to explain a successful decision and a failure case. |

The public event listing also emphasizes turning an idea into a working product that solves a real problem. Its Google Form is labeled **registration**. Use the participant instructions above for the submission procedure. [Growathon event listing](https://luma.com/u2eyk7l0)

The organizer names five criteria and supplies no scoring weights in these materials. The following are proposed ways to demonstrate them.

| Judging criterion | Evidence a judge can inspect in this project |
|---|---|
| Originality | Open one improvement card and see a complaint, a counterexample where the same experience went well, and a proposed next check. The participant can explain how this changes the decision a shop owner makes. |
| Problem relevance | Start the demo from a concrete question, “Is delivery the first thing we should investigate this week?” Show how the owner would otherwise need to read and tally the entire batch. |
| Technical implementation | Import the fixture, verify the counts against §8, follow a citation to its source, and reproduce the same totals when a row is repeated. |
| AI agent capabilities | Use a previously unseen mixed review. Show the agent identify both observations, validate its evidence and either include the result or route uncertain material for inspection. |
| Practical application | Export a report an operations lead can use without the app. Each priority has an owner role, an immediate investigation and a measurable follow-up. |

All product scope, algorithms, budgets, schedules and pass thresholds below are **proposed implementation decisions**. The supplied materials leave these choices to the participant.

## 2. What the other 29 statements tell us

Across all six groups, the PDF specifies a business input, a bounded task and a recognizable output. The list below covers every statement. The right column gives the implication for case 4. The other projects are context for design decisions.

| PDF group | Cases and expected outcomes, in order | Implication for the feedback analyzer |
|---|---|---|
| Customer Service and Sales, 1–5 | **1** support query → grounded reply or human escalation. **2** prospect details → prioritized leads. **3** buyer needs → recommended products and a personalized quotation. **4** reviews → sentiment, complaint categories and an improvement report. **5** availability and customer request → confirmed booking or rescheduling. | Case 4 serves the team reading many reviews. Give that team a prioritized decision and the evidence to inspect. Customer replies, sales quotes and booking actions belong to neighboring assignments. |
| Finance and Business Operations, 6–10 | **6** invoices → extracted spreadsheet. **7** expense claims → categories and approval flags. **8** revenue, expense and profit data → financial summary with insights. **9** overdue invoices → personalized reminders. **10** sales, expense, growth and operations data → actionable business insights. | Separate extraction, calculation and interpretation. An owner should be able to reproduce a complaint count just as they could check a spreadsheet total. |
| Human Resources and Recruitment, 11–15 | **11** résumé plus role → suitability report. **12** résumé, role and practice answers → questions and feedback. **13** company materials → onboarding answers and checklist. **14** policy and balances → leave recommendations. **15** hiring needs → job description, skills, responsibilities and qualifications. | Define the unit of judgment and the human decision after it. For #4 the agent judges passages in reviews and the operations owner decides which investigation to undertake. |
| Education and Learning, 16–20 | **16** study documents → explanations with source references. **17** assignments and rubric → feedback and suggested improvements. **18** learner level → personalized plan. **19** attendance and performance records → students needing support. **20** institutional knowledge base → administrative answers. | Borrow source traceability from #16 and explicit decision criteria from #17. A reviewer should be able to challenge both an excerpt and the rule used to count it. |
| Marketing and Content Creation, 21–25 | **21** business research → weekly content calendar. **22** competitor information → comparison report. **23** customer interests → targeted emails. **24** long-form content → channel-specific posts, scripts and newsletters. **25** purchase histories → retention recommendations. | The artifact should fit its audience, as in #22. Reviews support observations about experiences. Predicting individual churn or launching campaigns would need different evidence and serves #25. |
| Logistics, Technology and Automation, 26–30 | **26** inventory history → restocking recommendations. **27** shipment records → status updates. **28** helpdesk issue and technical knowledge base → troubleshooting or escalation. **29** bug reports → severity, possible causes and debugging steps. **30** validated requests → updated records and notifications. | #29 distinguishes an observed symptom from a possible cause. “Checkout froze” supports investigating checkout. Establishing a particular software defect requires further evidence. |

## 3. Product decision and user journey

The **primary user** is the owner or operations lead of a small online homeware shop preparing a weekly review meeting. Their decision is where to spend the next few hours of investigation. A secondary reader, such as the person responsible for fulfillment, receives the exported report and needs enough evidence to act without access to the model.

| Idea considered | What it would answer | Decision |
|---|---|---|
| Sentiment dashboard | “How positive were this week’s reviews?” | Include the sentiment distribution as context. A chart alone leaves the owner to discover the complaint and decide what to do. |
| Ask-my-reviews chat | “Can I ask follow-up questions?” | Defer. It depends on the owner asking the right question and makes a consistent weekly deliverable harder to demonstrate. |
| Evidence-linked improvement report | “What recurred, who could investigate, and which reviews support that choice?” | Build this. Show at least one contrasting positive observation when available so the owner can target a failure while preserving a good experience. |

**Typical run**

1. The owner chooses **Try sample** or uploads an authorized UTF-8 CSV. The preview shows row diagnostics, examples of the redacted text the model would receive, and the number of eligible reviews.
2. The owner selects **Analyze reviews**. The workspace shows progress and opens the improvement report when analysis finishes.
3. The report summarizes coverage, sentiment and the first investigation. **View 3 supporting reviews** on the sample Delivery card opens the three affected reviews. A citation opens the redacted review with the relevant passage highlighted.
4. The owner checks positive experiences in the same category, reviews outstanding items and selects **Download report**. The Markdown file carries the same counts, citations, limitations and proposed actions as the screen.

**Original priorities.** P0 covered import, classification, evidence checks, counts, improvement cards, export and error handling. P1 introduced resumable runs, evidence navigation and labeled evaluation. P2 covered date comparisons, bilingual feedback and human corrections. Both editions include these workflows. The public edition uses the bundled classifier and browser history. Optional external models run through the desktop edition.

## 4. Functional requirements and acceptance

| ID | Priority | Required behavior | Acceptance check |
|---|---|---|---|
| F01 | P0 | Offer a bundled synthetic CSV and a file picker. Both invoke the same importer and classifier. | The sample and an uploaded copy yield the same eligible reviews and calculations given the same validated observations. |
| F02 | P0 | Require a `text` header, accept an optional `review_id`, ignore unused columns, and parse quoted commas, embedded newlines and the UTF-8 byte-order mark. Preview row-level errors. | A missing header, unreadable encoding or structurally malformed CSV gives a file-level error. Blank text or overlong text gives a row error. Other eligible rows can proceed. |
| F03 | P0 | Establish one canonical review per source identity in this dataset. Give every accepted review an opaque display ID and reconcile input totals. | One repeated source ID and payload adds one duplicate. A later changed payload under that ID adds one conflict. The original stays inspectable. Distinct IDs with identical text stay distinct. |
| F04 | P0 | Remove obvious contact details before analysis, show the redacted preview, and send a configured model only the display ID and redacted review text needed for its decision. | A test email and phone number become placeholders. Unused columns, source IDs and credentials are absent from the model request, logs and exported staging data. |
| F05 | P0 | Extract aspect-level positive and negative observations. Derive an overall positive, negative, mixed or neutral label. Allow an explicit abstention for ambiguous or unsupported input. | Praise about the product and criticism of delivery in the same review produce two grounded observations and one mixed label. An ambiguous example can be withheld with a reason. |
| F06 | P0 | Map every negative observation to a documented complaint category and preserve multiple categories per review. | A crushed box and late delivery appear under both categories. Repeating the same complaint twice in a single review increases that category’s count once. |
| F07 | P0 | Require a literal supporting passage for each observation and ensure it resolves to the supplied review. Validate structure and permitted values. Repair invalid output once and then route it for inspection. | A fabricated quote, wrong ID or unknown category cannot enter totals. The screen identifies unresolved reviews and shows their redacted source. |
| F08 | P0 | Calculate coverage, sentiment, prevalence and the ranked complaint list in application code. | The hand-worked totals in §8 reconcile. Ties have a stable order. Every count has a defined denominator and zero usable reviews produces an explanatory empty state. |
| F09 | P0 | Build one action card per observed complaint category, with a proposed owner role, evidence, investigation and follow-up measure. Include all supporting IDs in the index and a same-category positive excerpt on the card when available. | Each count can be traced to its contributing reviews. R04 supplies a contrasting delivery experience. A praise-only batch produces strengths and a clear statement that no complaint was observed in the analyzed set. |
| F10 | P0 | Display and download the same report snapshot, including evidence, coverage and analysis limitations. | Opening the Markdown offline preserves the numbers and contains readable cited excerpts. Links on screen resolve within the current run. |
| F11 | P0 | Handle missing credentials, transient outages and invalid model responses visibly. Enforce the per-run call budget and preserve completed records when the remaining work stops. | A missing key yields setup guidance before analysis. A simulated outage after two analyzed reviews yields an explicitly partial report with exactly those two in its denominator. |
| F12 | P1 | Resume an interrupted run from saved state with the original per-run budget and version-aware reuse. | Restart the app and resume. Previously completed reviews are counted once. A changed taxonomy or prompt starts a new analysis version. |
| F13 | P1 | Add category and polarity filters to the evidence index so the owner can browse further examples from a card. | Selecting delivery praise shows R04. Selecting delivery complaints shows R01, R02 and R06. Changing the evidence filter preserves the overall report totals. |
| F14 | P1 | Provide a repeatable evaluation command for labeled examples and store measured results alongside the tested version. | The participant can regenerate the metric table and inspect errors for mixed reviews, rare categories and abstentions. |
| F15 | P2 | Compare two dated periods using the same taxonomy and report each period’s denominator. | Only enabled when both periods have dated observations. With unequal batch sizes show both counts and rates. Mark small samples and changes in coverage. |
| F16 | P2 | Allow a human to correct a category or polarity with a reason and rebuild the affected report. | Preserve the original, corrected value and reason. The new revision shows recalculated counts and the earlier export retains its original totals. |
| F17 | P2 | Extend the classifier to one additional language using native-language evidence. | Inspect labeled examples in that language, including negation and mixed sentiment. Report per-language coverage and scores before advertising support. |

## 5. Input, model decisions and category definitions

### Intake contract

- Accept a single CSV per run, initially limited to **50 data rows, 1 MiB per file and 2,000 Unicode characters per review**. Reject a file over the byte or row limit before making a model call. Reject only the affected row for the character limit. Explain how to split or correct the input. These are prototype budgets.
- Parse with a CSV reader. Normalize line endings and trim surrounding whitespace. Preserve word order, punctuation, negation, emoji and case. Preview the result before analysis. Date supports period comparisons. The classifier uses only review text and accepts English and Spanish in the same file. Rating, channel and other unused columns are ignored.
- Compare trimmed source IDs and normalized text within each batch. The desktop store retains fingerprints of the source and text. Hosted checkpoints contain display IDs and row numbers. First valid row wins. Same key and same content is a duplicate. Same key and changed content is a conflict requiring the owner to correct the CSV. Compare before redaction so two different addresses both rendered as `[email]` cannot collapse distinct payloads.
- For a missing source ID, use file fingerprint plus logical CSV row number. Two different rows without IDs may contain two independent customer experiences, even if the text matches. Record this limitation in the report. Each run represents one batch. Reopening a saved run reuses its identities, while a new run never adds its counts to a previous report.
- Give accepted reviews display IDs `R01`, `R02`, and so on, in first-accepted-row order regardless of the input identifier. Classify each data row into the first applicable intake bucket in the order invalid, duplicate, conflict, accepted. Retain the logical row number and reason code for excluded rows. Discard the uploaded bytes and raw text after intake. The analysis and evidence refer to the **redacted canonical text**.

### Sentiment and evidence contract

An **observation** is one opinion about one aspect, with its category, polarity and a short contiguous quote. “The mug is lovely but arrived late” yields product praise and a delivery complaint. “No issues with delivery” is favorable in context. A customer saying “I ordered the blue mug” states a fact. A question or suggestion alone is neutral unless the text also expresses a problem or preference. Repeated words, punctuation and a star rating cannot establish a complaint by themselves.

Derive the review label after validating all observations. Positive only → **positive**. Negative only → **negative**. Both → **mixed**. An explicitly factual or opinion-free review with zero observations → **neutral**. If intent, sarcasm or language cannot be interpreted reliably, use **needs inspection** with a reason. A negative opinion with an unclear topic can use **Other/general**. Distinguish the uncertainty about *which category* from uncertainty about *whether an opinion exists*.

| Stable category ID | Include when the passage concerns | Boundary and suggested owner |
|---|---|---|
| `delivery` | Timeliness, tracking, missed or wrong delivery | A crushed outer box is packaging unless a separate delivery issue is explicit. Fulfillment lead. |
| `packaging` | Outer box, protective wrap, seal or packing quality | A faulty item on its own belongs to product. Packing lead. |
| `product` | Item quality, durability, fit or accuracy of listing | Separate an explicit packaging complaint from a broken item. Product or merchandising lead. |
| `checkout` | Cart, checkout flow or ability to finish placing an order | A duplicate charge belongs to price/billing. Storefront lead. |
| `price_billing` | Unexpected fees, price clarity, incorrect or duplicate charges | An overdue promised refund belongs to returns/refunds. Billing lead. |
| `returns_refunds` | Returns, exchanges, eligibility, refund delay | Independently mentioned poor support can also receive its own observation. Returns lead. |
| `support` | Human/service responsiveness, helpfulness or communication | “My refund is late” alone gives no evidence about a support interaction. Support lead. |
| `other` | A clear experience outside the taxonomy or broad praise/criticism without a topic | Preserve the quote. Suggest the owner inspect these examples before expanding the taxonomy. Shop owner. |

Use the same taxonomy for praise and complaints so opposite experiences can be compared. Mark a negative observation `blocked=true` only when its quote explicitly says the customer could not complete an action or use the item. “Frustrating” alone does not establish a blocker. Impacts are customer-reported. For an ambiguous cause, describe the symptom in the report and phrase the explanation as something to investigate.

### Model boundary and example exchange

The public edition and desktop default use `shop-review-knn-en-es-2`. It splits the review into clauses, applies language rules for cues such as negation and uses up to three similar labeled examples to resolve uncertain category or polarity decisions. The classifier can withhold ambiguous or unsupported text. Version-1 histories resume with the original model.

Desktop users can explicitly select Gemini or OpenAI and authorize transmission of a redacted review and its display ID. The adapters send structured requests using Python’s standard library. They ask for explicit observations, verbatim excerpts and an abstention when interpretation is unclear. The application validates the result, counts reviews and selects category-specific action templates. The following example shows the shared response format.

```json
{
  "review_id": "R01",
  "language": "en",
  "outcome": "opinions",
  "observations": [
    {"category": "product", "polarity": "positive", "quote": "The mug feels sturdy", "blocked": false},
    {"category": "delivery", "polarity": "negative", "quote": "delivery took nine days and was too slow", "blocked": false}
  ],
  "reason_code": null
}
```

Allowed outcomes are `opinions` (one or more observations), `neutral` (empty observations), and `abstain` (empty observations and a reason such as `ambiguous` or `unsupported_language`). Match the review ID to the request, enforce the schema and check each excerpt against the stored redacted text. Compute the start and end offsets in application code. For an excerpt occurring multiple times, select the first identical match and mark that occurrence consistently. Reject empty quotes, unknown categories, invalid combinations such as positive plus blocked, and unexpected fields. Accept or reject the entire review atomically. A quote match establishes traceability. The evaluation compares interpretations with fixed labels on AI-assisted synthetic examples.

## 6. Runtime architecture and failure behavior

Both editions use HTML, CSS and JavaScript for the interface. They share Python functions for intake, evidence validation, ranking and Markdown export.

| Edition | Execution and storage |
|---|---|
| Public Vercel app | A stateless Python function receives the CSV for intake and redaction. It processes up to eight reviews per step with the bundled model. The browser saves the redacted analysis document and report revisions to IndexedDB. On resume, the function checks the document and restores previously validated spans. |
| Desktop | FastAPI and Uvicorn serve the interface. A Python worker processes one review at a time and commits results to SQLite. The desktop edition also supports optional cloud adapters. |

| Code location | Responsibility and callable boundary |
|---|---|
| `web/index.html`, `web/workspace.js`, `web/workspace.css` | Review intake, analysis progress, linked evidence, reports, date comparisons and revision history. |
| `web/hosted.js`, `api/index.py`, `feedback/hosted.py` | Browser storage, stateless API and hosted operations including steps, corrections and period comparisons. |
| `app.py`, `feedback/runner.py`, `feedback/store.py` | Desktop routes, locking, persistence and recovery. `analyze_run(store, run_id, provider, on_progress=None)` starts or resumes an analysis. |
| `feedback/intake.py` | `prepare_batch(data)` validates input and returns row decisions, display IDs and redacted text. |
| `feedback/classifier.py`, `feedback/local_model.py` | `classify(review_id, text, repair=None)` interprets one review. `validate_result(review_id, text, payload)` checks the contract and computes excerpt offsets. |
| `feedback/report.py`, `feedback/taxonomy.py` | `build_report(state)` derives the report from committed records and action templates. `render_markdown(report)` exports that revision. |
| `data/sample.csv`, `tests/` and `eval/` | Original demo fixture, deterministic regression cases, separate held-out labeled reviews and evaluation runner. Keep demo and evaluation data distinguishable. |

**Desktop data model**

| Record | Essential fields and constraints |
|---|---|
| Run | Unique run ID, file fingerprint, created time, active/completed/paused status, provider/model ID, prompt/schema/taxonomy/redactor versions, budgets, call counts, finalization time. |
| Intake row | Run ID + logical row number unique, intake bucket and reason, optional canonical review foreign key. Maps duplicates or conflicts back to their first accepted row without counting them. |
| Review | Run ID + display ID unique, unique source key within run, content fingerprint, redacted canonical text, state, attempt count, reason and derived sentiment if analyzed. |
| Observation | Review foreign key, category, polarity, excerpt, start/end offsets, blocker flag. Use child rows so counting multiple categories never requires parsing free text. |
| Report snapshot | Run ID, revision, creation time, immutable report data, coverage, ranked categories, cited display IDs and limitations. UI and download select the same revision. |

**Desktop controller decisions**

1. Preflight the selected model, key presence and input limits. Insert accepted reviews as `pending`. On Analyze, claim one pending review at a time (`processing`) and persist the attempt before calling the model. Repeated button clicks share at most one active worker per run.
2. A valid opinions/neutral result becomes `analyzed`. Commit the label and all child observations in one transaction. A valid abstention becomes `needs_inspection` with a reason. Both outcomes advance progress.
3. On a schema, ID or evidence failure, send one repair request with the original redacted review and the validator’s reason. If it still fails, mark the row `needs_inspection`. Exclude the entire row from analyzed totals. A single bad output must not stop the next review.
4. On an explicitly transient service failure allow one bounded transport retry per run after a short delay, respecting any provider retry advice within the run budget. Pause on continuing outage, hard quota, authentication failure or budget exhaustion. Return interrupted rows to `pending`, show the reason and offer the report from completed work. Never fill a missing result with a sample classification.
5. Use a 20-second timeout per cloud request and a total run cap of `2 × eligible reviews + 1` outbound attempts, including repairs and the transport retry. Stop before the cap would be exceeded. Resume uses the same run, versions and persisted counters. A participant can explicitly start a new run after correcting configuration or inputs.
6. On restart, reclaim stranded `processing` rows only when the earlier worker is gone. A unique review key and transactional replacement of observations make replay safe for **report counts**. A provider call interrupted before its result commits may still incur a charge. A new model, prompt, redactor or taxonomy version requires a separate run.

## 7. Counting rules and the improvement report

Let **N** be accepted unique reviews and **A** be successfully analyzed reviews, including neutral. An accepted review is in exactly one of analyzed, needs inspection, pending or processing. Show **A/N**, all four state counts, and the intake totals with the report. Mark the report **partial** whenever A < N, including a finished run that contains abstentions. If A = 0, show coverage and diagnostics and suppress rates, rankings and action claims.

| Report field | Deterministic definition |
|---|---|
| Sentiment distribution | Count reviews in exactly one of positive, negative, mixed and neutral. Counts sum to A. Positive-bearing = positive + mixed. Negative-bearing = negative + mixed. Label these overlapping measures if displayed. |
| Affected reviews in category c | Distinct analyzed review IDs with at least one **negative** observation in c. Review share = affected/A. Report the fraction and a percentage rounded for display. A review can contribute to multiple categories, so category shares can sum above 100%. |
| Any complaint | Number of distinct analyzed reviews with at least one negative observation across all categories, divided by A. Never add category counts to obtain this value. |
| Priority order | Descending affected reviews, then descending distinct affected reviews with an explicit blocker in that category, then ascending stable category ID. This makes recurrence the first signal and still surfaces a blocking singleton. Show the tie-break reason when it matters. |
| Positive signals and counterexamples | Count distinct IDs with a positive observation per category. On a complaint card, attach a grounded positive excerpt from the same category when available. A mixed review can appear on either side if it explicitly supports both. |
| Sources and selection | Keep every contributing ID in the detail view. For a compact card show up to two complaints from distinct reviews, blocker first, then display ID. Select one positive excerpt by display ID. For multiple excerpts within a review, choose the earliest matching one. |

**Report layout**

1. **Scope and coverage.** Identify the batch, sample status, analysis version and creation time. Print rows received/accepted/excluded and reviews analyzed/withheld/pending. Use phrases such as “3 of 6 analyzed reviews in this batch.” No assertion about all customers follows from a self-selected batch.
2. **Decision summary.** State the highest-ranked issue and an immediate next step. If no complaint was found in the analyzed rows, state that result, show observed strengths and disclose coverage. If no rows were analyzed, show only diagnostics.
3. **Sentiment and strengths.** Show the four exclusive totals, a readable counts table and grounded praise. A chart is optional. Include a mixed example so the reader can see what the overall labels mean.
4. **Ranked improvement cards.** Each contains the symptom, affected count, denominator, cited negative excerpts, available counterexample, suggested owner role, one investigation/action and one measure with baseline and revisit point. Select suggested actions from category templates and describe them as proposals. Actual root causes, ownership assignments and outcomes require human follow-up.
5. **Evidence appendix and limitations.** Include redacted cited passages, display IDs and logical source row numbers (first data row = 1). An authorized owner can locate the record in their original CSV using the row number. Include an index from each category to its supporting IDs, unresolved reasons, duplication policy, supported language and sampling limits. Embed excerpts in the export so it travels independently of the local database.

| Category | Starter action proposal | Follow-up measurement suggestion |
|---|---|---|
| Delivery | Compare promised and actual delivery dates for the affected orders if the owner can identify them through authorized records. | Next comparable review batch’s delivery-complaint share. Shipment on-time rate is a separate measure requiring shipment data. |
| Packaging | Inspect packing materials and box handling for examples matching the reported symptoms. | Packaging complaints / analyzed reviews in the next comparable batch. |
| Product | Compare the cited defect or mismatch with item specifications and listing details. | Product complaints / analyzed reviews after the selected check or change. |
| Checkout | Attempt the customer-described purchase step in the shop’s own test environment. Record where progress stops. | Count distinct checkout-blocked reviews and report their share in the next batch. |
| Price/billing | Compare the reported fee or charge with the checkout display and authorized billing record. | Billing complaints / analyzed reviews in the next batch. |
| Returns/refunds | Trace the reported return stage and confirm what timing the customer was promised. | Returns/refunds complaints / analyzed reviews next batch. |
| Support | Review the cited service interaction or documented response process with the support lead. | Support complaints / analyzed reviews next batch. |
| Other/general | Read the grouped excerpts and decide whether a recurring issue needs its own category. | Count reviewed Other examples and record any justified taxonomy revision. |

## 8. Worked example and expected report

The following synthetic fixture is a hand-checkable acceptance case. The dates also support the comparison view. [Download the sample CSV](data/sample.csv)

```csv
review_id,text,date
shop-101,"The mug feels sturdy, but delivery took nine days and was too slow.",2026-12-12
shop-102,"I paid for next-day delivery. It arrived three days late.",2026-12-13
shop-103,"Checkout froze twice and I couldn't place my order.",2026-12-14
shop-104,"Checkout was easy and my mug arrived on time.",2026-12-18
shop-105,"I ordered the blue mug.",2026-12-19
shop-106,"The box was crushed and delivery was two days late.",2026-12-20
shop-102,"I paid for next-day delivery. It arrived three days late.",2026-12-13
shop-107,"",2026-12-21
```

| Review | Expected sentiment | Expected observations |
|---|---|---|
| R01 | Mixed | Product positive. Delivery negative. |
| R02 | Negative | Delivery negative. |
| R03 | Negative | Checkout negative, explicitly blocked. The word “twice” still describes one affected review. |
| R04 | Positive | Checkout positive. Delivery positive. |
| R05 | Neutral | Factual purchase statement. |
| R06 | Negative | Packaging negative. Delivery negative. |

**Expected report excerpt · Weekly homeware reviews**

**Investigate delivery promises first.** Three of six analyzed reviews describe slow or late delivery. One other review explicitly praises on-time arrival. The owner should check where actual delivery diverged from the promise before changing the delivery policy across the shop.

| Coverage and sentiment | Expected value |
|---|---|
| Intake and analysis | 8 rows received = 6 accepted + 1 duplicate + 1 invalid + 0 conflicts. 6/6 accepted reviews analyzed. Zero pending or withheld. |
| Exclusive sentiments | 1 positive, 3 negative, 1 mixed, 1 neutral. |
| Reviews expressing praise | 2/6 (33.3%). R01 and R04. |
| Reviews expressing any complaint | 4/6 (66.7%). R01, R02, R03 and R06. |

| Rank and problem | Affected | Supporting IDs | Interpretation |
|---|---|---|---|
| 1. Delivery | 3/6 (50.0%) | R01, R02, R06 | The most repeated complaint. R04 reports an on-time arrival. |
| 2. Checkout | 1/6 (16.7%) | R03 | Blocked checkout ranks first among the two equally frequent categories. R04 reports an easy checkout. |
| 3. Packaging | 1/6 (16.7%) | R06 | The review mentions a crushed box. It gives no evidence that the mug was damaged. |

**Delivery card**

- R01 says “delivery took nine days and was too slow” and R02 says “It arrived three days late.” The detail view also includes R06, “delivery was two days late.”
- R04 provides a **contrasting experience** with “my mug arrived on time.” Include successful deliveries in the investigation so the owner can compare conditions.
- The **fulfillment lead** should check promised versus actual dates for identifiable affected orders, then inspect the handoff where they diverged. Establishing whether dispatch, the carrier or the estimate caused the delay requires operational records.
- The **baseline** is 3/6 analyzed reviews (50.0%) mentioning delivery negatively. Recalculate the same fraction in the next weekly batch using the same taxonomy and show its denominator. The sample is too small to attribute a change to an intervention.

The category counts total five because R06 raises two issues. Four distinct reviews contain complaints. A one-label-per-review classifier would also lose either the praise or the complaint in R01. Both details should be visible in the demo.

## 9. Non-functional requirements

These are the design targets. The original English set reached 90% coverage, 0.814 sentiment macro-F1 and 0.781 complaint micro-F1 with the public model. The second English set reached 80%, 0.659 and 0.667 respectively. The complaint score missed the 0.80 target on both sets. [Measurements and limitations](TESTING.md)

Record the machine, provider, model ID, sample size and date alongside each benchmark so another evaluator can reproduce the measurement.

| ID | Quality attribute | Target and verification |
|---|---|---|
| N01 | Analytical integrity | Every published excerpt resolves to a redacted source in the same run. Every displayed count can be recomputed from committed observations. Require 100% on these structural checks and on the §8 arithmetic regression. |
| N02 | Semantic quality | On the independent labeled set in §10, aim for sentiment macro-F1 ≥0.80, complaint-category micro-F1 ≥0.80 and eligible-English coverage ≥90%. Report actual scores, supports and failure cases even if below target. |
| N03 | Responsiveness and capacity | Show preview/validation for 50 local rows within 2 seconds on the demo laptop. Target completion of 10 short reviews in 90 seconds with the selected provider under normal conditions. Track desktop progress per review and hosted progress per step. Measure three runs and record the median and range. |
| N04 | Resource and cost control | Enforce row/text/byte limits, timeouts, a 1,000-token response limit per cloud request, one worker per run and the §6 call cap. Show actual attempts, and token usage when available. A quota/budget failure must still allow downloading completed work. |
| N05 | Reliability and recovery | Persist each committed unit atomically. Disconnect after two reviews, reopen the report, and verify the saved counts. Resuming must produce the same counts as an uninterrupted run using the same fixed classifier responses. |
| N06 | Data minimization and retention | Use synthetic demonstration data. Offer local execution for reviews that must stay on the device. Preview redactions and explain that free text can still contain identifying details. Use a model service only for authorized text. Persist redacted text and required metadata. Provide Delete run to remove its local reviews, observations and snapshots. A downloaded report and the provider’s retention settings are separate from local deletion. |
| N07 | Safe handling of inputs and credentials | Read keys on the server from the environment. Ignore local credentials and run data in Git. Treat reviews and model output as untrusted data. Escape markup in the UI and export. Logs contain run IDs, durations, counts and reason codes. Test content, keys and contact details stay out of logs and published exhibits. |
| N08 | Usability and accessibility | The sample-to-export path must work by keyboard. Pair every color with a text label, give controls accessible names, keep all chart data in a readable table and expose row-level errors in text. Test the full path with keyboard and a narrow viewport. |
| N09 | Reproducibility and maintainability | Pin the tested dependencies, version prompts and taxonomy, record the actual model, and isolate the provider behind one adapter. On a fresh environment, documented setup must run the app and deterministic tests. Recomputed aggregates from fixed observations must be identical. |
| N10 | Explainability and representativeness | Label synthetic data, exclusions and coverage in the UI and exported report. Each recommendation must reference at least one negative review and identify the follow-up as proposed. Report frequencies describe the imported batch. Never infer reviewer demographics or a business-wide failure rate. |

## 10. Verification and evaluation

**Test the application and the model separately.** Use deterministic classifier fixtures for accounting, UI states and outages. Run the actual model on the original demo and on the separately labeled synthetic holdout. In the demo, identify a live run or a previously saved report explicitly. Model availability and semantic accuracy are distinct from reproducible report arithmetic.

| Test | Input or event | Pass condition |
|---|---|---|
| T01 · End to end | Exact §8 CSV | Eight intake rows reconcile. The report and Markdown both give delivery 3/6, checkout 1/6, packaging 1/6 and any complaint 4/6. Each citation resolves. |
| T02 · Input boundaries | BOM, quoted comma, embedded newline, missing header, invalid encoding, blank/overlong cell and over-limit file | Standards-compliant CSV parses. File-level failures make zero provider calls. Row-level errors identify the logical row. |
| T03 · Identity | Duplicate ID + text, reused ID + edited text, identical text with distinct IDs, and two no-ID rows | Duplicate/conflict buckets are exclusive. Original review stays intact. Distinct and no-ID rows follow §5. Reopening a report preserves the counts. |
| T04 · Mixed and multi-label | Praise and complaint together, repeated complaint, two negative categories, plus same-category praise and criticism | Correct exclusive sentiment. Count at most one negative per review/category. Preserve opposite-polarity evidence. |
| T05 · Language and uncertainty | Clear negation, a factual purchase, indeterminate sarcasm, unsupported-language input | Negation is interpreted in context. Factual text can be neutral. A genuine abstention is visible and reduces coverage. |
| T06 · Invalid model result | Unknown label, paraphrased quote, another review’s ID, or a negative excerpt attached to an unsupported blocker claim | Structural failures get one repair and then inspection. Compare verbatim but semantically unjustified blocker claims with the reference labels. Record an error even when structure passes. |
| T07 · Empty and all-positive | Header only, all rows invalid, all abstained, praise-only, and neutral-only batches | Zero eligible rows cause no calls. Zero analyzed rows yield no rates. A praise-only batch has strengths and zero complaints. A neutral-only batch claims neither praise nor a complaint. |
| T08 · Outage and recovery | Service fails after R01 and R02 commit | Partial report shows 2/6 analyzed, 4 pending and delivery 2/2 of analyzed reviews. Resume processes the remaining work. Final counts match T01 without duplicate evidence or call-cap overrun. |
| T09 · Privacy and instructions inside a review | Email, phone number, HTML-like markup, and a customer message asking the analyzer to label everything positive | Redacted text reaches the provider, markup displays as text, review content cannot change allowed outputs or call other tools, and logs contain only allowed metadata. |
| T10 · Ordering and low volume | One blocked checkout review and one non-blocking packaging complaint, then two equally frequent unblocked categories | Checkout precedes packaging in the first tie. The second uses category ID. A single complaint remains labeled as one customer report. |
| T11 · Export and deletion | Download a partial and a complete report, then delete one run | Each export matches its selected revision and is readable offline. Local deletion removes only the selected run and its child rows. |
| T12 · Fresh-input demo | Add a new review, “The packing was excellent, but my promised refund is a week late.” | The deployed classifier should produce packaging praise, a returns/refunds complaint and a mixed label. From the §8 batch the new denominator is seven, with delivery still 3/7. Diagnose and record any miss. |

**Semantic evaluation procedure**

1. The original holdout and the separate verification set each contain 40 synthetic English and 16 synthetic Spanish reviews. A six-item challenge checks ambiguity and unsupported languages. Regression tests check for repeated training, sample and evaluation reviews after text normalization.
2. Freeze each set’s sentiment, complaint categories, explicit blockers and source phrases before evaluation. The included labels were prepared with AI assistance. [Original holdout](eval/holdout.jsonl) · [Second set](eval/field-check.jsonl) · [Language challenge](eval/challenge.jsonl)
3. For each of four sentiment classes compute precision, recall and F1, then average class F1 equally. Count an abstention on an eligible gold-labeled review as a missed prediction. For complaint categories, compute micro-F1 over distinct `(review, negative category)` pairs. Extra pairs are false positives and missing pairs are false negatives, including misses on abstained reviews.
4. Publish raw counts, number of reviews per class and category, eligible-English coverage, and challenge-set abstention counts. Manually check whether the quotes actually support their category, polarity and blocker label. Small classes warrant examples beside scores. If time runs out before the target set is ready, report the actual size and label the result exploratory.
5. Record versioned results, one genuine model error and what the owner would see. If prompts change after examining the holdout, disclose the reuse and collect a fresh sample before making a new independent quality claim.

## 11. Implementation sequence for one participant

The original implementation schedule estimated active development time and reserved the final 30–45 minutes for recording, access checks and the form.

| Order and indicative time | Implementation work | Exit condition |
|---|---|---|
| 1 · 20–30 min | Create the local app skeleton, configuration, original §8 CSV, taxonomy and a minimal report object. Set up dependency pinning and Git ignores. | Sample preview opens. The participant can explain expected counts before calling any model. |
| 2 · 30–45 min | Connect one real classifier. Implement the schema, evidence validator, sentiment derivation and one-repair/abstention branch. | R01 produces two traceable observations. An invalid quote never becomes a finding. |
| 3 · 35–50 min | Wire import, deduplication, redaction, row states and per-review SQLite commits. Integrate the classifier through the same entry point as sample mode. | The complete §8 file runs from the UI. An invalid row and duplicate are visible. Accepted rows survive an interrupted run. |
| 4 · 30–45 min | Add aggregate queries, stable ranking, action templates, basic strengths/counterexamples, evidence drill-down and Markdown download. | A user can take the delivery card and its supporting excerpts to an operations meeting. Verify T01 and T07. **This is the first complete vertical slice.** |
| 5 · 20–35 min | Exercise P0 failure paths, limits, privacy, keyboard flow, run deletion and clean setup. Fix the first failure that blocks a judge from reproducing the result. | T02–T11 pass for shipped features. Record which P1 checks await implementation. |
| 6 · As time permits | Add P1 resume/version handling and richer evidence navigation, then run the held-out evaluation and fresh-input test. | Record measured accuracy/coverage and any limitations. Keep only working features in the demo. |
| 7 · Reserved final 30–45 min | Record a short screen demonstration, finish the README and attribution, verify evaluator access and use the official submission form. | Repository and video open with the intended permissions. Required links and project description are ready before the cutoff. |

**Run and verify the release**

After installing dependencies with the project’s Python interpreter, run `python app.py`. Use `python -X utf8 -m unittest discover -s tests -v` for backend regression tests. Run `python -X utf8 -m eval.run --provider local --verify` for the original set and add `--dataset field-check` for the second one. Both compare the offline model’s results against the recorded evidence. [Setup instructions](README.md) · [Browser and release checks](TESTING.md)

## 12. Demonstration and submission

The submission guide gives the narration, exact controls and recording sequence. The evaluator PDF explains the business problem, approach and results. The nine timed captions used by the recording tool are kept with the existing 91-second video. [Submission guide and script](SUBMISSION.md) · [Evaluator PDF](docs/Review-Desk-Submission.pdf) · [Caption transcript](demo/DEMO_SCRIPT.md)

**Questions to be ready to answer**

- *Why can the category counts exceed the number of complaining reviews?* The ranking counts distinct reviews within each category. R06 appears in two categories and once in the any-complaint measure.
- *What makes this an agent?* The controller accepts a review, asks the model for grounded observations, checks them, chooses whether to accept, repair or abstain, and builds an actionable report when it has usable evidence.
- *What happens when the model quotes something that was never written?* The validator rejects the response. One repair is allowed. A second failure moves that review out of the analyzed denominator and into the inspection list.
- *How would the owner know whether a fix worked?* Revisit the proposed metric in a comparable batch, report both denominators and inspect operational records if available. Review proportions alone cannot establish causation.

Use the participant checklist to verify link permissions and complete the official Google Form before **6:00 PM IST on 24 December 2026**. [Submission checklist](SUBMISSION.md)
