"use strict";

const { chromium } = require("playwright");
const { expect } = require("playwright/test");
const { startServer, stopServer, upload, download, root } = require("./browser.cjs");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { pathToFileURL } = require("node:url");
const assert = require("node:assert/strict");

const scriptFile = path.join(root, "demo", "DEMO_SCRIPT.md");
const videoFile = path.join(root, "demo", "review-desk-demo.mp4");
const rowPattern = /^\| \d+:\d\d \| ([^|]+?) \| ([^|]+?) \|\r?$/gm;

function clock(seconds, precise = true) {
  const time = Math.max(0, Math.floor(seconds * 100));
  const minutes = Math.floor(time / 6000);
  const secs = String(Math.floor(time / 100) % 60).padStart(2, "0");
  return precise ? "0:" + String(minutes).padStart(2, "0") + ":" + secs + "." +
    String(time % 100).padStart(2, "0") : minutes + ":" + secs;
}

function captionLines(text) {
  const words = text.split(" ");
  if (text.length < 93) return text;
  let length = 0;
  const halfway = words.findIndex(word => {
    length += word.length + 1;
    return length >= text.length / 2;
  });
  return words.slice(0, halfway + 1).join(" ") + "\\N" + words.slice(halfway + 1).join(" ");
}

async function encode(work, scenes, input, end) {
  const header = "[Script Info]\nScriptType: v4.00+\nPlayResX: 1440\nPlayResY: 980\nWrapStyle: 2\n" +
    "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n" +
    "Style: Topic,Arial,20,&H00BADFF1,&H00BADFF1,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1\n" +
    "Style: Caption,Arial,26,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1\n" +
    "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n";
  const lines = scenes.flatMap((s, i) => {
    const times = clock(s.at) + "," + clock(scenes[i + 1]?.at ?? end);
    return ["Dialogue: 0," + times + ",Topic,,0,0,0,,{\\pos(42,866)}" + s.topic,
      "Dialogue: 0," + times + ",Caption,,0,0,0,,{\\pos(42,898)}" + captionLines(s.text)];
  });
  await fs.writeFile(path.join(work, "captions.ass"), header + lines.join("\n") + "\n");
  const output = path.join(work, "review-desk-demo.mp4");
  const result = spawnSync("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", "-i", input,
    "-vf", "pad=1440:980:0:0:color=0x222735,subtitles=captions.ass",
    "-c:v", "libx264", "-crf", "19", "-preset", "veryfast", "-pix_fmt", "yuv420p",
    "-an", "-movflags", "+faststart", output], {cwd: work, windowsHide: true, encoding: "utf8"});
  if (result.status !== 0) throw Error("FFmpeg failed: " + (result.stderr || result.error));
  return output;
}

