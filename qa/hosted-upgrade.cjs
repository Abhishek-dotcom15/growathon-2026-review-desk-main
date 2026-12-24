"use strict";

// Replay a synthetic visitor's IndexedDB captured from the live v1 release.
// Run with: node qa/hosted-upgrade.cjs [site-url] [result-json]
const { chromium, firefox, webkit } = require("playwright");
const { expect } = require("playwright/test");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { gunzipSync } = require("node:zlib");
const { createHash } = require("node:crypto");
const { download, upload } = require("./browser.cjs");

const origin = new URL(process.argv[2] || "http://127.0.0.1:8765").origin;
const output = process.argv[3] || path.join(__dirname, "results-production-upgrade.json");
const priorModel = "shop-review-knn-en-es-1", newModel = "shop-review-knn-en-es-2";
const reviewText = "My first payment went through twice.";

async function verify(engine, database, prior) {
  const browser = await engine.launch();
  try {
    const context = await browser.newContext({ storageState: {
      cookies: [], origins: [{ origin, localStorage: [], indexedDB: [database] }]
    }});
    const page = await context.newPage();
    await page.goto(origin + "/#run/" + prior.id);
    await expect(page.locator("#report-subtitle")).toContainText(priorModel);
    await expect(page.locator(".priority-card").first()).toContainText("8/8");
    await page.getByRole("button", {name: "Resume analysis", exact: true}).click();
    await expect(page.locator(".priority-card").first()).toContainText("9/9");
    const resumed = await page.evaluate(id => window.reviewHosted.api("/api/runs/" + id + "/report"), prior.id);
    assert.equal(resumed.run.model, priorModel);
    assert.equal(resumed.coverage.analyzed, 9);
    assert.deepEqual(resumed.cards.map(c => [c.category,c.count]), [["other",9]]);

    await page.locator('[data-tab="revisions"]').click();
    await page.getByRole("button", {name: "View revision " + prior.revision, exact: true}).click();
    await expect(page.locator("#report-meta")).toContainText("Revision " + prior.revision);
    assert.equal(await download(page), prior.markdown);
    const archived = await page.evaluate(({id,revision}) =>
      window.reviewHosted.api("/api/runs/" + id + "/report?revision=" + revision),
    {id: prior.id, revision: prior.revision});
    assert.deepEqual(archived, prior.report);

    await page.locator("#nav-workspace").click();
    await upload(page, "new-payment.csv", "text\n" + reviewText);
    await expect(page.locator("#preview-table")).toContainText(reviewText);
    await page.locator("#analyze").click();
    await expect(page.locator("#report-subtitle")).toContainText(newModel);
    await expect(page.locator(".priority-card").first()).toContainText("1/1");
    const id = new URL(page.url()).hash.split("/").at(-1);
    const fresh = await page.evaluate(id => window.reviewHosted.api("/api/runs/" + id + "/report"), id);
    assert.equal(fresh.run.model, newModel);
    assert.deepEqual(fresh.cards.map(c => [c.category,c.count]), [["price_billing",1]]);
    return {version: browser.version(), resumedModel: resumed.run.model,
      previouslyAnalyzed: prior.report.coverage.analyzed, analyzedAfterResume: resumed.coverage.analyzed,
      resumedCategory: resumed.cards[0].category, archivedReportUnchanged: true, archivedMarkdownUnchanged: true,
      freshModel: fresh.run.model, freshCategoryForSameText: fresh.cards[0].category};
  } finally { await browser.close(); }
}

(async () => {
  const fixture = await fs.readFile(path.join(__dirname, "fixtures", "v1-synthetic-workspace.json.gz"));
  const database = JSON.parse(gunzipSync(fixture));
  const snapshots = database.stores.find(store => store.name === "snapshots").records;
  const prior = snapshots.find(row => row.value.revision === 2).value;
  assert.equal(prior.report.run.model, priorModel);
  assert.equal(prior.report.coverage.analyzed, 8);
  assert.equal(prior.report.coverage.eligible, 9);
  assert.ok(prior.document.reviews.every(row => row.text === reviewText));
  const result = {target: origin, measuredAt: new Date().toISOString(),
    fixtureSha256: createHash("sha256").update(fixture).digest("hex"), engines: {}};
  for (const engine of [chromium,firefox,webkit]) {
    try {
      result.engines[engine.name()] = await verify(engine, database, prior);
      console.log("PASS", engine.name(), "v1 resume, archived report and export, v2 classification");
    } catch (error) {
      result.engines[engine.name()] = {error: error.message};
      console.error("FAIL", engine.name(), error.message);
      process.exitCode = 1;
    }
  }
  await fs.writeFile(output, JSON.stringify(result, null, 2) + "\n");
})().catch(error => {console.error(error); process.exitCode = 1;});
