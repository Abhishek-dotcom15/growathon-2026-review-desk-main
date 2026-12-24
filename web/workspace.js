"use strict";

const $ = (id) => document.getElementById(id);
const categoryNames = {
  delivery: "Delivery", packaging: "Packaging", product: "Product", checkout: "Checkout",
  price_billing: "Price and billing", returns_refunds: "Returns and refunds", support: "Support", other: "Other / general"
};
const label = (value) => String(value ?? "").replaceAll("_", " ").replace(/^./, c => c.toUpperCase());
const category = (value) => categoryNames[value] || label(value);
const providerLabel = (value) => value === "local" ? (window.reviewHosted ? "Included classifier" : "Local classifier") : (value === "openai" ? "OpenAI" : label(value));
const formatDateTime = (value) => {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString(undefined, {dateStyle: "medium", timeStyle: "short"});
};
const pct = (numerator, denominator) => denominator ? (100 * numerator / denominator).toFixed(1) + "%" : "—";
const reasonText = (value) => {
  if (!value) return "";
  const explanations = {
    missing_api_key: "The selected provider needs an API key in the server environment.",
    missing_key: "The selected provider needs an API key in the server environment.",
    unsupported_language: "The review language could not be analyzed.",
    invalid_quote: "The model excerpt did not match the source review.",
    quote_not_found: "A quoted passage could not be verified in the source review.",
    network_unavailable: "The model could not be reached. Resume this run when the connection is available.",
    rate_limited: "The model reached its request limit. Wait briefly, then resume this run.",
    quota_exhausted: "The selected model has no remaining quota. Restore its quota to resume this run.",
    invalid_api_key: "Check the selected provider’s API key, then resume this run.",
    provider_version_changed: "The configured model has changed. Start a new analysis with the current version.",
    revision_changed: "A newer revision is available. Open the latest revision and review your correction.",
    budget_exhausted: "This run reached its saved request limit."
  };
  return explanations[value] || label(value);
};
function el(tag, className, content) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (content !== undefined && content !== null) item.textContent = String(content);
  return item;
}
function action(text, listener, className = "secondary") {
  const item = el("button", className, text);
  item.type = "button";
  item.addEventListener("click", () => Promise.resolve().then(listener).catch(showError));
  return item;
}
function table(headings, rows) {
  const wrap = el("div", "table-wrap");
  const tab = el("table"), head = tab.createTHead(), tr = head.insertRow();
  headings.forEach(x => { const cell = el("th", "", x); cell.scope = "col"; tr.append(cell); });
  const body = tab.createTBody();
  rows.forEach(row => {
    const line = body.insertRow();
    row.forEach(value => { const cell = line.insertCell(); if (value instanceof Node) cell.append(value); else cell.textContent = value ?? "—"; });
  });
  wrap.append(tab);
  return wrap;
}
function stats(items) {
  const grid = el("div", "metric-grid");
  items.forEach(([number, name]) => {
    const entry = el("div", "metric");
    entry.append(el("strong", "", number), el("span", "", name)); grid.append(entry);
  });
  return grid;
}
function disclosure(title, child) {
  const item = el("details"); item.append(el("summary", "", title), child); return item;
}
function panel(title, content) {
  const block = el("section", "panel");
  const header = el("div", "panel-head"); header.append(el("h2", "", title));
  const body = el("div", "panel-body"); body.append(content); block.append(header, body); return block;
}
function makeSelect(title, entries, value, fn) {
  const wrap = el("div"), lab = el("label", "", title), input = el("select");
  input.id = "control-" + (++controlCounter);
  lab.htmlFor = input.id;
  entries.forEach(([key, text]) => { const opt = el("option", "", text); opt.value = key; input.append(opt); });
  input.value = value; wrap.append(lab, input);
  if (fn) input.addEventListener("change", () => fn(input.value));
  return {wrap, input};
}
function showError(error) {
  $("notice").textContent = reasonText(error.message || error);
  $("notice").hidden = false;
  $("notice").scrollIntoView({block: "nearest"});
}
function clearError() { $("notice").textContent = ""; $("notice").hidden = true; }
async function api(url, options) {
  if (window.reviewHosted) return window.reviewHosted.api(url, options);
  const response = await fetch(url, options);
  let payload;
  try { payload = await response.json(); } catch { throw new Error("The workspace could not respond. Reload and try again."); }
  if (!response.ok) {
    throw new Error(typeof payload.detail === "string" ? payload.detail : "Check the submitted values and try again.");
  }
  return payload;
}
const post = (data) => ({method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)});
const address = (id, path) => "/api/runs/" + encodeURIComponent(id) + "/" + path;
let controlCounter = 0, generation = 0, previewVersion = 0, source = null, preview = null;
let previewRequest = null, submittingVersion = null;
let activeReport = null, revisions = [], deleteId = null;
let evidenceFilter = {category: "", polarity: "", state: "", review: ""};

