"use strict";

// Start node build-hosted.mjs and python -m api.index --port 8765 first.
// Pass an anonymous production URL to repeat the same browser-isolation checks there.
const {chromium, firefox, webkit} = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");

const base = process.argv[2] || "http://127.0.0.1:8765";
const targets = (process.argv[3] || "chromium,firefox,webkit").split(",");
const output = process.argv[4] || path.join(__dirname, "results-hosted-storage.json");

async function api(page, url, method = "GET", data) {
  const reply = await page.evaluate(async ({url, method, data}) => {
    const body = data === undefined ? undefined : typeof data === "string" ? data : JSON.stringify(data);
    // Handle expected application errors within the browsing context, as the UI
    // does. Firefox otherwise surfaces a rejected evaluate() as a page exception.
    try { return {value: await window.reviewHosted.api(url, {method, body})}; }
    catch (error) { return {error: error.message}; }
  }, {url, method, data});
  if (reply.error) throw new Error(reply.error);
  return reply.value;
}

async function scenario(engine) {
  const browser = await engine.launch();
  const owner = await browser.newContext(), other = await browser.newContext();
  const tab = await owner.newPage(), sibling = await owner.newPage(), stranger = await other.newPage();
  const pages = [tab, sibling, stranger];
  const errors = [];
  for (const page of pages) page.on("pageerror", e => errors.push(e.message));
  const completed = [];
  const pass = name => { completed.push(name); console.log("PASS", engine.name(), name); };
  try {
    for (const page of pages) page.setDefaultTimeout(20000);
    await Promise.all(pages.map(page => page.goto(base)));
    const csv = "review_id,text\n" + Array.from({length:12}, (_,i) =>
      "order-" + i + ",Delivery was late.").join("\n");
    const {id} = await api(tab, "/api/runs?provider=local&sample=false", "POST", csv);
    const run = "/api/runs/" + id;
    await api(tab, run + "/analyze", "POST");
    const progress = await api(tab, run + "/progress");
    assert.equal(progress.states.analyzed, 8);
    assert.equal(progress.active, true);
    await tab.reload();
    assert.equal((await api(tab, run + "/report")).coverage.analyzed, 8);
    assert.equal((await api(tab, run + "/progress")).active, false);
    await api(tab, run + "/analyze", "POST");
    assert.equal((await api(tab, run + "/progress")).states.analyzed, 12);
    pass("A mid-analysis reload retains eight results and resumes to twelve");
    assert.equal((await api(sibling, "/api/runs")).length, 1);
    assert.equal((await api(stranger, "/api/runs")).length, 0);
    await assert.rejects(api(stranger, run + "/report"), /unavailable/);
    pass("A second tab shares this profile’s run; another visitor cannot open it by ID");
    const full = await api(tab, run + "/report");
    const edit = {review_id:"R01", observation_index:0, category:"other", polarity:"negative",
      reason:"Inspect this case separately", revision:full.revision};
    const both = await Promise.allSettled([api(tab, run+"/correct", "POST", edit),
      api(sibling, run+"/correct", "POST", edit)]);
    assert.equal(both.filter(r => r.status === "fulfilled").length, 1);
    const latest = await api(sibling, run + "/report");
    assert.equal(latest.cards.find(c => c.category === "delivery").count, 11);
    assert.equal((await api(tab, run + "/report?revision="+full.revision)).cards[0].count, 12);
    pass("Concurrent edits commit exactly once and preserve the previous immutable revision");
    await tab.goto(base + "/#run/" + id);
    await tab.waitForFunction(() => document.getElementById("export").getAttribute("href")?.startsWith("blob:"));
    const download = tab.waitForEvent("download");
    await tab.locator("#export").click();
    const saved = await download;
    const content = await fs.readFile(await saved.path(), "utf8");
    assert.ok(content.includes("11/12 (91.7%)"));
    assert.ok(content.includes("Inspect this case separately"));
    pass("The real download contains the selected corrected revision and its source-backed denominator");
    await api(sibling, run, "DELETE");
    await tab.reload();
    await tab.waitForFunction(() => location.hash === "#history");
    assert.equal((await api(tab, "/api/runs")).length, 0);
    assert.equal((await api(stranger, "/api/runs")).length, 0);
    assert.deepEqual(errors, []);
    pass("Deletion persists across reloads without page exceptions");
    return completed;
  } finally {
    await browser.close();
  }
}

(async () => {
  const result = {target:new URL(base).origin, measuredAt:new Date().toISOString(), engines:{}};
  for (const name of targets) {
    try { result.engines[name] = {passed:await scenario({chromium,firefox,webkit}[name])}; }
    catch (e) { result.engines[name] = {error:e.message}; process.exitCode = 1; }
  }
  await fs.writeFile(output, JSON.stringify(result,null,2) + "\n");
  console.log(JSON.stringify(result,null,2));
})().catch(e => { console.error(e.message); process.exitCode = 1; });