async function main() {
  const script = await fs.readFile(scriptFile, "utf8");
  const scenes = [...script.matchAll(rowPattern)].map(([, topic, text]) => ({topic, text}));
  assert.equal(scenes.length, 9, "Each screen action requires a line in the demo script");
  const work = await fs.mkdtemp(path.join(os.tmpdir(), "review-desk-film-"));
  let browser, server;
  try {
    if (!process.env.REVIEW_DEMO_URL) server = await startServer(work);
    const url = process.env.REVIEW_DEMO_URL || server.url;
    browser = await chromium.launch({headless: true});
    const ctx = await browser.newContext({viewport: {width: 1440, height: 852}, reducedMotion: "reduce",
      recordVideo: {dir: work, size: {width: 1440, height: 852}}});
    const page = await ctx.newPage();
    const start = Date.now();
    const elapsed = () => (Date.now() - start) / 1000;
    const hold = seconds => page.waitForTimeout(seconds * 1000);
    const show = locator => locator.evaluate(e => e.scrollIntoView({block: "start", behavior: "instant"}));
    const delivery = page.locator(".priority-card").filter({has: page.getByRole("heading", {name: /Delivery/})});
    let next = 0;
    async function scene(actions) {
      const s = scenes[next++];
      s.at = next === 1 ? 0 : elapsed();
      const seconds = s.text.split(/\s+/).length * 60 / 143 + 0.35;
      await actions();
      await hold(Math.max(0.5, s.at + seconds - elapsed()));
    }
    await scene(async () => {
      await page.goto(url);
      await expect(page.locator("#explore-sample")).toBeVisible();
    });
    await scene(async () => {
      await page.locator("#try-sample").click();
      await show(page.locator("#preview-panel"));
      await hold(2.5);
      await page.locator("#preview-diagnostics summary").click();
      await show(page.locator("#preview-diagnostics"));
    });
    await scene(async () => {
      await page.locator("#analyze").click();
      await expect(page.locator(".priority-card")).toHaveCount(3);
      await page.evaluate(() => window.scrollTo(0, 0));
    });
    await scene(async () => {
      await show(page.locator(".summary-card"));
      await hold(4);
      await show(delivery);
    });
    await scene(async () => {
      await delivery.locator(".issue-evidence").click();
      await expect(page.locator(".evidence-card")).toHaveCount(3);
      await show(page.locator("#evidence-context-title"));
      await hold(3);
      await expect(page.locator("#source-R01")).toContainText("sturdy");
      await expect(page.locator("#source-R01 mark").first()).toContainText("nine days");
      await show(page.locator("#source-R01"));
    });
    await scene(async () => {
      await page.locator(".return-to-issue").click();
      await delivery.getByRole("button", {name: "R04", exact: true}).first().click();
      await expect(page.locator("#source-R04 mark").first()).toContainText(/on time/i);
      await show(page.locator("#source-R04"));
      await hold(4.5);
      await page.locator(".return-to-issue").click();
      await show(delivery);
    });
    await scene(async () => {
      const exported = await download(page);
      assert.ok(exported.includes("3/6 (50.0%)") && exported.includes("Contrasting experience · R04"));
      const file = path.join(work, "Improvement report.txt");
      await fs.writeFile(file, "\ufeff" + exported, "utf8");
      await page.goto(pathToFileURL(file).href);
      await page.locator("pre").evaluate(e => {
        e.style.cssText = "font:20px/1.5 monospace;white-space:pre-wrap;margin:32px";
        const source = e.firstChild, deliveryStart = source.textContent.indexOf("## 1. Delivery");
        if (deliveryStart === -1) throw Error("Delivery section missing from actual export");
        const range = document.createRange();
        range.setStart(source, deliveryStart);
        range.setEnd(source, deliveryStart + 1);
        window.scrollBy(0, range.getBoundingClientRect().top - 32);
      });
    });
    await scene(async () => {
      await page.goto(url);
      const sample = await fs.readFile(path.join(root, "data", "sample.csv"), "utf8");
      await upload(page, "homeware-with-refund.csv", sample.trimEnd() +
        '\nshop-108,"The packing was excellent, but my promised refund is a week late.",2026-12-22\n');
      await expect(page.locator("#preview-table tbody tr")).toHaveCount(7);
      await show(page.locator("#preview-table tbody tr").last());
      await hold(4);
      await page.locator("#analyze").click();
      await expect(page.locator(".priority-card")).toHaveCount(4);
    });
    await scene(async () => {
      const refund = page.locator(".priority-card").filter({has: page.getByRole("heading", {name: /refund/i})});
      await expect(refund).toContainText("Returns lead");
      await show(refund);
      await hold(4.5);
      await refund.getByRole("button", {name: "R07", exact: true}).first().click();
      await expect(page.locator("#source-R07 mark")).toContainText(/refund/i);
      await expect(page.locator("#source-R07")).toContainText("packing was excellent");
      await show(page.locator("#source-R07"));
    });
    assert.equal(next, scenes.length);
    const end = elapsed();
    const video = page.video();
    await ctx.close();
    const output = await encode(work, scenes, await video.path(), end + 0.25);
    let index = 0;
    const timedScript = script.replace(rowPattern, row => row.replace(/\d+:\d\d/, clock(scenes[index++].at, false)));
    await fs.copyFile(output, videoFile);
    await fs.writeFile(scriptFile, timedScript, "utf8");
    console.log("Recorded " + next + " verified scenes in " + end.toFixed(1) + " seconds; synchronized presenter timecodes.");
  } finally {
    if (browser) await browser.close();
    await stopServer(server?.child);
    await fs.rm(work, {recursive: true, force: true, maxRetries: 4, retryDelay: 100});
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