function announce(message) { $("announcer").textContent = message; }
function clearIntake() {
  previewVersion++;
  previewRequest?.abort(); previewRequest = null;
  source = null; preview = null; submittingVersion = null;
  $("upload").value = ""; $("consent").checked = false;
  $("source-heading").textContent = "Drop your review CSV here";
  $("drop-zone").classList.remove("ready");
  $("jump-preview").hidden = true;
  $("preview-panel").hidden = true;
  for (const id of ["source-tag", "preview-stats", "preview-table", "preview-diagnostics"]) $(id).replaceChildren();
  configure();
}
function clearReport() {
  activeReport = null; revisions = [];
  evidenceFilter = {category:"",polarity:"",state:"",review:""};
  for (const id of ["report-meta", "report-subtitle", "report-content", "resume-panel"]) $(id).replaceChildren();
  $("resume-panel").hidden = true;
  $("export").removeAttribute("href");
  window.reviewHosted?.detachExport($("export"));
}
function view(name) {
  generation++;
  clearIntake(); clearReport();
  if ($("delete-dialog").open) $("delete-dialog").close();
  deleteId = null;
  $("history-list").replaceChildren(); announce("");
  for (const id of ["intake", "progress", "history", "report"]) $(id + "-view").hidden = id !== name;
  for (const [button, selected] of [["nav-workspace", name !== "history"], ["nav-history", name === "history"]]) {
    $(button).classList.toggle("current", selected);
    if (selected) $(button).setAttribute("aria-current", "page"); else $(button).removeAttribute("aria-current");
  }
  clearError();
  window.scrollTo(0, 0);
  const heading = $(name + "-view").querySelector("h1");
  heading.tabIndex = -1;
  heading.focus({preventScroll: true});
}
function setLocation(hash) {
  const uri = location.pathname + (hash ? "#" + hash : "");
  if (location.pathname + location.hash !== uri) history.pushState(null, "", uri);
}
function newAnalysis(push = true) {
  view("intake"); if (push === true) setLocation("");
}
function configure() {
  const provider = $("provider").value;
  $("provider-info").textContent = provider === "local" ? (window.reviewHosted
    ? "The site’s server analyzes English and Spanish reviews with the included classifier. Redacted runs are saved in this browser."
    : "Analyzes English and Spanish reviews on this computer. No API key required.")
    : "Sends the redacted review text to " + (provider === "gemini" ? "Google Gemini. Set GEMINI_API_KEY" : "OpenAI. Set OPENAI_API_KEY") + " on the server.";
  $("consent-wrap").hidden = provider === "local";
  $("consent").disabled = !preview;
  const count = preview?.reviews.length || 0;
  $("analyze").disabled = !preview || submittingVersion === previewVersion || (count > 0 && provider !== "local" && !$("consent").checked);
  $("input-status").textContent = preview ? (count ? count + " eligible review" + (count === 1 ? "" : "s") + " ready." : "No eligible reviews. Open a report to inspect the intake.") : "Choose a review source to continue.";
}
async function choose(input) {
  clearError(); clearIntake();
  const ticket = previewVersion;
  if (!input.sample && input.file.size > 1048576) throw new Error("CSV exceeds 1 MiB. Split the batch into smaller files.");
  $("input-status").textContent = "Preparing redacted preview…";
  previewRequest = new AbortController();
  let data;
  try {
    data = await api("/api/preview?sample=" + input.sample, {
      method: "POST", headers: {"Content-Type": "application/octet-stream"}, body: input.file || null,
      signal: previewRequest.signal
    });
  } catch (err) {
    if (ticket === previewVersion) { configure(); throw err; }
    return;
  }
  if (ticket !== previewVersion) return;
  previewRequest = null;
  source = input; preview = data;
  $("source-heading").textContent = input.sample ? "Homeware sample selected" : input.file.name;
  $("drop-zone").classList.add("ready");
  $("jump-preview").hidden = false;
  $("source-tag").textContent = input.sample ? "Synthetic sample" : input.file.name;
  const totals = Object.fromEntries(["accepted","duplicate","invalid","conflict"].map(k => [k, data.rows.filter(r => r.bucket === k).length]));
  $("preview-stats").replaceChildren(...stats([[data.rows.length,"Rows received"], [totals.accepted,"Eligible reviews"], [totals.duplicate,"Duplicates"], [totals.invalid + totals.conflict,"Invalid or conflicting"]]).children);
  $("preview-table").replaceChildren(table(["Review", "Source row", "Redacted text", "Date"], data.reviews.map(r => [r.review_id, r.row_no, r.text, r.date])));
  $("preview-diagnostics").replaceChildren(diagnostics(data.rows));
  $("preview-panel").hidden = false; configure(); announce("Preview ready. " + data.reviews.length + " eligible reviews.");
}
function diagnostics(rows) {
  const flagged = rows.filter(r => r.bucket !== "accepted" || r.reason);
  if (!flagged.length) return el("p", "fine", rows.length ? "All input rows were accepted." : "The file contained no data rows.");
  return disclosure("Intake diagnostics (" + flagged.length + ")", table(["Source row", "Decision", "Reason", "Review"], flagged.map(r => [r.row_no, label(r.bucket), reasonText(r.reason), r.review_id || "—"])));
}
async function runAnalysis() {
  if (!source || $("analyze").disabled) return;
  const ticket = previewVersion; submittingVersion = ticket;
  clearError(); $("analyze").disabled = true;
  try {
    let created;
    try {
      created = await api("/api/runs?provider=" + $("provider").value + "&sample=" + source.sample,
        {method:"POST", headers:{"Content-Type":"application/octet-stream"}, body:source.file || null});
    } catch (err) {
      if (ticket === previewVersion) throw err;
      return;
    }
    if (ticket !== previewVersion) return;
    clearIntake();
    setLocation("run/" + created.id);
    await begin(created.id);
  } finally {
    if (submittingVersion === ticket) submittingVersion = null;
    configure();
  }
}
async function begin(id) {
  view("progress");
  $("progress-label").textContent = "Preparing the analysis…";
  $("progress-bar").removeAttribute("value");
  $("progress-states").replaceChildren();
  const ticket = generation;
  try { await api(address(id, "analyze"), {method:"POST"}); }
  catch (err) {
    if (generation === ticket) { await openReport(id); throw err; }
    return;
  }
  do {
    const data = await api(address(id, "progress"));
    if (ticket !== generation) return;
    const done = (data.states.analyzed || 0) + (data.states.needs_inspection || 0);
    $("progress-label").textContent = done + " of " + data.eligible + " reviews processed.";
    $("progress-bar").max = Math.max(1, data.eligible); $("progress-bar").value = done;
    $("progress-states").replaceChildren(...["analyzed","needs_inspection","processing","pending"].map(k => el("span","tag",label(k) + " " + (data.states[k] || 0))));
    if (!data.active) {
      await openReport(id);
      if (data.error) showError(new Error(data.error));
      return;
    }
    await new Promise(resolve => setTimeout(resolve, 350));
  } while (ticket === generation);
}
async function historyData() {
  const rows = await api("/api/runs"); const badge = $("history-count"); badge.textContent = rows.length; badge.hidden = !rows.length;
  return rows;
}
async function showHistory(push = true) {
  view("history"); if (push === true) setLocation("history");
  const ticket = generation, runs = await historyData();
  if (generation !== ticket) return;
  const list = $("history-list"); list.replaceChildren();
  if (!runs.length) {
    const body = el("div","panel-body empty-history");
    body.append(el("h2","","No saved runs yet"),el("p","fine","Analyze the sample or an uploaded CSV to create your first report."),
      action("Start an analysis", () => newAnalysis(), "secondary"));
    list.append(body); return;
  }
  runs.forEach(r => {
    const row = el("div","history-row"), words = el("div");
    words.append(el("strong","",r.sample ? "Homeware sample" : "Uploaded reviews"), el("p","fine",formatDateTime(r.created_at) + " · " + providerLabel(r.provider) + " · " + label(r.status) + " · " + r.id.slice(0,8)));
    const actions = el("div","actions");
    actions.append(action("Open report", () => openReport(r.id)), action("Delete", () => askDelete(r.id), "quiet"));
    row.append(words,actions); list.append(row);
  });
}
function askDelete(id) { deleteId = id; $("delete-dialog").showModal(); $("cancel-delete").focus(); }
async function removeRun() {
  const id = deleteId; if (!id) return;
  $("delete-dialog").close(); deleteId = null;
  await api("/api/runs/" + encodeURIComponent(id), {method:"DELETE"}); await showHistory(); announce("Run deleted.");
}
async function openReport(id, revision = null, tab = "overview", push = true) {
  view("report");
  $("report-content").append(el("p","fine","Loading saved report…"));
  const ticket = generation;
  const url = address(id, "report") + (revision ? "?revision=" + revision : "");
  let result, list;
  try {
    result = await api(url);
    list = await api(address(id, "revisions"));
  } catch (err) {
    if (generation !== ticket) return;
    await showHistory(false);
    history.replaceState(null,"",location.pathname+"#history");
    throw err;
  }
  if (generation !== ticket) return;
  activeReport = result; revisions = list;
  if (push) setLocation("run/" + id);
  $("report-meta").textContent = (result.run.sample ? "Synthetic homeware sample" : "Uploaded review batch") + " · Revision " + result.revision;
  $("report-subtitle").textContent = formatDateTime(result.snapshot_at || result.run.created_at) + " · " + providerLabel(result.run.provider) + " · " + result.run.model;
  $("export").href = address(id, "export") + "?revision=" + result.revision;
  if (window.reviewHosted) window.reviewHosted.attachExport($("export"), id, result.revision);
  const resume = $("resume-panel"); resume.replaceChildren(); resume.hidden = true;
  if (result.revision === list[0] && ["ready","running","paused"].includes(result.run.status)) {
    resume.hidden = false;
    resume.append(el("strong","",label(result.run.status) + " run"),el("div","",reasonText(result.run.reason) || "Pending reviews can be processed with the saved model and budget."));
    const buttons = el("div","actions"); buttons.append(action("Resume analysis", () => begin(id))); resume.append(buttons);
  } else if (result.revision !== list[0]) {
    resume.hidden = false; resume.append("You are viewing an earlier revision. ",action("Open latest revision", () => openReport(id), "quiet"));
  }
  evidenceFilter = {category:"",polarity:"",state:"",review:""}; switchTab(tab); historyData().catch(showError);
}
function switchTab(tab, origin = null) {
  clearError(); const content = $("report-content"); content.replaceChildren();
  document.querySelectorAll("[data-tab]").forEach(x => { const selected = x.dataset.tab === tab; x.classList.toggle("active",selected); x.setAttribute("aria-pressed",selected); });
  if (tab === "overview") content.append(overview(activeReport));
  if (tab === "evidence") content.append(evidence(activeReport,origin));
  if (tab === "periods") content.append(periods(activeReport));
  if (tab === "revisions") content.append(revisionList(activeReport));
}
function focusEvidenceTarget(target) {
  if (!target) return;
  target.focus({preventScroll:true});
  target.scrollIntoView({block:"start"});
}
function openEvidence(cat, polarity, review, origin) {
  evidenceFilter = {category:cat, polarity, state:"", review};
  switchTab("evidence",origin);
  focusEvidenceTarget($(review ? "source-" + review : "evidence-context-title"));
}
function citation(id, cat, polarity, origin) {
  const button = action(id, () => openEvidence(cat,polarity,id,origin), "citation");
  if (origin) button.id = origin.trigger;
  return button;
}
function quote(obs, origin) {
  const q = el("p","quote " + obs.polarity);
  q.append(citation(obs.review_id,obs.category,obs.polarity,origin), document.createTextNode("“" + obs.quote + "”")); return q;
}
function fieldList(items) {
  const dl = el("dl","card-fields"); items.forEach(([key,val]) => dl.append(el("dt","",key),el("dd","",val))); return dl;
}
function sentimentProfile(sentiments, total) {
  const list = el("ul","state-list");
  for (const key of ["positive", "negative", "mixed", "neutral"]) {
    const count = sentiments[key] || 0, item = el("li","tone-" + key);
    const meter = el("meter");
    meter.min = 0; meter.max = Math.max(1,total); meter.value = count;
    meter.setAttribute("aria-label", label(key) + ": " + count + " of " + total + " analyzed reviews");
    item.append(el("span","",label(key)), meter, el("strong","",count));
    list.append(item);
  }
  return list;
}
function overview(r) {
  const fragment = document.createDocumentFragment(), c = r.coverage;
  const summary = el("section","summary-card");
  const summaryText = el("div","summary-text");
  summaryText.append(el("p","eyebrow",c.partial ? "Partial report" : (r.cards.length ? "First investigation" : "Batch findings")),el("h2","",r.summary));
  const first = r.cards[0];
  if (first) summaryText.append(el("p","result-line",first.action));
  summary.append(summaryText);
  if (first && c.analyzed) {
    const highlight = el("div","summary-figure");
    highlight.append(el("strong","", Math.round(first.count / c.analyzed * 100) + "%"),
      el("span","", "of analyzed reviews mention " + first.label.toLowerCase() + " negatively"));
    summary.append(highlight);
  }
  fragment.append(summary);
  const top = el("div","panel below"); const statBody = el("div","panel-body");
  statBody.append(stats([[r.intake.total,"Rows received"], [c.analyzed + "/" + c.eligible,"Analyzed / eligible"], [r.complaint_count,"Reviews with complaints"], [r.praise_count,"Reviews with praise"]]));
  top.append(statBody); fragment.append(top);
  const columns = el("div","report-grid"), left = el("div","stack"), right = el("div","stack");
  const cards = el("div","cards-list");
  if (!r.cards.length) cards.append(el("p","empty", c.analyzed ? "No complaints appeared in the analyzed reviews." : "No reviews have been analyzed yet."));
  r.cards.forEach((card,i) => {
    const section = el("article","priority-card"), head = el("div","card-heading"), title = el("h3");
    const origin = part => ({trigger:"priority-" + card.category + "-" + part, label:card.label, rank:i+1});
    title.append(el("span","rank","#" + (i+1)), document.createTextNode(card.label));
    head.append(title,el("span","rate",card.count + "/" + c.analyzed + " · " + pct(card.count,c.analyzed)));
    section.append(head);
    if (card.blockers) section.append(el("span","tag",card.blockers + " explicitly blocked"));
    const brief = el("div","investigation-brief");
    brief.append(el("p","eyebrow","Investigation"),el("p","investigation-action",card.action));
    section.append(brief,fieldList([["Suggested owner",card.owner],["Follow up",card.measure],["Baseline",card.baseline]]));
    const evidenceHead = el("div","issue-evidence-head"), groupOrigin = origin("sources");
    const browse = action("View " + card.count + " supporting review" + (card.count === 1 ? "" : "s"),
      () => openEvidence(card.category,"negative","",groupOrigin), "issue-evidence");
    browse.id = groupOrigin.trigger;
    const arrow = el("span","","→"); arrow.setAttribute("aria-hidden","true"); browse.append(arrow);
    evidenceHead.append(el("h4","","Customer evidence"),browse); section.append(evidenceHead);
    card.evidence.forEach((e,index) => section.append(quote(e,origin("quote-" + index))));
    if (card.counterexample) { section.append(el("p","fine","Contrasting positive review"),quote(card.counterexample,origin("positive"))); }
    else section.append(el("p","fine","No positive counterexample in this category."));
    const sources = el("div","chips"); sources.append(el("span","fine","All contributing reviews"));
    card.ids.forEach(id => sources.append(citation(id,card.category,"negative",origin("source-" + id)))); section.append(sources);
    cards.append(section);
  });
  left.append(panel("Ranked improvements",cards));
  const dist = sentimentProfile(r.sentiments, c.analyzed);
  right.append(panel("Sentiment",dist));
  const strengths = el("div","stack");
  if (!r.strengths.length) strengths.append(el("p","empty","No positive observations in the analyzed reviews."));
  r.strengths.forEach(s => {
    const item = el("div"); item.append(el("strong","",s.label + " · " + s.count + "/" + c.analyzed));
    if (s.evidence.length) item.append(quote(s.evidence[0],{trigger:"strength-" + s.category,label:s.label})); strengths.append(item);
  });
  right.append(panel("What customers value",strengths)); columns.append(left,right); fragment.append(columns);
  const details = el("div","section"), breakdown = el("div");
  breakdown.append(fieldList([["Intake",r.intake.accepted + " accepted · " + r.intake.invalid + " invalid · " + r.intake.duplicate + " duplicate · " + r.intake.conflict + " conflicting"],
    ["Coverage",c.analyzed + " analyzed · " + c.needs_inspection + " need inspection · " + c.pending + " pending · " + c.processing + " processing"],
    ["Model",r.run.model],["Version",r.run.version],["Analysis attempts",r.run.calls + " of " + r.run.budget]]));
  if (r.run.usage_reports) breakdown.append(el("p","fine","Reported tokens: " + r.run.tokens));
  breakdown.append(diagnostics(r.rows)); const limits = el("ul"); r.limitations.forEach(s => limits.append(el("li","",s))); breakdown.append(limits);
  details.append(panel("Coverage and limitations",breakdown)); fragment.append(details);
  return fragment;
}

