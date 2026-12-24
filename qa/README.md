# Browser acceptance tests

The suite drives Review Desk through real browser controls. The local run starts an isolated FastAPI server and SQLite database for each rendering engine. Uploads use synthetic text. The hosted run opens a new browser profile, exercises the deployed application and checks isolation from a second browser profile.

From the project folder, install the Python dependencies as described in the main guide. Then run the following commands with Node.js 20 or newer.

```sh
cd qa
npm ci
npx playwright install chromium firefox webkit
npm test
```

On Linux, Playwright's `npx playwright install --with-deps chromium firefox webkit` also installs the engines' system libraries. The harness finds the project's `.venv` automatically. Set `REVIEW_PYTHON` to select another interpreter with the app dependencies installed.

### Production and accessibility

```sh
node browser.cjs --hosted --base-url https://growathon-2026-review-desk.vercel.app --expect-model shop-review-knn-en-es-2
node hosted-storage.cjs https://growathon-2026-review-desk.vercel.app chromium,firefox,webkit results-production-storage.json
node hosted-upgrade.cjs https://growathon-2026-review-desk.vercel.app
```

The default JSON evidence files are [local browser results](results-local.json) and [production browser results](results-hosted.json). Use `--output` for a separate run. An unsuccessful scenario returns a nonzero process exit code and identifies the failing assertion. The report records the browser versions, elapsed times and accessibility findings.

| User workflow | Browser assertions |
|---|---|
| Start and navigate | Empty history, one-click sample, disabled initial analysis, keyboard selection, and render widths from 320 to 1920 pixels. |
| Import reviews | File chooser and drag-and-drop, sample diagnostics, absent header, invalid encoding, size and row caps, no data rows, duplicate and conflicting IDs, optional date errors, and redaction of email, phone and unused fields. |
| Analyze and inspect | Six accepted reviews, the four sentiment totals, four distinct complaining reviews, ranked delivery/checkout/packaging cards, an explicit blocker, grounded R04 praise, R01 mixed feedback, filtered evidence, and a Spanish quote. |
| Use the report | Exact Markdown download, owner and follow-up, praise-only and empty reports, two dated periods with different denominators, and validation of overlapping periods. |
| Correct and retain | Reasoned correction, preservation of the prior export byte-for-byte, stale competing edit rejection, persistence after refresh, cancellation and confirmation of deletion, and navigation to a deleted run. |
| Recover | In local mode, authorization resets for each upload, a missing key preserves the editable preview, a simulated quota interruption exposes a partial result, and resume finishes the same run. A deliberately delayed preview tests ordering. |
| Isolate visitors | In public mode, a second fresh profile sees an empty history and cannot open the first profile's run. Reloading in the owning profile retains the report. |
| Accessibility | Chromium runs axe-core's WCAG A/AA rules through 2.2 on intake, preview, overview, evidence, evidence opened from a priority, periods, revisions and history. The suite separately exercises keyboard navigation, focus return, the deletion dialog, responsive layout, and browser exceptions. |

The deterministic failure scenario swaps the Gemini adapter for a controlled quota interruption **only inside the isolated test server**. Classification there still uses the real included local model. Live accuracy is measured separately in [the model evaluation](../eval/results-gemini.json). Automated accessibility checks cover detectable rules; screen-reader usability and human review remain distinct checks.

### Re-record the demonstration

Install FFmpeg with H.264 encoding and subtitle rendering, then run `node record.cjs` from this folder. It reads the nine spoken lines from the presenter script, records real Chromium interactions, and checks the three supporting sources, positive counterexample, downloaded Markdown and new refund finding. It writes the MP4 and updates the script's timestamps from the actual capture. The default is an isolated desktop instance. Set `REVIEW_DEMO_URL` to a running hosted emulator to capture the public edition. [Demonstration MP4](../demo/review-desk-demo.mp4) · [Timed script](../demo/DEMO_SCRIPT.md)
