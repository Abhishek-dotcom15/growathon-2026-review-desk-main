"use strict";

const { chromium, firefox, webkit } = require("playwright");
const { expect } = require("playwright/test");
const axe = require("axe-core");
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const fs = require("node:fs/promises");
const { existsSync } = require("node:fs");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");
const { parseArgs } = require("node:util");

const root = path.resolve(__dirname, "..");
const { values: args } = parseArgs({ args: require.main === module ? process.argv.slice(2) : [], options: {
  browsers: { type: "string", default: "chromium,firefox,webkit" },
  "base-url": { type: "string" },
  "expect-model": { type: "string" },
  hosted: { type: "boolean", default: false },
  output: { type: "string" },
} });
const output = args.output || path.join(__dirname, args.hosted ? "results-hosted.json" : "results-local.json");
const results = { measuredAt: new Date().toISOString(), target: args.hosted ? "hosted" : "local",
  engines: {}, models: {}, checks: [], accessibility: [] };
if (args["base-url"]) results.origin = new URL(args["base-url"]).origin;
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const engines = { chromium, firefox, webkit };

async function startServer(dir) {
  const socket = net.createServer();
  await new Promise(resolve => socket.listen(0, "127.0.0.1", resolve));
  const port = socket.address().port;
  await new Promise(resolve => socket.close(resolve));
  const candidate = path.join(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
  const python = process.env.REVIEW_PYTHON || (existsSync(candidate) ? candidate : "python");
  const env = { ...process.env, PYTHONUTF8: "1" };
  delete env.OPENAI_API_KEY;
  delete env.GEMINI_API_KEY;
  const child = spawn(python, [path.join(__dirname, "local_server.py"), "--port", String(port),
    "--database", path.join(dir, "browser.sqlite3")], { cwd: root, env, windowsHide: true, stdio: "pipe" });
  let diagnostic = "";
  child.stderr.on("data", data => { diagnostic = (diagnostic + data).slice(-1600); });
  const url = "http://127.0.0.1:" + port;
  try {
    let lastError = "";
    for (let i = 0; i < 450; i++) {
      if (child.exitCode !== null) throw Error("Test server exited. " + diagnostic);
      try {
        const resp = await fetch(url);
        if (resp.ok) return { url, child };
        lastError = "HTTP " + resp.status;
      } catch (error) { lastError = String(error.cause || error); }
      await sleep(100);
    }
    throw Error("Could not start the isolated server. " + lastError + " " + diagnostic);
  } catch (error) { await stopServer(child); throw error; }
}

async function stopServer(child) {
  if (!child || child.exitCode !== null) return;
  const ended = new Promise(resolve => child.once("exit",resolve));
  // Closing stdin lets Uvicorn exit cleanly through Windows virtual-environment launchers.
  child.stdin.end();
  const timer=setTimeout(()=>child.kill(),8000);
  try { await ended; } finally { clearTimeout(timer); }
}

async function check(name, engine, fn) {
  const start = Date.now();
  try {
    await fn();
    results.checks.push({ engine, name, status: "pass", ms: Date.now() - start });
    console.log("PASS", engine, name);
  } catch (err) {
    const detail = String(err.message).replace(/\x1b\[[0-9;]*m/g, "").slice(0, 1800);
    results.checks.push({ engine, name, status: "fail", detail, ms: Date.now() - start });
    console.error("FAIL", engine, name, detail);
  }
}

async function audit(page, engine, screen) {
  await page.evaluate(axe.source);
  const report = await page.evaluate(async () => {
    const result = await window.axe.run(document, { runOnly: { type: "tag",
      values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] } });
    return { rulesPassed: result.passes.length, violations: result.violations.map(v => ({
      id: v.id, impact: v.impact, targets: v.nodes.map(n => n.target.join(" ")).slice(0, 8)
    })) };
  });
  results.accessibility.push({ engine, screen, ...report });
  assert.equal(report.violations.length, 0, JSON.stringify(report.violations));
}

async function noOverflow(page, screen) {
  const size = await page.evaluate(() => {
    const viewport = document.documentElement.clientWidth, content = document.documentElement.scrollWidth;
    const overflowing = content > viewport + 1 ? [...document.body.querySelectorAll("*")].filter(node => {
      const box = node.getBoundingClientRect();
      return box.width && (box.right > viewport + 1 || box.left < -1);
    }).slice(0, 10).map(node => ({
      element: node.id || node.className || node.tagName,
      right: Math.round(node.getBoundingClientRect().right)
    })) : [];
    return {content, viewport, overflowing};
  });
  assert.ok(size.content <= size.viewport + 1, screen + ": " + JSON.stringify(size));
}

async function tabTo(page, id) {
  for (let i = 0; i < 45; i++) {
    if (await page.locator(id).evaluate(e => e === document.activeElement)) return;
    await page.keyboard.press("Tab");
  }
  throw Error("Keyboard did not reach " + id);
}
const upload = (page, name, contents) => page.locator("#upload").setInputFiles({
  name, mimeType: "text/csv", buffer: Buffer.isBuffer(contents) ? contents : Buffer.from(contents)
});
async function download(page) {
  const event = page.waitForEvent("download");
  await page.locator("#export").click();
  const file = await event;
  assert.ok(file.suggestedFilename().endsWith(".md"));
  const chunks = [];
  const stream = await file.createReadStream();
  for await (const chunk of stream) chunks.push(chunk);
  return Buffer.concat(chunks).toString("utf8");
}
async function sampleReport(page) {
  await page.locator("#try-sample").click();
  await expect(page.locator("#preview-panel")).toBeVisible();
  await page.locator("#analyze").click();
  await expect(page.locator(".priority-card").first()).toContainText("Delivery");
}
async function fresh(page, base) {
  await page.goto(base);
  await expect(page.locator("#try-sample")).toBeVisible();
}

async function suite(engine) {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), "review-desk-qa-"));
  let child, browser;
  try {
    const server = args["base-url"] ? { url: args["base-url"] } : await startServer(dir);
    child = server.child;
    const base = server.url.replace(/\/$/, "");
    browser = await engines[engine].launch({ headless: true });
    results.engines[engine] = browser.version();
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "en-US", reducedMotion: "reduce" });
    const page = await ctx.newPage();
    page.setDefaultTimeout(7000);
    const uncaught = [], consoleErrors = [];
    page.on("pageerror", e => uncaught.push(e.message));
    page.on("console", m => {
      if (m.type() === "error" && !/Failed to load resource|Load failed.*status|server responded with a status/i.test(m.text()))
        consoleErrors.push(m.text().slice(0, 150));
    });
    await check("Empty history and one-click sample exploration",engine,async () => {
      await fresh(page,base);
      if (!args["base-url"] || args.hosted) {
        await page.locator("#nav-history").click();
        await expect(page.locator("#history-list")).toContainText(/no saved runs/i);
        await page.locator("#nav-workspace").click();
      }
      await page.locator("#explore-sample").click();
      await expect(page.locator(".priority-card")).toHaveCount(3);
      await expect(page.locator(".summary-card")).toContainText("3 of 6");
      const model = (await page.locator("#report-subtitle").innerText()).split(" · ").at(-1);
      assert.match(model, /^\S+$/);
      if (args["expect-model"]) assert.equal(model, args["expect-model"]);
      results.models[engine] = model;
    });
    await check("Keyboard intake, accessible controls and sample diagnostics", engine, async () => {
      await fresh(page, base);
      await expect(page.locator("#analyze")).toBeDisabled();
      await noOverflow(page, "desktop intake");
      await tabTo(page, "#try-sample");
      await page.keyboard.press("Enter");
      await expect(page.locator("#preview-table tbody tr")).toHaveCount(6);
      const diagnostic = await page.locator("#preview-diagnostics").textContent();
      assert.match(diagnostic,/duplicate/i);
      assert.match(diagnostic,/invalid/i);
      await tabTo(page, "#analyze");
      await page.keyboard.press("Enter");
      await expect(page.locator(".priority-card")).toHaveCount(3);
    });
    await check("Improvement report, exact citations, strengths, ranking and count reconciliation", engine, async () => {
      await fresh(page, base);
      await sampleReport(page);
      const markdown = await download(page);
      for (const text of ["8 rows received", "6 accepted", "1 duplicates", "1 invalid", "Any complaint · 4/6",
        "| Negative | 3 |", "| Positive | 1 |", "| Neutral | 1 |", "| Mixed | 1 |",
        "## 1. Delivery", "## 2. Checkout", "## 3. Packaging", "3/6 (50.0%)",
        "R01, R02, R06", "Contrasting experience · R04", "Suggested owner", "Follow-up"]) assert.ok(markdown.includes(text), text);
      await page.locator(".priority-card").first().getByRole("button", { name: "R04", exact: true }).first().click();
      await expect(page.locator("#source-R04 mark").first()).toContainText(/on time/i);
      await expect(page.locator(".evidence-card")).toHaveCount(1);
      await page.getByRole("button", {name: "Clear filters"}).click();
      await page.getByLabel("Category", {exact: true}).selectOption("delivery");
      await page.getByLabel("Polarity", {exact: true}).selectOption("negative");
      await expect(page.locator(".evidence-card")).toHaveCount(3);
      await noOverflow(page, "desktop evidence");
    });
    await check("Keyboard drill-down reconciles Delivery to three cited complaints and restores its priority", engine, async () => {
      await fresh(page, base);
      await sampleReport(page);
      const delivery = page.locator(".priority-card").filter({has: page.getByRole("heading", {name: /Delivery/})});
      const origin = delivery.getByRole("button", {name: "View 3 supporting reviews", exact: true});
      await tabTo(page, ".priority-card:first-child .issue-evidence");
      await expect(origin).toBeFocused();
      await page.keyboard.press("Enter");
      await expect(page.locator("#evidence-context-title")).toBeFocused();
      await expect(page.locator("#evidence-context-title")).toBeInViewport();
      await expect(page.getByLabel("Category", {exact: true})).toHaveValue("delivery");
      await expect(page.getByLabel("Polarity", {exact: true})).toHaveValue("negative");
      await expect(page.getByLabel("Analysis state", {exact: true})).toHaveValue("");
      await expect(page.getByLabel("Review", {exact: true})).toHaveValue("");
      assert.deepEqual(await page.locator(".evidence-card").evaluateAll(cards => cards.map(card => card.id)),
        ["source-R01", "source-R02", "source-R06"]);
      await expect(page.locator("#source-R01 mark").first()).toContainText(/delivery/i);
      await expect(page.locator("#source-R06 mark").first()).toContainText(/late/i);
      await expect(page.locator("#source-R06 mark")).not.toContainText([/crushed/i]);
      await page.getByLabel("Analysis state", {exact: true}).selectOption("pending");
      await expect(page.locator(".evidence-card")).toHaveCount(0);
      await expect(page.getByText("No reviews match these filters.", {exact: true})).toBeVisible();
      await page.getByRole("button", {name: "Clear filters", exact: true}).click();
      await expect(page.locator(".evidence-card")).toHaveCount(6);
      await page.getByRole("button", {name: "Back to Delivery priority", exact: true}).focus();
      await page.keyboard.press("Enter");
      await expect(origin).toBeFocused();
      await expect(delivery).toContainText("3/6");
    });
    await check("Narrow-screen source navigation preserves individual citations and single-review priorities", engine, async () => {
      await page.setViewportSize({width:320, height:740});
      try {
        await fresh(page, base);
        await sampleReport(page);
        const delivery = page.locator(".priority-card").filter({has: page.getByRole("heading", {name: /Delivery/})});
        const counterexample = delivery.getByRole("button", {name: "R04", exact: true});
        await counterexample.click();
        await expect(page.locator("#source-R04")).toBeFocused();
        await expect(page.locator("#source-R04 mark").first()).toContainText(/on time/i);
        await expect(page.getByLabel("Polarity", {exact: true})).toHaveValue("positive");
        await noOverflow(page, "320px contrasting review");
        await page.getByRole("button", {name: "Back to Delivery priority", exact: true}).click();
        await expect(counterexample).toBeFocused();
        await expect(counterexample).toBeInViewport();
        const checkout = page.locator(".priority-card").filter({has: page.getByRole("heading", {name: /Checkout/})});
        const nextOrigin = checkout.getByRole("button", {name: "View 1 supporting review", exact: true});
        await nextOrigin.click();
        await expect(page.getByLabel("Category", {exact: true})).toHaveValue("checkout");
        await expect(page.getByLabel("Review", {exact: true})).toHaveValue("");
        await expect(page.locator(".evidence-card")).toHaveCount(1);
        await expect(page.locator("#source-R03")).toContainText("Explicit blocker");
        await noOverflow(page, "320px category evidence");
        await page.getByRole("button", {name: "Back to Checkout priority", exact: true}).click();
        await expect(nextOrigin).toBeFocused();
        await expect(nextOrigin).toBeInViewport();
      } finally { await page.setViewportSize({width:1440, height:900}); }
    });
    await check("Audited correction, prior revision export, stale edit and period comparison", engine, async () => {
      await fresh(page, base);
      await sampleReport(page);
      const initialExport = await download(page);
      const initialRevision = Number(initialExport.match(/\brevision (\d+)/i)[1]);
      const stale = await ctx.newPage();
      await stale.goto(page.url());
      await expect(stale.locator(".priority-card")).toHaveCount(3);
      await stale.locator('[data-tab="evidence"]').click();
      const staleEdit = stale.locator("#source-R02");
      await staleEdit.locator("details summary").first().click();
      await staleEdit.getByLabel("New category").selectOption("packaging");
      await staleEdit.getByLabel("Reason for correction").fill("Concurrent synthetic draft.");
      await page.locator('[data-tab="evidence"]').click();
      const review = page.locator("#source-R02");
      await review.locator("details summary").first().click();
      await review.getByLabel("New category").selectOption("support");
      await review.getByLabel("Reason for correction").fill("Synthetic QA review of the category.");
      await review.getByRole("button", {name: "Save correction"}).click();
      await expect(page.locator("#report-meta")).toContainText("Revision " + (initialRevision + 1));
      await expect(page.locator("#report-content")).toContainText("Revision " + initialRevision);
      const corrected = await download(page);
      assert.ok(corrected.includes("Synthetic QA review of the category."));
      assert.ok(corrected.includes("Delivery / negative → Customer support / negative"));
      await staleEdit.getByRole("button", {name:"Save correction"}).click();
      await expect(stale.getByRole("alert")).toContainText(/revision|changed|stale/i);
      await stale.close();
      await page.getByRole("button", {name:"View revision " + initialRevision, exact:true}).click();
      await expect(page.locator("#report-meta")).toContainText("Revision " + initialRevision);
      assert.equal(await download(page), initialExport);
      await page.locator('[data-tab="evidence"]').click();
      await expect(page.getByText("Correct observation 1", {exact:true})).toHaveCount(0);
      await page.locator('[data-tab="periods"]').click();
      await page.locator("#period-start1").fill("2026-12-12");
      await page.locator("#period-end1").fill("2026-12-13");
      await page.locator("#period-start2").fill("2026-12-14");
      await page.locator("#period-end2").fill("2026-12-20");
      await page.locator("#report-content form button[type=submit]").click();
      await expect(page.locator("#report-content table tr").filter({hasText:"Delivery"})).toContainText(/100.0%/);
      await expect(page.locator("#report-content table tr").filter({hasText:"Delivery"})).toContainText(/25.0%/);
      await page.locator("#period-start2").fill("2026-12-13");
      await page.locator("#report-content form button[type=submit]").click();
      await expect(page.getByRole("alert")).toContainText(/non-overlapping/i);
    });
    await check("Drag and drop, praise-only results and unavailable dates",engine,async () => {
      await fresh(page,base);
      const transfer=await page.evaluateHandle(()=>{
        const dt=new DataTransfer();
        dt.items.add(new File(["text\nThe mug feels sturdy.\n"],"praise.csv",{type:"text/csv"}));
        return dt;
      });
      try { await page.locator("#drop-zone").dispatchEvent("drop",{dataTransfer:transfer}); }
      finally { await transfer.dispose(); }
      await expect(page.locator("#preview-table")).toContainText("The mug feels sturdy.");
      await page.locator("#analyze").click();
      await expect(page.locator("#report-meta")).toContainText(/Revision/i);
      const md=await download(page);
      assert.ok(md.includes("Any complaint · 0/1") && md.includes("Any praise · 1/1"));
      await expect(page.locator(".issue-evidence")).toHaveCount(0);
      const strength = page.locator("#strength-product");
      await strength.click();
      await expect(page.locator("#source-R01")).toBeFocused();
      await expect(page.locator("#source-R01 mark")).toContainText(/sturdy/i);
      await page.getByRole("button", {name:"Back to Product strength", exact:true}).click();
      await expect(strength).toBeFocused();
      await page.locator('[data-tab="periods"]').click();
      await expect(page.locator("#report-content")).toContainText(/two distinct dates/i);
    });
    await check("Malformed, over-limit and header-only CSV with recoverable empty report", engine, async () => {
      await fresh(page, base);
      for (const [name, csv, expected] of [
        ["missing.csv", "nothing\na\n", /headers|text/i],
        ["bad-encoding.csv", Buffer.from([0xff,0xff]), /UTF-8/i],
        ["large.csv", Buffer.alloc(1024*1024+1, "a"), /1 MiB/],
        ["many.csv", "text\n" + "acceptable\n".repeat(51), /50/]
      ]) {
        await upload(page, name, csv);
        await expect(page.getByRole("alert")).toBeVisible();
        await expect(page.getByRole("alert")).toContainText(expected);
        await expect(page.locator("#analyze")).toBeDisabled();
        await expect(page.locator("#preview-panel")).toBeHidden();
      }
      await upload(page, "empty.csv", "text\n");
      await expect(page.locator("#preview-panel")).toBeVisible();
      await page.locator("#analyze").click();
      await expect(page.locator("#report-meta")).toContainText(/Revision/i);
      const md = await download(page);
      assert.ok(md.includes("0/0 eligible reviews analyzed") && !md.includes("## 1."));
      await page.locator('[data-tab="evidence"]').click();
      await expect(page.getByText("This batch has no accepted reviews.", {exact:true})).toBeVisible();
      await expect(page.locator(".evidence-card")).toHaveCount(0);
    });
    await check("Custom upload with repeated IDs, conflicts, redaction and English/Spanish evidence", engine, async () => {
      await fresh(page, base);
      const csv = ["review_id,text,date,private", 'source-redacted-1,"The box was crushed. Contact jo@example.org or +1 212 555 0199.",2026-12-11,private-column',
        'source-redacted-1,"The box was crushed. Contact jo@example.org or +1 212 555 0199.",2026-12-11,private-column',
        "source-redacted-1,Changed review,2026-12-11,private-column", "b,La caja estaba aplastada.,2026-12-15,other",
        'c,"The packing was excellent, but my promised refund is a week late.",bad-date,other'].join("\n");
      await upload(page, "multilingual.csv", csv);
      await expect(page.locator("#preview-table tbody tr")).toHaveCount(3);
      const preview = await page.locator("#preview-panel").innerText();
      const privateStrings = ["source-redacted-1","jo@example.org","555 0199","private-column"];
      for (const text of privateStrings) assert.ok(!preview.includes(text), text);
      assert.match(preview,/\[email\]/);
      assert.match(preview,/\[phone\]/);
      await page.locator("#preview-diagnostics summary").click();
      await expect(page.locator("#preview-diagnostics")).toContainText(/conflict/i);
      await expect(page.locator("#preview-diagnostics")).toContainText(/date/i);
      await page.locator("#analyze").click();
      await expect(page.locator("#report-meta")).toContainText(/Revision/i);
      const md = await download(page);
      assert.ok(md.includes("1 duplicates, 1 conflicts"), md.slice(0,500));
      assert.ok(md.includes("Returns and refunds"));
      for (const text of privateStrings) assert.ok(!md.includes(text), text);
      await page.locator('[data-tab="evidence"]').click();
      await expect(page.locator("#source-R02")).toContainText("es");
      await expect(page.locator("#source-R02 mark").first()).toContainText(/aplastada/i);
      await expect(page.locator("#source-R03")).toContainText(/Mixed/i);
    });
    await check("History, refresh, cancel deletion, confirm deletion and post-deletion navigation", engine, async () => {
      await fresh(page, base);
      await sampleReport(page);
      const original = page.url();
      await page.reload();
      await expect(page.locator(".priority-card")).toHaveCount(3);
      await page.locator('[data-tab="revisions"]').click();
      await page.getByRole("button",{name:"Delete this run"}).click();
      await expect(page.getByRole("dialog")).toBeVisible();
      await expect(page.locator("#cancel-delete")).toBeFocused();
      await page.keyboard.press("Escape");
      await expect(page.getByRole("dialog")).toBeHidden();
      await page.getByRole("button",{name:"Delete this run"}).click();
      await page.locator("#confirm-delete").click();
      await expect(page.locator("#history-view")).toBeVisible();
      await page.goto(original);
      await expect(page.locator("#history-view")).toBeVisible();
      await expect(page.locator("#report-content .priority-card")).toHaveCount(0);
    });
    if (!args.hosted && !args["base-url"]) {
      await check("Cloud authorization, changing files, failed setup, paused run and resume", engine, async () => {
        await fresh(page, base);
        await page.locator("#try-sample").click();
        await expect(page.locator("#preview-panel")).toBeVisible();
        await page.locator("#provider").selectOption("gemini");
        await expect(page.locator("#analyze")).toBeDisabled();
        await page.locator("#consent").check();
        await expect(page.locator("#analyze")).toBeEnabled();
        await upload(page, "replacement.csv", "text\nThe mug is lovely.");
        await expect(page.locator("#source-tag")).toHaveText("replacement.csv");
        await expect(page.locator("#consent")).not.toBeChecked();
        await expect(page.locator("#analyze")).toBeDisabled();
        await page.locator("#provider").selectOption("openai");
        await page.locator("#consent").check();
        await page.locator("#analyze").click();
        await expect(page.getByRole("alert")).toContainText(/API key/i);
        await expect(page.locator("#preview-panel")).toBeVisible();
        await page.locator("#provider").selectOption("gemini");
        await page.locator("#try-sample").click();
        await expect(page.locator("#preview-table tbody tr")).toHaveCount(6);
        await page.locator("#consent").check();
        await page.locator("#analyze").click();
        await expect(page.locator("#resume-panel")).toContainText(/paused/i);
        const partial = await download(page);
        assert.ok(partial.includes("1/6 eligible reviews analyzed"));
        assert.ok(partial.includes("5 pending"));
        await page.reload();
        await page.getByRole("button", {name:"Resume analysis"}).click();
        await expect(page.locator(".priority-card")).toHaveCount(3);
        assert.ok((await download(page)).includes("6/6 eligible reviews analyzed"));
      });
      await check("Late preview response cannot replace a newer upload", engine, async () => {
        await fresh(page, base);
        let release, started, firstRequest = true;
        const blocked = new Promise(r => { release = r; });
        const seen = new Promise(r => { started = r; });
        await page.route("**/api/preview?sample=false", async route => {
          if (firstRequest) {
            firstRequest = false;
            started();
            await blocked;
          }
          await route.continue().catch(() => {});
        });
        try {
          await upload(page,"first.csv","text\nfirst pending file\n");
          await Promise.race([seen, sleep(8000).then(() => {throw Error("The first preview request did not arrive.");})]);
          await upload(page,"second.csv","text\nsecond current file\n");
          await expect(page.locator("#preview-table")).toContainText("second current file");
          release();
          await expect(page.locator("#source-tag")).toHaveText("second.csv");
          await expect(page.locator("#preview-table")).not.toContainText("first pending file");
        } finally { release(); await page.unroute("**/api/preview?sample=false"); }
      });
    }
    if (args.hosted) {
      await check("Hosted workspace isolation and reload durability",engine,async () => {
        await fresh(page,base);
        await sampleReport(page);
        const original = page.url();
        const isolated = await browser.newContext();
        try {
          const visitor = await isolated.newPage();
          await visitor.goto(original);
          await expect(visitor.locator("#history-view")).toBeVisible();
          await expect(visitor.getByRole("button",{name:"Open report"})).toHaveCount(0);
          await page.reload();
          await expect(page.locator(".priority-card")).toHaveCount(3);
        } finally { await isolated.close(); }
      });
    }
    await check("Phone, tablet and desktop layout plus portrait workflow", engine, async () => {
      await fresh(page, base);
      for (const width of [320,375,768,1024,1440,1920]) {
        await page.setViewportSize({width,height:812});
        await noOverflow(page, "intake width "+width);
      }
      await page.setViewportSize({width:320,height:812});
      try {
        await page.evaluate(() => document.documentElement.style.setProperty("--sans", "Verdana, DejaVu Sans, sans-serif"));
        await noOverflow(page, "narrow intake with wide fallback font");
        const bounds = await page.locator("#nav-history").boundingBox();
        assert.ok(bounds && bounds.x >= 0 && bounds.x + bounds.width <= 321 && bounds.height >= 40,
          "Run history stays visible and tappable at 320px");
      } finally {
        await page.evaluate(() => document.documentElement.style.removeProperty("--sans"));
      }
      await page.setViewportSize({width:375,height:812});
      await sampleReport(page);
      for (const tab of ["overview","evidence","periods","revisions"]) {
        await page.locator('[data-tab="'+tab+'"]').click();
        await noOverflow(page,"phone "+tab);
      }
      await page.locator("#nav-history").click();
      await noOverflow(page,"phone history");
      await page.setViewportSize({width:1440,height:900});
    });
    // Axe checks HTML semantics and computed colors in the actual rendering engine.
    // Chromium is the reference audit so engine differences do not multiply identical reports.
    if (engine === "chromium") {
      for (const screen of ["intake","preview","overview","evidence","priority evidence","periods","revisions","history"]) {
        await check("WCAG A/AA automated audit: "+screen,engine,async () => {
          await fresh(page,base);
          if (screen === "preview") {
            await page.locator("#try-sample").click();
            await expect(page.locator("#preview-panel")).toBeVisible();
          } else if (screen === "history") {
            await page.locator("#nav-history").click();
            await expect(page.locator(".history-row").first()).toBeVisible();
          } else if (screen !== "intake") {
            await sampleReport(page);
            if (screen === "priority evidence") {
              await page.getByRole("button", {name: "View 3 supporting reviews", exact: true}).click();
              await expect(page.locator("#evidence-context-title")).toBeFocused();
            } else {
              await page.locator('[data-tab="'+screen+'"]').click();
            }
          }
          await audit(page,engine,screen);
        });
      }
    }
    await check("No uncaught browser exceptions or unexpected console errors",engine,async () => {
      assert.deepEqual(uncaught,[]);
      assert.deepEqual(consoleErrors,[]);
    });
    await ctx.close();
  } finally {
    if (browser) await browser.close();
    await stopServer(child);
    await fs.rm(dir,{recursive:true,force:true,maxRetries:5,retryDelay:80});
  }
}

async function main() {
  if (args.hosted && !args["base-url"]) throw Error("--hosted requires --base-url");
  for (const engine of args.browsers.split(",")) {
    if (!engines[engine]) throw Error("Unknown browser " + engine);
    try { await suite(engine); }
    catch (error) {
      console.error("Browser suite could not finish:",engine,String(error));
      results.checks.push({engine,name:"Launch and complete browser harness",status:"fail",detail:String(error).slice(0,1000)});
    }
  }
  await fs.writeFile(output,JSON.stringify(results,null,2)+"\n");
  const failed=results.checks.filter(c=>c.status==="fail");
  console.log(results.checks.length-failed.length + "/" + results.checks.length + " passed. Results: " + output);
  if (failed.length) process.exitCode=1;
}
if (require.main === module) main().catch(error=>{console.error(error);process.exitCode=1;});
module.exports = { startServer, stopServer, sampleReport, upload, download, root };