function highlighted(text, observations) {
  const out = el("p","evidence-text"), chars = Array.from(text || "");
  const ranges = observations.map(o => [o.start,o.end]).filter(([a,b]) => Number.isInteger(a) && Number.isInteger(b) && a >= 0 && b > a && b <= chars.length).sort((a,b) => a[0]-b[0]);
  const merged = [];
  ranges.forEach(([start,end]) => {
    const last = merged[merged.length-1];
    if (last && start <= last[1]) last[1] = Math.max(last[1],end);
    else merged.push([start,end]);
  });
  let pos = 0;
  merged.forEach(([start,end]) => {
    out.append(document.createTextNode(chars.slice(pos,start).join("")),el("mark","",chars.slice(start,end).join("")));
    pos = end;
  });
  out.append(document.createTextNode(chars.slice(pos).join(""))); return out;
}
function editForm(r, review, obs, index) {
  const form = el("form","stack"), controls = el("div","filters");
  const cat = makeSelect("New category",Object.entries(categoryNames),obs.category);
  const pol = makeSelect("New polarity",[["positive","Positive"],["negative","Negative"]],obs.polarity);
  controls.append(cat.wrap,pol.wrap);
  const reason = el("textarea"), group = el("div"), lab = el("label","","Reason for correction");
  reason.id = "reason-" + (++controlCounter); lab.htmlFor = reason.id; reason.rows = 2; reason.maxLength = 500; reason.required = true; group.append(lab,reason);
  const save = el("button","secondary","Save correction"); save.type = "submit";
  form.append(controls,group,save);
  form.addEventListener("submit",async (event) => {
    event.preventDefault();
    if (!reason.value.trim()) { reason.focus(); return; }
    save.disabled = true;
    try {
      await api(address(r.run.id,"correct"), post({review_id:review.review_id,observation_index:index,category:cat.input.value,
        polarity:pol.input.value,reason:reason.value.trim(),revision:r.revision}));
      await openReport(r.run.id,null,"revisions"); announce("Correction saved in a new revision.");
    } catch (err) { showError(err); save.disabled = false; }
  });
  return disclosure("Correct observation " + (index+1),form);
}
function evidence(r, origin) {
  const main = el("div"), toolbar = el("div","filters evidence-filters"), cards = el("div"), hint = el("p","fine evidence-count");
  hint.id = "evidence-count"; hint.setAttribute("role","status");
  const scopeTitle = el("h3");
  if (origin) {
    const scope = el("div","evidence-context"), words = el("div");
    scopeTitle.id = "evidence-context-title"; scopeTitle.tabIndex = -1;
    scopeTitle.setAttribute("aria-describedby",hint.id);
    words.append(el("p","eyebrow",origin.rank ? "From priority #" + origin.rank + " · " + origin.label : "From what customers value"),scopeTitle);
    const back = action("Back to " + origin.label + (origin.rank ? " priority" : " strength"), () => {
      switchTab("overview"); focusEvidenceTarget($(origin.trigger));
    },"secondary return-to-issue");
    const arrow = el("span","","←"); arrow.setAttribute("aria-hidden","true"); back.prepend(arrow);
    scope.append(words,back); main.append(scope);
  }
  const filters = [
    ["review","Review",[["","All reviews"],...r.reviews.map(x => [x.review_id,x.review_id])]],
    ["category","Category",[["","All categories"],...Object.entries(categoryNames)]],
    ["polarity","Polarity",[["","Any polarity"],["positive","Positive"],["negative","Negative"]]],
    ["state","Analysis state",[["","All states"],...["analyzed","needs_inspection","pending","processing"].map(k => [k,label(k)])]]
  ];
  const selections = {};
  filters.forEach(([key,title,items]) => {
    const ctrl = makeSelect(title,items,evidenceFilter[key],v => { evidenceFilter[key] = v; draw(); });
    selections[key] = ctrl.input; toolbar.append(ctrl.wrap);
  });
  const reset = action("Clear filters", () => {
    Object.keys(evidenceFilter).forEach(k => { evidenceFilter[k] = ""; selections[k].value = ""; }); draw();
  },"quiet");
  toolbar.append(reset);
  function draw() {
    cards.replaceChildren();
    let shown = 0;
    r.reviews.forEach(review => {
      if (evidenceFilter.review && review.review_id !== evidenceFilter.review) return;
      if (evidenceFilter.state && review.state !== evidenceFilter.state) return;
      const original = review.observations || [];
      const filtered = original.map((o,index) => ({o,index})).filter(({o}) =>
        (!evidenceFilter.category || o.category === evidenceFilter.category) && (!evidenceFilter.polarity || o.polarity === evidenceFilter.polarity));
      if ((evidenceFilter.category || evidenceFilter.polarity) && !filtered.length) return;
      shown++;
      const row = el("article","evidence-card"); row.id = "source-" + review.review_id; row.tabIndex = -1;
      const hd = el("div","card-heading"), reviewHeading = el("h3","",review.review_id + " · Row " + review.row_no);
      reviewHeading.id = row.id + "-title"; row.setAttribute("aria-labelledby",reviewHeading.id);
      hd.append(reviewHeading,el("span","tag sentiment-" + (review.sentiment || review.state),label(review.sentiment || review.state)));
      row.append(hd);
      const meta = [review.date,review.language ? "Language " + review.language : "",reasonText(review.reason)].filter(Boolean);
      if (meta.length) row.append(el("p","fine review-meta",meta.join(" · ")));
      row.append(highlighted(review.text,filtered.map(x => x.o)));
      const editable = r.revision === revisions[0] && r.run.status !== "running";
      filtered.forEach(({o,index}) => {
        const block = el("div","evidence-observation");
        block.append(el("strong","",category(o.category) + " · " + label(o.polarity) + (o.blocked ? " · Explicit blocker" : "")),el("p","quote " + o.polarity,"“" + o.quote + "”"));
        if (editable) block.append(editForm(r,review,o,index));
        row.append(block);
      });
      cards.append(row);
    });
    const noun = {positive:"praise",negative:"complaints"}[evidenceFilter.polarity] || "evidence";
    const slice = evidenceFilter.category ? category(evidenceFilter.category) + " " + noun : (evidenceFilter.polarity ? label(noun) : "Review evidence");
    scopeTitle.textContent = [evidenceFilter.review,slice,evidenceFilter.state && label(evidenceFilter.state)].filter(Boolean).join(" · ");
    hint.textContent = shown + " of " + r.reviews.length + " accepted reviews shown." + (shown ? " Highlighting marks the matching evidence." : "");
    if (!shown) {
      const empty = el("div","empty evidence-empty");
      if (r.reviews.length) empty.append(el("strong","","No reviews match these filters."),el("p","fine","Clear filters to see the full batch."));
      else empty.append(el("strong","","This batch has no accepted reviews."),el("p","fine","Open Coverage and limitations in the overview to inspect the intake."));
      cards.append(empty);
    }
  }
  main.append(toolbar,hint,cards); draw(); return panel("Evidence index",main);
}
function periods(r) {
  const content = el("div");
  const dates = [...new Set(r.reviews.filter(x => x.date && x.state === "analyzed").map(x => x.date))].sort();
  if (dates.length < 2) {
    content.append(el("p","empty","Comparison needs analyzed reviews on at least two distinct dates. Add an ISO date column to your CSV, or use the dated sample."));
    return panel("Compare dated feedback",content);
  }
  content.append(el("p","fine","Choose two non-overlapping date ranges within this report. Each rate uses the analyzed reviews in its own period."));
  const form = el("form"), grid = el("div","date-grid"), results = el("div");
  const half = Math.ceil(dates.length/2);
  const bounds = [["start1","First period start",dates[0]],["end1","First period end",dates[half-1]],
    ["start2","Second period start",dates[half]],["end2","Second period end",dates[dates.length-1]]];
  const fields = {};
  bounds.forEach(([name,title,value]) => {
    const group = el("div"), lab = el("label","",title), input = el("input");
    input.type = "date"; input.id = "period-" + name; input.value = value; input.required = true;
    lab.htmlFor = input.id; group.append(lab,input); grid.append(group); fields[name] = input;
  });
  const compare = el("button","primary","Compare periods"); compare.type = "submit";
  form.append(grid,compare);
  form.addEventListener("submit",async event => {
    event.preventDefault(); clearError(); compare.disabled = true; results.replaceChildren();
    const values = Object.fromEntries(Object.entries(fields).map(([key,input]) => [key,input.value]));
    try {
      const comparison = await api(address(r.run.id,"compare"),post({...values,revision:r.revision}));
      const meta = comparison.periods.map((p,i) => (i ? "Second" : "First") + " period: " + p.analyzed + "/" + p.eligible + " analyzed" + (p.small_sample ? " (small sample)" : ""));
      results.append(el("p","fine",meta.join(" · ")));
      if (comparison.coverage_changed) results.append(el("p","callout","Analysis coverage differs between these periods."));
      const rows = comparison.categories.map(c => [c.label,c.first_count + " (" + Number(c.first_rate).toFixed(1) + "%)",
        c.second_count + " (" + Number(c.second_rate).toFixed(1) + "%)", (c.delta_pp > 0 ? "+" : "") + Number(c.delta_pp).toFixed(1) + " pp"]);
      results.append(table(["Complaint category","First period","Second period","Change"],rows)); announce("Period comparison ready.");
    } catch (err) { showError(err); } finally { compare.disabled = false; }
  });
  content.append(form,results); return panel("Compare dated feedback",content);
}
function revisionList(r) {
  const content = el("div");
  content.append(el("p","fine","Open a saved revision to inspect or download its original figures."));
  revisions.forEach(rev => {
    const row = el("div","history-row"); row.append(el("strong","","Revision " + rev + (rev === revisions[0] ? " · Latest" : "")));
    row.append(rev === r.revision ? el("span","tag","Viewing") : action("View revision " + rev,() => openReport(r.run.id,rev,"overview"))); content.append(row);
  });
  if (r.corrections?.length) {
    const info = r.corrections.map(x => [x.review_id,category(x.original.category) + " / " + label(x.original.polarity),
      category(x.corrected.category) + " / " + label(x.corrected.polarity),x.reason]);
    content.append(disclosure("Correction history",table(["Review","Previous","Corrected","Reason"],info)));
  }
  content.append(action("Delete this run",() => askDelete(r.run.id),"quiet")); return panel("Report revisions",content);
}

