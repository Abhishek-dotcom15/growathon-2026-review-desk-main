// Vercel's static output contains the UI and public examples only.
import {cp, mkdir, readFile, writeFile} from "node:fs/promises";
import {fileURLToPath} from "node:url";

const root = new URL("./", import.meta.url);
const file = path => fileURLToPath(new URL(path, root));
await mkdir(file("public/assets"), {recursive:true});
await cp(file("web"), file("public/assets"), {
  recursive: true, filter: source => !source.endsWith("index.html")
});
await cp(file("demo"), file("public/demo"), {recursive:true});
const html = await readFile(file("web/index.html"), "utf8");
const script = '<script defer src="/assets/workspace.js"></script>';
if (!html.includes(script)) throw new Error("Workspace entry script missing from index.html");
const rendered = html.replace(script, '<script defer src="/assets/hosted.js"></script>\n  ' + script);
await writeFile(file("public/index.html"), rendered, "utf8");
