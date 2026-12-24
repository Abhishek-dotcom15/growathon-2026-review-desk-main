"use strict";

// This adapter is loaded only by the hosted build. A browser profile owns its
// documents and immutable snapshots. The function has no shared run registry.
window.reviewHosted = (() => {
  const active = new Set();
  let connection;
  let exportURL;

  function database() {
    if (!connection) {
      connection = new Promise((resolve, reject) => {
        const request = indexedDB.open("review-desk-workspace", 1);
        request.onupgradeneeded = () => {
          request.result.createObjectStore("runs", {keyPath: "id"});
          const snapshots = request.result.createObjectStore("snapshots", {keyPath: ["id", "revision"]});
          snapshots.createIndex("byRun", "id");
        };
        request.onerror = () => reject(new Error("Allow site storage in this browser to save a report."));
        request.onsuccess = () => resolve(request.result);
      }).catch(error => { connection = undefined; throw error; });
    }
    return connection;
  }

  async function read(store, key) {
    const db = await database();
    return new Promise((resolve, reject) => {
      const table = db.transaction(store).objectStore(store);
      const request = key === undefined ? table.getAll() : table.get(key);
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(new Error("Unable to read this browser’s workspace."));
    });
  }

  async function current(id) {
    const run = await read("runs", id);
    if (!run) throw new Error("This run is unavailable in this browser. Open your run history.");
    return run;
  }

  // The revision check and both writes share a transaction. A late tab, or a
  // response arriving after deletion, cannot replace a newer saved revision.
  async function save(bundle, previous) {
    const db = await database();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(["runs", "snapshots"], "readwrite");
      const runs = tx.objectStore("runs"), snapshots = tx.objectStore("snapshots");
      const doc = bundle.document;
      let conflict = false;
      runs.get(doc.id).onsuccess = event => {
        const old = event.target.result;
        if ((old?.revision ?? null) !== previous) {
          conflict = true; tx.abort(); return;
        }
        runs.put({id: doc.id, revision: doc.revision, document: doc, run: bundle.report.run});
        snapshots.add({id: doc.id, revision: doc.revision, document: doc,
          report: bundle.report, markdown: bundle.markdown});
      };
      tx.oncomplete = () => resolve();
      tx.onabort = () => reject(new Error(conflict ? "This run changed in another tab. Reopen its latest report."
        : "The browser could not save this revision. Export or delete older runs to free storage."));
    });
  }

  async function remove(id) {
    const db = await database();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(["runs", "snapshots"], "readwrite");
      tx.objectStore("runs").delete(id);
      const index = tx.objectStore("snapshots").index("byRun");
      index.openCursor(IDBKeyRange.only(id)).onsuccess = event => {
        const cursor = event.target.result;
        if (cursor) { cursor.delete(); cursor.continue(); }
      };
      tx.oncomplete = () => resolve();
      tx.onabort = () => reject(new Error("The browser could not remove this run."));
    });
  }

  async function server(path, options = {}) {
    const response = await fetch("/api/hosted/" + path, options);
    let result;
    try { result = await response.json(); }
    catch { throw new Error("The hosted service did not return a report. Try again."); }
    if (!response.ok) throw new Error(result.detail || "The hosted service could not process this request.");
    return result;
  }
  function send(path, data) {
    return server(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)});
  }
  async function snapshot(id, revision) {
    const key = revision || (await current(id)).revision;
    const saved = await read("snapshots", [id, key]);
    if (!saved) throw new Error("This revision is unavailable in this browser.");
    return saved;
  }
  async function api(path, options = {}) {
    const url = new URL(path, location.origin);
    const sample = url.searchParams.get("sample") === "true";
    const method = options.method || "GET";
    if (url.pathname === "/api/preview") return server("preview?sample=" + sample, options);
    if (url.pathname === "/api/runs") {
      if (method === "POST") {
        if (url.searchParams.get("provider") !== "local") throw new Error("Select the included hosted classifier.");
        const bundle = await server("prepare?sample=" + sample, options);
        await save(bundle, null);
        return {id: bundle.document.id};
      }
      return (await read("runs")).map(r => r.run).sort((a,b) => b.created_at.localeCompare(a.created_at));
    }
    const match = url.pathname.match(/^\/api\/runs\/([0-9a-f]{32})(?:\/(\w+))?$/);
    if (!match) throw new Error("Unknown workspace action.");
    const [, id, op] = match;
    if (method === "DELETE") {
      active.delete(id); await remove(id); return {deleted: true};
    }
    const row = await current(id);
    if (op === "analyze") {
      if (row.run.status !== "completed") active.add(id);
      return {started: active.has(id)};
    }
    if (op === "progress") {
      let stored = await snapshot(id, row.revision), error = null;
      if (active.has(id) && row.run.status !== "completed") {
        try {
          const next = await send("step", {document: row.document});
          await save(next, row.revision);
          stored = next;
        } catch (e) { active.delete(id); error = e.message; }
      }
      const report = stored.report, coverage = report.coverage;
      if (report.run.status === "completed") active.delete(id);
      return {run: report.run, active: active.has(id), eligible: coverage.eligible, states: coverage, error};
    }
    if (op === "report") return (await snapshot(id, Number(url.searchParams.get("revision")))).report;
    if (op === "revisions") {
      // Every revision is committed atomically with the latest head.
      return Array.from({length: row.revision}, (_,i) => row.revision - i);
    }
    if (op === "correct") {
      const edit = JSON.parse(options.body);
      const next = await send("correct", {document: row.document, edit});
      await save(next, row.revision);
      return next.report;
    }
    if (op === "compare") {
      const periods = JSON.parse(options.body);
      const saved = await snapshot(id, periods.revision);
      return send("compare", {document: saved.document, periods});
    }
    throw new Error("Unknown workspace action.");
  }
  async function attachExport(anchor, id, revision) {
    const ticket = id + "/" + revision;
    anchor.dataset.exportTicket = ticket;
    anchor.removeAttribute("href");
    try {
      const saved = await snapshot(id, revision);
      if (anchor.dataset.exportTicket !== ticket || anchor.closest("[hidden]")) return;
      if (exportURL) URL.revokeObjectURL(exportURL);
      exportURL = URL.createObjectURL(new Blob([saved.markdown], {type:"text/markdown;charset=utf-8"}));
      anchor.href = exportURL;
      anchor.download = "review-desk-" + id.slice(0,10) + "-r" + revision + ".md";
    } catch {
      if (anchor.dataset.exportTicket === ticket) anchor.removeAttribute("href");
    }
  }
  function detachExport(anchor) {
    delete anchor.dataset.exportTicket;
    anchor.removeAttribute("href");
    if (exportURL) URL.revokeObjectURL(exportURL);
    exportURL = undefined;
  }
  return {api, attachExport, detachExport};
})();