$("try-sample").addEventListener("click",() => choose({sample:true}).catch(showError));
$("explore-sample").addEventListener("click",async function () {
  this.disabled = true;
  const version = previewVersion + 1;
  try {
    $("provider").value = "local";
    await choose({sample:true});
    if (previewVersion === version && source?.sample && $("provider").value === "local") await runAnalysis();
  } catch (error) { showError(error); }
  finally { this.disabled = false; }
});
$("choose-file").addEventListener("click",() => $("upload").click());
$("jump-preview").addEventListener("click",() => {
  $("preview-title").focus({preventScroll: true});
  $("preview-panel").scrollIntoView({block: "start"});
});
$("upload").addEventListener("change",() => { const file = $("upload").files[0]; if (file) choose({sample:false,file}).catch(showError); $("upload").value = ""; });
const drop = $("drop-zone");
drop.addEventListener("dragover",e => { e.preventDefault(); drop.classList.add("dragging"); });
drop.addEventListener("dragleave",() => drop.classList.remove("dragging"));
drop.addEventListener("drop",e => {
  e.preventDefault(); drop.classList.remove("dragging");
  if (e.dataTransfer.files.length === 1) choose({sample:false,file:e.dataTransfer.files[0]}).catch(showError);
  else showError(new Error("Choose one CSV file per run."));
});
$("provider").addEventListener("change",() => { $("consent").checked = false; configure(); });
$("consent").addEventListener("change",configure);
$("analyze").addEventListener("click",() => runAnalysis().catch(showError));
$("nav-workspace").addEventListener("click",() => newAnalysis());
$("nav-history").addEventListener("click",() => showHistory().catch(showError));
document.querySelectorAll(".new-run").forEach(x => x.addEventListener("click",() => newAnalysis()));
document.querySelectorAll("[data-tab]").forEach(x => x.addEventListener("click",() => { if (activeReport) switchTab(x.dataset.tab); }));
$("cancel-delete").addEventListener("click",() => { $("delete-dialog").close(); deleteId = null; });
$("confirm-delete").addEventListener("click",() => removeRun().catch(showError));
function restoreLocation() {
  const where = location.hash.slice(1);
  if (where === "history") return showHistory(false);
  if (where.startsWith("run/") && where.length > 4) return openReport(where.slice(4),null,"overview",false);
  return newAnalysis(false);
}
window.addEventListener("popstate",() => Promise.resolve(restoreLocation()).catch(showError));
window.addEventListener("pageshow",e => { if (e.persisted) Promise.resolve(restoreLocation()).catch(showError); });
if (window.reviewHosted) {
  $("environment-label").textContent = "Web workspace";
  $("source-info").textContent = "Your CSV is sent to this site’s server for redaction and analysis. Use authorized review data.";
  const selector = $("provider");
  for (const option of Array.from(selector.options)) {
    if (option.value !== "local") option.remove();
  }
  selector.options[0].textContent = "Included classifier";
}
configure(); historyData().catch(showError);
if (location.hash) Promise.resolve(restoreLocation()).catch(showError);
