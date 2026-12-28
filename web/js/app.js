/* Genoarch web app: routing, term entry, rendering. Analysis runs in this browser via engine.js. */
(function () {
  "use strict";
  const GE = window.GenoarchEngine;
  const GL = window.GenoarchLiterature;
  const FU = window.GenoarchFirstUse; // optional (web/js/firstuse.js): first-use help, marks on rows, citation, knowledge date; every call is guarded
  const GP = window.GenoarchProgress || null; // js/progress.js (F31, F32, F36): download progress, background analysis, small screens; the page works without it
  const ROUTES = ["analyze", "method", "literature", "about", "legal"];
  const TITLES = { analyze: "Analyze | Genoarch", method: "Method | Genoarch", literature: "Literature | Genoarch", about: "About | Genoarch", legal: "Legal | Genoarch" };
  const EXAMPLES = [
    { key: "marfan", label: "Marfan-like", present: ["HP:0001166", "HP:0001083", "HP:0002616", "HP:0001519", "HP:0000545"], absent: [] },
    { key: "seizures", label: "Febrile and myoclonic seizures", present: ["HP:0002373", "HP:0002123", "HP:0001251", "HP:0001263"], absent: [] },
    { key: "nonspecific", label: "Nonspecific delay", present: ["HP:0001263", "HP:0001249"], absent: [] },
  ];
  const $ = (sel) => document.querySelector(sel);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const nf = (x) => Number(x).toLocaleString("en-US");
  const pct = (p) => (p == null ? "n/a" : p < 0.001 ? "<0.1%" : p < 0.1 ? (p * 100).toFixed(1) + "%" : Math.round(p * 100) + "%");
  const num = (x, d) => (x == null ? "n/a" : Number(x).toFixed(d));
  const pval = (p) => (p == null ? "n/a" : p < 0.001 ? p.toExponential(1) : p.toFixed(3));
  const hpoLink = (id) => `https://hpo.jax.org/browse/term/${encodeURIComponent(id)}`;
  const mono = (s) => `<span class="mono">${esc(s)}</span>`;
  const state = { engine: null, calibration: {}, method: null, terms: [], excluded: [], result: null, input: null, selected: 0, broadShare: 0.5,
    useServer: false, serverHealth: null, timer: null, token: 0, betaTouched: false, showCandidates: false, pending: null };
  // F31: backend { mode: "worker" | "main", engine, analyze() } (see openBackend), the abstention test still to run for the ranking on screen (nullJob), its
  // idle timer, whether it is running, the choice to run it only on request (Settings), the failure of the last try; F36: the build identifier.
  Object.assign(state, { backend: null, build: { commit: "unknown", short: "unknown" }, nullJob: null, nullTimer: null, nullBusy: false, nullManual: false, nullError: "" });

  // ------------------------------------------------------------------ routing
  let currentRoute = null;
  // F13: "#analyze?v=1&present=..." is the route "analyze" with a permalink after the question mark. Returns [route, payload], payload null when there is none.
  function splitHash() {
    const raw = (location.hash || "").replace(/^#/, ""), k = raw.indexOf("?");
    return k < 0 ? [raw, null] : [raw.slice(0, k), raw.slice(k + 1)];
  }
  // Returns false when the hash is not a route and the page was left alone (see below), true after the view was set.
  function route() {
    let [r] = splitHash();
    // F23: a hash that is the id of an element on the page (for example #main) is an in-page anchor, not a route. Once a view is showing, such a
    // hash leaves the view and the title alone; it used to open the analysis view and reset the title.
    if (!ROUTES.includes(r) && r && currentRoute && document.getElementById(r)) return false;
    if (!ROUTES.includes(r)) r = "analyze"; // "#home" and unknown hashes open the analysis view
    currentRoute = r;
    document.querySelectorAll(".view").forEach((v) => { v.hidden = v.dataset.view !== r; });
    document.querySelectorAll(".nav a").forEach((a) => { if (a.dataset.route === r) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
    document.title = TITLES[r];
    if (r === "method") renderMethod();
    if (r === "literature") openLiterature();
    return true;
  }

  // ------------------------------------------------------------------ data
  // F34: a retry asks the network again instead of the browser's cache.
  const fetchOptions = () => (state.retrying ? { cache: "reload" } : undefined);
  // The bytes of the index, from the copy embedded in the single-file build or downloaded (F31: with a progress bar and a line in the status region at every
  // quarter). They are decoded by openBackend, in a worker when the browser has one. F34: the page shows one plain sentence that points to Retry; the
  // technical detail goes to the console only (progress.js says the same sentence for a body that cannot be decoded in the worker).
  const indexUnreadable = (e) => { console.warn("Genoarch: the index could not be decoded:", e); return new Error("The HPO index could not be read, so the file may be incomplete or damaged. Press Retry; if this message stays, the site files are incomplete."); };
  async function loadIndex() {
    const emb = document.getElementById("ga-index");
    if (emb && emb.textContent.trim()) return GE.base64ToBytes(emb.textContent);
    let res;
    try { res = await fetch("data/index.json.gz", fetchOptions()); }
    catch (e) { throw new Error("The HPO index could not be loaded. Check the network connection, then press Retry."); }
    if (!res.ok) throw new Error(`The HPO index could not be loaded (HTTP ${res.status}).`);
    const seq = state.loadSeq; // UX03-07: the download goes on after another file failed; its progress must not overwrite the failure sentence in the status line
    try { return GP ? await GP.readBody(res, { say: (t) => { if (state.loadSeq === seq && !state.loadFailed) setStatus(t); } }) : await res.arrayBuffer(); }
    catch (e) { throw indexUnreadable(e); }
  }
  // The engine the page works with. With js/progress.js the index is decoded and the engine built in a worker, and the page keeps a search-only copy of the index
  // for typing and pasting; without a worker (or without that file) the full engine is built here, as before F31.
  async function openBackend(bytes, calibration) {
    if (GP) return GP.openBackend({ GE, bytes, calibration });
    let doc;
    try { doc = await GE.decodeIndexBytes(bytes); } catch (e) { throw indexUnreadable(e); }
    const engine = new GE.Engine(doc, calibration);
    return { mode: "main", engine, analyze: async (present, absent, opts) => engine.analyze(present, absent, opts), close() { /* nothing to stop */ } };
  }
  // F36: the identifier of the commit this copy of the site was built from; "unknown" when the build left no data/build-info.json (or #ga-build) behind.
  const loadBuild = () => (GP ? GP.readBuild({ doc: document, fetch: (url, init) => fetch(url, init), local: location.protocol === "file:" || !!document.getElementById("ga-index") })
    : Promise.resolve({ commit: "unknown", short: "unknown" }));
  async function loadJSON(id, url) {
    const emb = document.getElementById(id);
    if (emb && emb.textContent.trim()) return JSON.parse(emb.textContent);
    try { const r = await fetch(url); return r.ok ? r.json() : null; } catch (e) { return null; }
  }
  // The calibration file sets the temperature, blend weight and default disease sources behind every confidence value. Without a valid copy
  // the engine would fall back to other values (T 1.0, OMIM sources only), so the page stops with a visible error and shows no ranking (F33).
  // The single-file build embeds the file, so offline use is not affected; a page opened from disk already stops at the index.
  const calibrationError = (what) => new Error(`The calibration file ${what}. Genoarch does not show confidence values without it. Reload the page; if this message stays, the site files are incomplete.`);
  async function loadCalibration() {
    const emb = document.getElementById("ga-calibration");
    let doc;
    if (emb && emb.textContent.trim()) {
      try { doc = JSON.parse(emb.textContent); } catch (e) { throw calibrationError("is not valid JSON"); }
    } else {
      let res;
      try { res = await fetch("data/calibration.json", fetchOptions()); } catch (e) { throw calibrationError("could not be loaded"); }
      if (!res.ok) throw calibrationError(`could not be loaded (HTTP ${res.status})`);
      try { doc = await res.json(); } catch (e) { throw calibrationError("is not valid JSON"); }
    }
    const check = GE.validateCalibration(doc);
    if (!check.ok) throw calibrationError("is not valid: " + check.problems.join("; "));
    return doc;
  }

  // ------------------------------------------------------------------ scroll regions
  // A table wrapper that scrolls sideways (narrow screens) must be reachable by keyboard and have a name (WCAG 2.1.1, axe scrollable-region-focusable).
  function syncScrollRegions() {
    document.querySelectorAll(".table-scroll").forEach((el) => {
      if (el.classList.contains("lit-scroll")) return; // already focusable and labelled in index.html
      const overflows = el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1;
      if (overflows) {
        let h = el.previousElementSibling; // nearest heading before the wrapper, among its siblings and then its parent's
        for (let n = el; n && !(h && /^H[1-6]$/.test(h.tagName)); n = n.parentElement) { h = n.previousElementSibling; while (h && !/^H[1-6]$/.test(h.tagName)) h = h.previousElementSibling; if (n.tagName === "SECTION" || n.classList.contains("view")) break; }
        el.setAttribute("tabindex", "0"); el.setAttribute("role", "region");
        el.setAttribute("aria-label", ((h && h.textContent.trim()) || "Table") + " (scrollable)");
      } else { el.removeAttribute("tabindex"); el.removeAttribute("role"); el.removeAttribute("aria-label"); }
    });
  }
  let scrollTimer = null;
  const syncScrollSoon = () => { clearTimeout(scrollTimer); scrollTimer = setTimeout(syncScrollRegions, 120); };

  // ------------------------------------------------------------------ analyze UI
  function presentIds() { return state.terms.filter((t) => t.status === "present").map((t) => t.id); }
  function absentIds() { return state.terms.filter((t) => t.status === "absent").map((t) => t.id); }
  // F09: what was entered. A term entered by an obsolete or alternate identifier keeps it (input_id) next to the current id (id), and the analysis is
  // asked with the identifier that was entered, so that the engine's own sentence ("HP:0009999 was mapped to its current id HP:0001083.") reaches
  // the result. The ranking is the same either way.
  const sentId = (t) => t.input_id || t.id;
  const isReplaced = (t) => !!t.input_id && t.input_id !== t.id;
  // F14: the share of the index's diseases that a term is annotated to, and whether it is above the warning share set under Settings.
  const broad = (t) => (state.engine ? GE.broadInfo(state.engine, t.id, state.broadShare) : null);
  function inputBlock(terms) {
    const eigMin = state.engine ? state.engine.settings({}).eig_min_ic : null;
    return { terms: terms.map((t) => {
      const b = broad(t);
      return { role: t.status, input_id: sentId(t), resolved_id: t.id, name: t.name, replaced: isReplaced(t), n_diseases: b ? b.n_diseases : null,
        share_of_diseases: b ? Number(b.share.toFixed(6)) : null, uninformative: b ? b.uninformative : null };
    }), uninformative_share_above: Number(state.broadShare.toFixed(6)), uninformative_share_default: state.engine ? Number(GE.broadThreshold(state.engine).toFixed(6)) : null,
      uninformative_rule: `a term annotated to a larger share of the index's diseases than this is called uninformative; default exp(-eig_min_ic) with eig_min_ic ${eigMin}; a warning only, no term is blocked` };
  }
  // The notes under a term row: a replaced identifier (F09) and an uninformative term (F14).
  function termNotes(t) {
    const notes = [];
    if (isReplaced(t)) notes.push(`${esc(t.input_id)} is an obsolete or alternate identifier, replaced by ${esc(t.id)}.`);
    const b = broad(t);
    if (b && b.uninformative) {
      notes.push(`<strong>Uninformative term:</strong> annotated to ${esc(nf(b.n_diseases))} of the ${esc(nf(b.n_index))} diseases in the index (${esc(pct1(b.share))}), so it separates few diseases from the rest. Choose a more specific term if one fits.`);
    }
    return notes;
  }
  const pct1 = (x) => `${(x * 100).toFixed(1)}%`;

  // The line under the search box (role=status): what the last paste or search did, in words. Empty text hides it.
  function say(msg) { const el = $("#input-status"); if (el) el.textContent = msg || ""; }

  function addTerm(id, status, inputId) {
    const eng = state.engine; if (!eng) return null;
    const [i, st] = eng.resolve(id);
    if (i === null) return null;
    const cid = eng.kb.termIds[i];
    let term = state.terms.find((t) => t.id === cid);
    if (term) term.status = status || term.status;
    else { term = { id: cid, name: eng.kb.names[i], status: status || "present", input_id: inputId || (st === "alt" ? GE.normalizeHpoId(id) : null) }; state.terms.push(term); }
    renderTerms(); schedule();
    return term;
  }
  // Apply what GE.planPaste decided: add the terms, switch the status of listed ones the plan changes, and say it all in the status line.
  function applyPlan(plan) {
    let changed = false;
    for (const a of plan.add) {
      const t = state.terms.find((x) => x.id === a.id);
      if (!t) { state.terms.push({ id: a.id, name: a.name, status: a.status, input_id: a.input_id || null }); changed = true; }
      else if (t.status !== a.status) { t.status = a.status; changed = true; }
    }
    say(plan.message);
    if (changed) { renderTerms(); schedule(); }
  }
  function renderTerms() {
    const list = $("#term-list");
    list.innerHTML = state.terms.map((t, k) => { const notes = termNotes(t); return `<li class="term ${t.status === "absent" ? "is-absent" : ""}${notes.length ? " has-note" : ""}">
      <span class="t-name">${esc(t.name)}</span>
      <a class="t-id" href="${hpoLink(t.id)}" target="_blank" rel="noopener noreferrer">${esc(t.id)}</a>${notes.length ? `
      <span class="t-notes">${notes.map((n) => `<span class="t-note">${n}</span>`).join("")}</span>` : ""}
      <span class="seg" role="radiogroup" aria-label="${esc(t.name)} status">
        <label class="seg-opt"><input type="radio" name="status-${k}" value="present" data-k="${k}" data-status="present"${t.status === "present" ? " checked" : ""}><span>Present</span></label><label class="seg-opt"><input type="radio" name="status-${k}" value="absent" data-k="${k}" data-status="absent" aria-describedby="absent-note"${t.status === "absent" ? " checked" : ""}><span>Absent</span></label>
      </span>
      <button type="button" class="remove" data-remove="${k}" aria-label="Remove ${esc(t.name)}">×</button></li>`; }).join("");
    const np = presentIds().length, na = absentIds().length;
    $("#term-count").textContent = state.terms.length ? `${np} present, ${na} absent` : "";
    $("#permalink-box").hidden = true; // a link made for an earlier list must not stay on screen as if it were this one
    updateAbsentNote();
  }
  // F03: say what the Absent control does at the current absent weight (beta). At the fitted weight, 0, it leaves the scores, the ranking and p
  // untouched; the marks are still part of the query, so they are recorded in the export.
  function updateAbsentNote() {
    const note = $("#absent-note"); if (!note || !state.engine) return;
    let beta = 0; try { beta = state.engine.settings(currentOptions()).beta; } catch (e) { beta = 0; } // an invalid setting is reported by run()
    note.textContent = beta > 0 ? `At absent weight ${num(beta, 2)} (Settings), marking a phenotype Absent lowers the score of diseases that list it. It is also recorded in the export.` :
      "Marking a phenotype Absent does not change the ranking at the fitted setting (absent weight 0). It is recorded in the export.";
    note.hidden = !state.terms.length;
  }
  function renderExcluded() {
    $("#excluded-box").hidden = !state.excluded.length;
    $("#excluded-list").innerHTML = state.excluded.map((d, k) => `<li><span>${esc(d.name)}</span><button type="button" class="text-button sm" data-unexclude="${k}" aria-label="Restore ${esc(d.name)}">Restore</button></li>`).join("");
  }

  function currentOptions() {
    const universe = document.querySelector('input[name="universe"]:checked').value;
    const o = { mode: $("#mode-select").value, universe, null_samples: Number($("#null-select").value),
      exclude_diseases: state.excluded.map((d) => d.id), top_k: 20 };
    if (state.betaTouched && $("#beta-input").value !== "") o.beta = Number($("#beta-input").value);
    return o;
  }
  function fittedBeta() {
    const o = { mode: $("#mode-select").value, universe: document.querySelector('input[name="universe"]:checked').value };
    return state.engine ? state.engine.settings(o).beta : 0;
  }
  function schedule() { clearTimeout(state.timer); cancelNull(); updateAbsentNote(); state.timer = setTimeout(run, 180); }

  // F01: "answered" or "abstained". The engine sets it; a server result that predates the field (the API response model drops fields it does
  // not declare) gets it derived from the open-world test here, so the page and the export always carry it.
  function withStatus(res) {
    if (res && !res.status && res.uncertainty && res.uncertainty.open_world) res.status = res.uncertainty.open_world.abstain ? "abstained" : "answered";
    return res;
  }
  // F15: the provenance block of a result: read from the files the page loaded (index metadata and calibration), "unknown" where they hold nothing. A
  // result a server computed gets the block from what that server's health reply says, never from this page's own index, which may differ from the server's.
  // F36: tool_commit is the build of this page (data/build-info.json) for a result this page computed, and stays "unknown" when the build left none.
  const provenanceFor = (res) => {
    if (state.useServer) return GE.provenanceBlock({ health: state.serverHealth, engineString: res.engine });
    const block = GE.provenanceBlock({ engine: state.engine });
    if (state.build && state.build.commit !== "unknown") block.tool_commit = state.build.commit;
    return block;
  };
  // F37: the keys the page adds to the result it holds: the file format and its schema_version, and the provenance block.
  function withProvenance(res) { if (res) { res.format = GE.RESULT_FORMAT; res.schema_version = GE.SCHEMA_VERSION; res.provenance = provenanceFor(res); } return res; }
  // F18: the HPO statement and citation exactly as NOTICE gives them (also printed on the Legal page). Tests compare both with NOTICE and the
  // releases in the statement with the index metadata, so a new HPO release cannot leave an old statement behind.
  const HPO_NOTICE = {
    statement: "This product uses the Human Phenotype Ontology (ontology release 2026-09-01, annotation release 2026-09-02). Find out more at http://www.human-phenotype-ontology.org",
    citation: "Gargano MA, Matentzoglu N, Coleman B, et al. The Human Phenotype Ontology in 2024: phenotypes around the world. Nucleic Acids Research 2024;52(D1):D1333-D1346. doi:10.1093/nar/gkad1005 (PubMed 37953324, record read 2026-11-29).",
  };
  // F17: the sentence on the Legal page and in the export. The version is the one in the metadata of the index that produced the result.
  const derivedSentence = () => `The index is derived from HPO release ${state.engine.kb.meta.ontology_version}; see Data card.`;
  // What "Copy results as JSON" puts on the clipboard: the result as computed, with engine and status first, then the data notice (derived index, HPO statement and citation).
  // UX03-12: a result computed from a built-in example set carries input.source, so an archived file cannot be taken for a case.
  const inputWithSource = (input) => { const src = FU && FU.exampleSource ? FU.exampleSource() : null; return input && src ? Object.assign({}, input, { source: src }) : input; };
  const exportDocument = (res) => Object.assign({ format: res.format, schema_version: res.schema_version, engine: res.engine, status: res.status,
    research_use_only: res.research_use_only || GE.RESEARCH_USE_ONLY, provenance: res.provenance,
    data_notice: { index: derivedSentence(), hpo_statement: HPO_NOTICE.statement, hpo_citation: HPO_NOTICE.citation, knowledge: FU ? FU.knowledgeSentenceFor(state) : undefined },
    input: inputWithSource(state.input) }, res);

  // F31: with a worker the ranking is computed first, without random patients, and shown as provisional; the abstention test follows (see armNull). `only.final`
  // asks for the complete analysis in one step: a saved file is compared with the final ranking and status.
  async function run(only) {
    if (!state.engine) return;
    const present = state.terms.filter((t) => t.status === "present").map(sentId), absent = state.terms.filter((t) => t.status === "absent").map(sentId);
    if (!present.length) { state.pending = null; cancelNull(); $("#results").hidden = true; setStatus("Add at least one present phenotype to see a ranking: type a term above, paste identifiers, or choose an example set."); return null; }
    const token = ++state.token, snapshot = state.terms.map((t) => Object.assign({}, t));
    cancelNull();
    setStatus("Analyzing…");
    await new Promise((r) => setTimeout(r, 20));
    try {
      let res, provisional = false;
      const opts = currentOptions();
      if (state.useServer) {
        const r = await fetch("analyze", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(Object.assign({ present, absent }, opts)) });
        const j = await r.json();
        if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "The server rejected the request.");
        res = j;
      } else if (state.backend.mode === "worker" && !(only && only.final) && Number(opts.null_samples) >= 20) { // the engine runs no test for fewer than 20 random patients
        res = await state.backend.analyze(present, absent, Object.assign({}, opts, { null_samples: 0 })); provisional = true;
      } else res = await state.backend.analyze(present, absent, opts);
      if (token !== state.token) return null;
      state.result = withProvenance(withStatus(res)); state.input = inputBlock(snapshot); state.selected = 0;
      if (provisional) { state.result.status = "pending"; state.nullJob = { token, present, absent, opts }; state.nullError = ""; }
      renderResults();
      if (provisional) armNull();
      return state.result;
    } catch (e) { if (token !== state.token) return null; /* a newer analysis owns the status line */ state.pending = null; setStatus(e.message || String(e), true); $("#results").hidden = true; return null; }
  }
  // F24 (WCAG 2.4.3): Rule out, Present and Absent in the next-phenotype table, and Restore re-render the page, which removes the button that
  // had focus. The action says what changed (said in the status region once the ranking is drawn) and, for a keyboard activation, where focus
  // goes: the same place in the new table, which is the next row, or the results heading when there is no next row.
  const queueChange = (said, focusSelector) => { state.pending = { said, focus: focusSelector || null }; };
  const focusOrHeading = (selector) => {
    const el = selector ? document.querySelector(selector) : null;
    const target = el && !el.closest("[hidden]") ? el : $("#results-title"); // a folded or missing row cannot take focus
    if (target) target.focus();
  };
  // The ranking is drawn some time after the click. Focus moves only if it was lost with the removed button; a user who has already moved on
  // to another control keeps their place.
  const focusIsLost = () => { const a = document.activeElement; return !a || a === document.body || a === document.documentElement; };
  function applyPendingChange(keepSaid) { // keepSaid: a provisional ranking moves focus now but leaves what was said for the announcement of the final one
    const p = state.pending; state.pending = keepSaid && p ? { said: p.said, focus: null } : null;
    if (p && p.focus && focusIsLost()) focusOrHeading(p.focus);
  }

  // ------------------------------------------------------------------ F31: the abstention test after the ranking
  // With a worker, the first result of an analysis has no random patients and carries status "pending". The page says so, names no top gene or disease and does
  // not export it. The abstention test runs in the worker once the list has not changed for GP.config.idleMs, or when the button is pressed (only then, when the
  // Settings box is ticked). Its result replaces the first one: the ranking, the probabilities and the tables are the same numbers (tests/js/test_worker.py);
  // the open-world test, the z column and the status are added.
  const WITHHELD = "withheld until the abstention test has finished";
  const isPending = () => !!state.result && state.result.status === "pending";
  function setNullStatus(text) { const el = $("#null-status"); if (el) el.textContent = text || ""; }
  function cancelNull() { // an edit makes the ranking on screen stale, and with it the test that was to follow
    clearTimeout(state.nullTimer); state.nullTimer = null;
    if (state.nullJob || state.nullBusy) { state.nullJob = null; state.nullError = ""; setNullStatus(""); updatePending(); }
  }
  function armNull() {
    if (!state.nullJob) return;
    clearTimeout(state.nullTimer); state.nullTimer = null;
    if (state.nullManual) setNullStatus("Provisional ranking. The abstention test runs when you press Run abstention test now.");
    else state.nullTimer = setTimeout(runNull, GP.config.idleMs);
    updatePending();
  }
  async function runNull() {
    const job = state.nullJob;
    if (!job || job.token !== state.token || state.nullBusy) return;
    clearTimeout(state.nullTimer); state.nullTimer = null;
    state.nullBusy = true; state.nullError = ""; setNullStatus("Computing abstention test…"); updatePending();
    const pressed = document.activeElement && document.activeElement.id === "run-null"; // a keyboard or mouse user pressed the button
    try {
      const res = await state.backend.analyze(job.present, job.absent, job.opts);
      if (job.token !== state.token) return; // an edit came in: the newer analysis owns the page
      state.result = withProvenance(withStatus(res)); // state.input and state.selected stay: it is the same list
      state.nullJob = null; setNullStatus("");
      renderResults(true);
      if (pressed && (focusIsLost() || document.activeElement === $("#run-null"))) $("#results-title").focus(); // the button went with the notice: focus goes to the results heading
    } catch (e) {
      if (job.token !== state.token) return;
      state.nullError = e && e.message ? e.message : String(e);
      setNullStatus("The abstention test could not be run. " + state.nullError);
    } finally { state.nullBusy = false; updatePending(); }
  }
  // The notice above a provisional result, the button in it, and the three export controls while the result is provisional.
  function updatePending() {
    const box = $("#null-pending"), btn = $("#run-null"), text = $("#null-pending-text");
    if (!box || !btn || !text) return;
    box.hidden = !isPending();
    if (isPending()) {
      text.textContent = "Provisional ranking: the abstention test has not finished, so no top gene or disease is named and the result cannot be exported. " +
        (state.nullBusy ? "Computing abstention test…" : state.nullError ? `The test could not be run: ${state.nullError}` : !state.nullJob ? "" :
          state.nullManual ? "It runs when you press the button." : "It starts when you stop editing and takes a few seconds.");
      btn.hidden = !state.nullJob;
      if (state.nullBusy) btn.setAttribute("aria-disabled", "true"); else btn.removeAttribute("aria-disabled");
    }
    const note = $("#copy-note");
    for (const sel of ["#download-json", "#download-csv", "#copy-json"]) { const b = $(sel); if (b) { if (isPending()) b.setAttribute("aria-disabled", "true"); else b.removeAttribute("aria-disabled"); } }
    if (!isPending() && note && /^This result is provisional/.test(note.textContent)) note.textContent = "";
  }
  // A provisional result is not exported: the file would say "pending" where the result of the abstention test belongs.
  function exportBlocked() {
    if (!isPending()) return false;
    $("#copy-note").textContent = "This result is provisional: the abstention test has not finished. Wait for it, or press Run abstention test now, then export.";
    return true;
  }
  function setStatus(msg, isError) { const s = $("#status"); s.textContent = msg; s.classList.toggle("error", !!isError); s.hidden = !msg; }

  const probCell = (p) => `<td class="prob"><span class="pv">${pct(p)}</span><span class="prob-bar" aria-hidden="true"><span style="width:${Math.max(0, Math.min(100, p * 100)).toFixed(2)}%"></span></span></td>`;

  function renderResults(keep) { // keep: the abstention test replaces the provisional tables in place, so the keyboard position inside them is kept
    const res = state.result, u = res.uncertainty, ow = u.open_world, s = res.settings;
    const abstained = res.status === "abstained";
    // F31: "pending" is the first result of a two-step analysis (no random patients yet): shown as provisional, with no headline. The focus helpers keep the
    // keyboard position when the final result replaces the tables.
    const pendingNull = res.status === "pending", restore = GP && keep ? GP.keepPlace(document) : () => false;
    const warn = res.query.warnings.concat(res.query.unresolved.map((x) => `${x.input} was not used (${x.status.replace("_", " ")}).`));
    // F11: the engine says that ancestors were folded into more specific terms; the page also names them.
    const used = new Set((res.query.present_used || []).map((x) => x.id)), folded = res.query.present_used ? res.query.present.filter((x) => !used.has(x.id)) : [];
    if (folded.length) warn.push(`Folded: ${folded.map((x) => `${x.name} (${x.id})`).join("; ")}.`);
    setStatus(warn.join(" "));
    $("#results").hidden = false;
    const g = res.genes[0], d = res.diseases[0];
    // The test compares the patient's best disease score with random phenotype sets; it does not show that the top disease is correct, and an
    // abstention does not show that no disease fits (F02). The figures in the sentence come from the method card (the evaluation logs).
    const owEval = ((state.method || {}).evaluation || {}).open_world || {}, owRate = owEval.abstain_rate_in_kb, owAuc = owEval.auroc_p_gene_removed_vs_in_kb;
    // UX03-17: the strict abstain rate (the case's own paper withheld, same 200 cases) stands beside the in-index rate; it is typed once, as LPO_OPEN_WORLD.
    const owStrict = ` (and for ${(LPO_OPEN_WORLD.abstain_rate * 100).toFixed(1)}% of the same cases with the case’s own paper withheld)`;
    const owNote = (lead) => owRate == null ? "" : ` ${lead}: in the evaluation (case’s own paper in the index) the test abstained for ${(owRate * 100).toFixed(1)}% of ${owEval.n_cases || "the"} test cases whose disease was in the index${owStrict}` +
      (owAuc == null ? "" : `, and its p-value barely told those cases from cases with the causal gene’s diseases removed (AUROC ${num(owAuc, 3)}; 0.5 is chance)`) + ` (<a href="#method">Method</a>).`;
    // F03: p is a fraction of the random patients, so near the cutoff another run could land on the other side. The band comes from the sample count.
    const borderline = GE.isBorderline(ow.p_value, ow.alpha, ow.samples);
    const owP = `p = ${mono(pval(ow.p_value))}, ${mono(ow.samples)} random patients` +
      (borderline ? `; borderline: within ${num(GE.borderlineHalfWidth(ow.alpha, ow.samples), 3)} of the ${ow.alpha} cutoff, the sampling error at ${ow.samples} random patients` : "");
    const owText = pendingNull ? "Not run yet. The ranking is provisional until the abstention test has finished." : ow.p_value == null ? "Open-world test off" : ow.abstain ?
      `Not better than random sets (${owP}).${owNote("This does not show that no disease fits")}` :
      `Better than random phenotype sets (${owP}).${owNote("This does not show that the top disease is correct")}`;
    const ann = $("#result-announce"), said = state.pending && state.pending.said ? state.pending.said + " " : "";
    if (ann && abstained) ann.textContent = `${said}Result updated. No top gene or disease is shown: the phenotypes match no disease better than random phenotype sets (p = ${pval(ow.p_value)}${borderline ? ", borderline" : ""}). Add more specific phenotype terms, or choose Show candidates anyway.`;
    else if (ann && !pendingNull) ann.textContent = said + "Ranking updated." + (g ? ` Top gene ${g.symbol}, ${pct(g.posterior)} probability derived from disease posteriors.` : "") + (d ? ` Top disease ${d.name}, ${pct(d.posterior)}.` : "") +
      (ow.p_value == null ? "" : ow.abstain ? " Open-world test: abstain, not better than random phenotype sets." : ` Open-world test: better than random phenotype sets${borderline ? ", borderline" : ""}.`);
    const rows = [
      ["Top gene", pendingNull ? WITHHELD : g ? `<span class="sym">${esc(g.symbol)}</span>, ${mono(pct(g.posterior))}, probability derived from disease posteriors` : "none", ""],
      ["Top disease", pendingNull ? WITHHELD : d ? `${esc(d.name)} (${mono(d.id)}), ${mono(pct(d.posterior))}` : "none", ""],
      ["Open-world test", owText, pendingNull || ow.abstain ? "warn" : ""],
      ["Entropy and margin", `${mono(num(u.entropy_bits, 2) + " bits")} (${mono(pct(u.entropy_norm))} of the maximum); top-1 margin ${mono(pct(u.top1_margin))}`, ""],
      ["Without a linked gene", FU ? FU.noGeneHtml(pct(u.no_known_gene_mass)) : `${mono(pct(u.no_known_gene_mass))} of the disease probability`, ""],
      ["Phenotypes", phenotypesText(), ""],
      ["Settings", `${esc(modeName(s.mode))}, ${nf(s.n_universe)} diseases, T ${mono(num(s.T, 3))}, absent weight ${mono(num(s.beta, 2))}${(s.fitted_values !== undefined ? s.fitted_values : s.calibrated) ? ", fitted values" : ", user override"}`, ""],
    ];
    // F01: when the test abstains, one sentence (#refusal) replaces the two headline rows and the ranked tables fold behind a button.
    $("#summary").innerHTML = (abstained ? rows.slice(2) : rows).map(([l, v, cls]) => `<div${cls ? ` class="${cls}"` : ""}><dt>${l}</dt><dd>${v}</dd></div>`).join("");
    $("#results").dataset.status = abstained ? "abstained" : pendingNull ? "pending" : "answered";
    $("#refusal").hidden = !abstained;
    if (!abstained && !pendingNull) state.showCandidates = false; // the choice is kept only while the status stays "abstained" (a provisional result in between leaves it alone)
    applyFold();
    $("#gene-list").innerHTML = res.genes.slice(0, 15).map((x) => `<tr>
      <td class="rk">${x.rank}</td><td class="name"><span class="sym">${esc(x.symbol)}</span></td>${probCell(x.posterior)}
      <td class="sub">${x.diseases.slice(0, 2).map((y) => esc(y.name)).join("; ")}${x.n_diseases > 2 ? `; ${x.n_diseases - 2} more` : ""}</td></tr>`).join("");
    $("#disease-list").innerHTML = res.diseases.slice(0, 15).map((x, k) => `<tr class="selectable ${k === state.selected ? "selected" : ""}" data-select="${k}">
      <td class="rk">${x.rank}</td>
      <td class="name"><button type="button" class="row-pick" aria-pressed="${k === state.selected}" title="Show the evidence for this disease">${esc(x.name)}</button></td>
      <td class="id">${esc(x.id)}</td>
      <td class="mono-list">${x.genes.length ? esc(x.genes.slice(0, 4).join(", ")) + (x.genes.length > 4 ? `, +${x.genes.length - 4}` : "") : `<span class="sans">no linked gene</span>`}</td>
      ${probCell(x.posterior)}
      <td class="num">${x.z_null != null ? num(x.z_null, 1) : ""}</td>
      <td class="act"><button type="button" class="text-button sm" data-exclude="${k}" aria-label="Rule out ${esc(x.name)}">Rule out</button></td></tr>`).join("");
    $("#next-list").innerHTML = (res.next_phenotypes || []).map((x) => `<tr>
      <td class="name">${esc(x.name)}${x.supports.length ? `<span class="sub-line">supports ${esc(x.supports[0].name)}</span>` : ""}</td>
      <td class="id"><a href="${hpoLink(x.id)}" target="_blank" rel="noopener noreferrer">${esc(x.id)}</a></td>
      <td class="num">${num(x.eig_bits, 2)}</td><td class="num">${pct(x.p_present)}</td>
      <td class="act"><button type="button" class="btn" data-add="${esc(x.id)}" data-status="present" aria-label="Mark ${esc(x.name)} present">Present</button>
        <button type="button" class="btn neutral" data-add="${esc(x.id)}" data-status="absent" aria-label="Mark ${esc(x.name)} absent" aria-describedby="absent-note">Absent</button></td></tr>`).join("") ||
      `<tr><td colspan="5" class="empty-row">No informative phenotype is left to ask about for the top diseases.</td></tr>`;
    $("#hyp-list").innerHTML = (res.hypotheses || []).map((h) => `<tr>
      <td class="name"><span class="sym">${esc(h.symbol)}</span><span class="sub-line">Known links: ${h.known_diseases.map((y) => esc(y.name)).join("; ")}</span></td>
      <td>${mono(h.n_evidence)} terms<span class="sub-line">mean matched IC ${num(h.score, 2)}</span></td>
      <td><ul class="evlist">${h.evidence.map((e) => `<li><b>${esc(e.term.name)}</b> <span class="sub">(shares ${esc(e.mica.name)}, IC ${num(e.ic, 1)}, via ${esc(e.via_disease.name)})</span></li>`).join("")}</ul></td></tr>`).join("") ||
      `<tr><td colspan="3" class="empty-row">No gene outside the top diseases matches two or more specific phenotypes of this patient.</td></tr>`;
    renderEvidence(); renderProvenance(res); syncScrollSoon();
    if (FU) FU.afterResults({ state });
    applyPendingChange(pendingNull);
    updatePending();
    restore();
  }
  // F15: the provenance block as it is in the export, in plain words: it is on the page so that a screenshot or a printout carries it too.
  function renderProvenance(res) {
    const p = res.provenance, list = $("#prov-list"); if (!p || !list) return;
    const cal = p.calibration, c = p.index_counts, count = (v) => (typeof v === "number" ? nf(v) : esc(v));
    const files = Array.isArray(p.input_files) ? `<ul>${p.input_files.map((f) => `<li>${mono(f.name)}, sha256 <code>${esc(f.sha256)}</code></li>`).join("")}</ul>` : esc(p.input_files);
    const rows = [
      ["Status", esc(res.status)],
      ["Engine", `${mono(p.engine)}, computed by the ${esc(p.computed_by)}`],
      ["HPO ontology release", mono(p.hpo_ontology_release)],
      ["HPO annotation release", mono(p.hpo_annotation_release)],
      ["Index build date", mono(p.index_build_date)],
      ["Index contents", `${count(c.terms)} terms, ${count(c.diseases)} diseases, ${count(c.genes)} genes, ${count(c.annotations)} annotations`],
      ["Source file hashes", files],
      ["Calibration", `created ${mono(cal.created_utc)}; fitted on ${esc(cal.fitted_on)}, ${count(cal.fitted_on_cases)} cases; variant ${esc(cal.variant)}`],
    ];
    list.innerHTML = rows.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");
    $("#prov-ruo").textContent = res.research_use_only || "";
  }
  // F09: the query as it was asked: how many phenotypes, and which identifiers were replaced by their current ones.
  function phenotypesText() {
    const terms = (state.input && state.input.terms) || [], np = terms.filter((t) => t.role === "present").length, na = terms.length - np;
    const replaced = terms.filter((t) => t.replaced);
    const broadTerms = terms.filter((t) => t.uninformative);
    return `${mono(np)} present, ${mono(na)} absent.` + (replaced.length ? ` Replaced identifiers: ${replaced.map((t) => `${mono(t.input_id)} by ${mono(t.resolved_id)} (${esc(t.name)})`).join("; ")}.` : "") +
      (broadTerms.length ? ` Uninformative terms (annotated to more than ${esc(pct1(state.input.uninformative_share_above))} of the diseases): ${broadTerms.map((t) => `${esc(t.name)} (${mono(t.resolved_id)}, ${esc(pct1(t.share_of_diseases))})`).join("; ")}.` : "");
  }
  // F01: while the status is "abstained" the ranked tables and the evidence stay folded until "Show candidates anyway" is used. The tables are
  // always rendered, so folding hides and never removes data.
  function applyFold() {
    const open = $("#results").dataset.status !== "abstained" || state.showCandidates;
    $("#candidates").hidden = !open; $("#evidence-section").hidden = !open;
    $("#show-candidates").setAttribute("aria-expanded", String(open));
  }
  function modeName(m) { return { blended: "Blended best-match average", asymmetric: "Patient-to-disease best-match average", symmetric: "Symmetric best-match average" }[m] || m; }
  function renderEvidence() {
    const res = state.result, ev = res.evidence[state.selected];
    if (!ev) { $("#ev-table").innerHTML = ""; return; }
    $("#ev-sub").textContent = `Why ${ev.disease.name} (${ev.disease.id}) matches. Select another disease in the list to compare.`;
    const pres = ev.present.map((r) => `<tr><td>${esc(r.term.name)}</td><td>${r.match ? esc(r.match.name) : "none"}</td><td>${esc(r.mica.name)}</td><td class="num">${num(r.ic, 2)}</td><td class="num">${r.frequency == null ? "unknown" : pct(r.frequency)}</td></tr>`).join("");
    const abs = ev.absent.length ? `<tr class="section"><td colspan="5">Absent phenotypes annotated to this disease</td></tr>` +
      ev.absent.map((r) => `<tr><td>${esc(r.term.name)}</td><td>${esc(r.annotated.name)}</td><td></td><td class="num">${num(r.ic, 2)}</td><td class="num">${pct(r.frequency)}</td></tr>`).join("") : "";
    $("#ev-table").innerHTML = `<thead><tr><th scope="col">Patient phenotype</th><th scope="col">Closest disease annotation</th><th scope="col">Shared ancestor</th><th scope="col" class="num">IC (nats)</th><th scope="col" class="num">Frequency in disease</th></tr></thead><tbody>${pres}${abs}</tbody>`;
  }

  // ------------------------------------------------------------------ search box
  function setupSearch() {
    const input = $("#term-search"), list = $("#term-results");
    let items = [], active = -1, timer = null, sayTimer = null, lastMessage = "", lastInfo = null;
    const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); active = -1; input.removeAttribute("aria-activedescendant"); };
    const paint = () => {
      list.innerHTML = items.map((h, k) => `<li id="opt-${k}" role="option" aria-selected="${k === active}" data-k="${k}"><span class="s-name">${esc(h.name)}</span>
        <span class="s-meta">${esc(h.id)}${lastInfo && lastInfo.status === "alt" && lastInfo.resolved === h.id ? `, replaces ${esc(lastInfo.id)}` : ""}${h.synonym ? `, matched “${esc(h.synonym)}”` : ""}, ${h.n_diseases === 0 ? "no disease annotated to it" : h.n_diseases === 1 ? "1 disease" : `${nf(h.n_diseases)} diseases`}</span></li>`).join("");
      if (active >= 0) input.setAttribute("aria-activedescendant", `opt-${active}`);
    };
    // F08: the line under the box always says what the box did with the input. The count of suggestions waits for a pause in typing so that a screen
    // reader does not read one message per key; a key press that needs an answer (Enter, leaving the box) says it at once.
    const sayLater = (msg) => { clearTimeout(sayTimer); sayTimer = setTimeout(() => say(msg), msg ? 350 : 0); };
    const sayAgain = (msg) => { clearTimeout(sayTimer); const el = $("#input-status"); if (el) el.textContent = ""; sayTimer = setTimeout(() => say(msg), 40); };
    const choose = (k) => {
      const h = items[k]; if (!h) return;
      clearTimeout(sayTimer);
      const was = (state.terms.find((t) => t.id === h.id) || {}).status || null;
      const typedAlt = lastInfo && lastInfo.status === "alt" && lastInfo.resolved === h.id ? lastInfo.id : null; // the obsolete or alternate id that was typed
      addTerm(h.id, "present", typedAlt);
      say((was === null ? `Added ${h.name} (${h.id}) as present.` : was === "present" ? `${h.name} (${h.id}) is already in the list as present.` : `${h.name} (${h.id}) was marked absent and is now present.`) +
        (typedAlt ? ` ${typedAlt} is an obsolete or alternate identifier, replaced by ${h.id}.` : "") +
        (() => { const b = GE.broadInfo(state.engine, h.id, state.broadShare); return b && b.uninformative ? ` ${GE.broadWarning([b], state.broadShare)}` : ""; })());
      input.value = ""; close(); input.focus();
    };
    const refresh = () => {
      timer = null;
      if (!state.engine) return;
      const d = GE.describeSearch(state.engine, input.value, 12);
      items = d.hits; active = d.active; lastMessage = d.message; lastInfo = d.info;
      sayLater(d.message);
      if (!items.length) { close(); return; }
      paint(); list.hidden = false; input.setAttribute("aria-expanded", "true");
    };
    input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(refresh, 90); });
    input.addEventListener("paste", (e) => { // a pasted Phenopacket, or a list of ids or term names, adds every term at once and says what it did (F10, F11)
      const text = (e.clipboardData && e.clipboardData.getData("text")) || "";
      if (!state.engine) return;
      const plan = GE.planPaste(state.engine, text, new Map(state.terms.map((t) => [t.id, t.status])), { broadShare: state.broadShare });
      if (!plan.intercept) return; // one phrase without an identifier is typed into the box as usual
      clearTimeout(sayTimer); e.preventDefault(); applyPlan(plan);
    });
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && timer !== null) { clearTimeout(timer); refresh(); } // a pasted id followed at once by Enter must not be dropped by the debounce
      if (e.key === "Enter" && input.value.trim()) { // Enter never ends in silence
        if (list.hidden) { sayAgain(lastMessage || "Nothing was added."); return; }
        if (active < 0) { sayAgain("No suggestion is selected. Press the Down arrow key to choose one, then press Enter."); e.preventDefault(); return; }
      }
      if (list.hidden) return;
      if (e.key === "ArrowDown") { active = Math.min(items.length - 1, active + 1); paint(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { active = Math.max(0, active - 1); paint(); e.preventDefault(); }
      else if (e.key === "Enter") { choose(active); e.preventDefault(); }
      else if (e.key === "Escape") close();
    });
    list.addEventListener("mousedown", (e) => { const li = e.target.closest("li[data-k]"); if (li) { e.preventDefault(); choose(Number(li.dataset.k)); } });
    input.addEventListener("blur", () => { // leaving the box with text in it adds nothing; say so, so that the text is not mistaken for a term in the list
      setTimeout(close, 120);
      const typed = input.value.trim();
      if (typed) { clearTimeout(sayTimer); say(`“${typed.length > 40 ? typed.slice(0, 39) + "…" : typed}” is still in the search box and was not added. Return to the box and press Enter on a suggestion to add a term.`); }
    });
  }

  // ------------------------------------------------------------------ controls
  function setupControls() {
    $("#example-buttons").innerHTML = EXAMPLES.map((x) => `<button type="button" class="text-button" data-example="${x.key}">${esc(x.label)}</button>`).join("");
    document.addEventListener("click", (e) => {
      const t = e.target;
      if (t.closest("[data-example]")) { loadExample(t.closest("[data-example]").dataset.example); return; }
      if (t.dataset.status && t.dataset.k !== undefined) {
        const k = Number(t.dataset.k), st = t.dataset.status;
        state.terms[k].status = st; renderTerms(); schedule();
        if (e.detail === 0) { const again = document.querySelector(`#term-list [data-k="${k}"][data-status="${st}"]`); if (again) again.focus(); } // keep the keyboard position
        return;
      }
      if (t.dataset.remove !== undefined) {
        state.terms.splice(Number(t.dataset.remove), 1); renderTerms(); schedule();
        if (e.detail === 0) $("#term-search").focus();
        return;
      }
      if (t.dataset.add) {
        const tr = t.closest("tr"), n = tr ? Array.prototype.indexOf.call(tr.parentNode.children, tr) + 1 : 0;
        const term = addTerm(t.dataset.add, t.dataset.status);
        if (term) queueChange(`Marked ${term.name} ${term.status}.`, e.detail === 0 && n ? `#next-list tr:nth-child(${n}) [data-add][data-status="${t.dataset.status}"]` : null);
        return;
      }
      if (t.dataset.exclude !== undefined) {
        const k = Number(t.dataset.exclude), d = state.result.diseases[k];
        state.excluded.push({ id: d.id, name: d.name }); renderExcluded();
        queueChange(`Ruled out ${d.name}.`, e.detail === 0 ? `#disease-list [data-exclude="${k}"]` : null);
        schedule(); e.stopPropagation(); return;
      }
      if (t.dataset.unexclude !== undefined) {
        const k = Number(t.dataset.unexclude), d = state.excluded[k];
        state.excluded.splice(k, 1); renderExcluded();
        queueChange(`Restored ${d.name}.`);
        if (e.detail === 0) focusOrHeading(`#excluded-list [data-unexclude="${k}"]`); // the list is drawn at once, so focus moves at once
        schedule(); return;
      }
      const row = t.closest("[data-select]");
      if (row) {
        state.selected = Number(row.dataset.select);
        document.querySelectorAll("#disease-list tr").forEach((tr, k) => {
          tr.classList.toggle("selected", k === state.selected);
          const pick = tr.querySelector(".row-pick"); if (pick) pick.setAttribute("aria-pressed", String(k === state.selected));
        });
        renderEvidence();
      }
    });
    $("#show-candidates").addEventListener("click", () => { state.showCandidates = !state.showCandidates; applyFold(); syncScrollSoon(); });
    $("#clear-terms").addEventListener("click", () => { state.terms = []; state.excluded = []; renderTerms(); renderExcluded(); schedule(); });
    setupPermalink(); setupExport(); setupLoad();
    document.querySelectorAll('input[name="universe"]').forEach((r) => r.addEventListener("change", () => { if (!state.betaTouched) $("#beta-input").value = fittedBeta(); schedule(); }));
    $("#mode-select").addEventListener("change", () => { if (!state.betaTouched) $("#beta-input").value = fittedBeta(); schedule(); });
    $("#beta-input").addEventListener("input", () => { state.betaTouched = true; updateBetaNote(); schedule(); });
    $("#broad-input").addEventListener("input", () => { setBroadShare($("#broad-input").value); renderTerms(); schedule(); });
    $("#null-select").addEventListener("change", schedule);
    $("#engine-select").addEventListener("change", (e) => { state.useServer = e.target.value === "server"; schedule(); });
    $("#reset-settings").addEventListener("click", () => { applyDefaults(); renderTerms(); schedule(); });
    $("#run-null").addEventListener("click", runNull);
    $("#null-manual").addEventListener("change", (e) => { state.nullManual = e.target.checked; if (state.nullJob && !state.nullBusy) armNull(); });
    $("#copy-json").addEventListener("click", async () => {
      const note = $("#copy-note");
      if (exportBlocked()) return;
      try { await navigator.clipboard.writeText(JSON.stringify(exportDocument(state.result), null, 1)); note.textContent = "Copied the results to the clipboard."; }
      catch (err) { note.textContent = "The browser blocked clipboard access. Use the API or the Python package to export results."; }
    });
  }
  // F13: the opt-in permalink. Nothing is written to the address bar and nothing is made until the button is pressed. The link holds the phenotype list
  // (identifiers and Present or Absent) in the part after "#", which a browser does not send to a server (see the note under the button).
  function setupPermalink() {
    const field = $("#permalink-url"), box = $("#permalink-box");
    $("#make-link").addEventListener("click", () => {
      const np = presentIds().length, na = absentIds().length;
      if (!np) { say("There is no phenotype to put in a link. Add at least one present phenotype first."); return; }
      if (np + na > GE.PERMALINK_MAX) { say(`A link holds at most ${GE.PERMALINK_MAX} phenotypes and the list has ${np + na}. Remove some, or use Download JSON to save the whole result.`); return; }
      field.value = `${location.href.split("#")[0]}#analyze?${GE.permalinkPayload(state.terms)}`;
      box.hidden = false; field.focus(); field.select();
      say(`Link made for ${np + na} ${np + na === 1 ? "phenotype" : "phenotypes"} (${np} present, ${na} absent). It is in the box under the list and selected, so you can copy it; it was not copied for you and the address bar was not changed.`);
    });
    $("#copy-link").addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(field.value); say("Copied the link to the clipboard."); }
      catch (err) { field.focus(); field.select(); say("The browser blocked clipboard access. The link is selected in the box: copy it with Ctrl+C or Command+C."); }
    });
  }
  // Open a link: replace the list by the one it holds. `atFirstLoad` says there is no earlier list worth keeping: a link that cannot be read leaves the list empty
  // (F05: the page no longer puts an example list in its place, so nothing on the screen can be taken for the visitor's own patient).
  function openPermalink(payload, atFirstLoad) {
    const r = GE.readPermalink(state.engine, payload);
    if (!r.ok) {
      say(r.message + (atFirstLoad ? " The list is empty." : " Your list was left as it is."));
      return false;
    }
    state.terms = r.terms.map((t) => ({ id: t.id, name: t.name, status: t.status, input_id: t.input_id || null }));
    state.excluded = [];
    renderTerms(); renderExcluded(); say(r.message);
    if (!atFirstLoad) schedule();
    return true;
  }
  // F20: the files this page makes and reads. A download is a Blob made in this browser and handed to the browser's own save step: nothing is sent anywhere.
  // The JSON file holds exactly the text "Copy results as JSON" copies; the CSV file holds the ranked tables with the provenance block and the research-use-only
  // sentence in lines that begin with #. Both are made from the result on the screen, never from a new analysis.
  const sizeText = (n) => (n < 1000 ? `${n} bytes` : `${(n / 1000).toFixed(n < 100000 ? 1 : 0)} KB`);
  function saveFile(name, mime, text) {
    const blob = new Blob([text], { type: mime }), url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = name; a.rel = "noopener"; a.hidden = true;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000); // a browser that saves late still finds the file
    return blob.size;
  }
  function setupExport() {
    const note = $("#copy-note");
    const download = (ext) => {
      if (!state.result) { note.textContent = "There is no result to download yet. Add a present phenotype first."; return; }
      if (exportBlocked()) return;
      const doc = exportDocument(state.result), name = GE.downloadName(doc, ext);
      const text = ext === "csv" ? (FU ? FU.csvWithKnowledge(GE.resultToCsv(doc), state) : GE.resultToCsv(doc)) : JSON.stringify(doc, null, 1);
      try {
        const size = saveFile(name, ext === "csv" ? "text/csv;charset=utf-8" : "application/json;charset=utf-8", text);
        note.textContent = `Saved ${name} (${sizeText(size)}). It was made in this browser from the result shown; nothing was sent. Your browser may ask where to keep it.`;
      } catch (err) { note.textContent = "The browser blocked the download. Use Copy results as JSON instead."; }
    };
    $("#download-json").addEventListener("click", () => download("json"));
    $("#download-csv").addEventListener("click", () => download("csv"));
  }
  // The settings a saved file asks for, put into the controls of the page (the reader already checked each value). The absent weight is put in only when it is
  // not the fitted one for the chosen mode and sources, so a file made at the fitted setting leaves the field following the fitted value as before.
  function applySavedSettings(s) {
    const notes = [];
    if (s.universe) { const radio = document.querySelector(`input[name="universe"][value="${s.universe}"]`); if (radio) radio.checked = true; }
    if (s.mode) $("#mode-select").value = s.mode;
    if (s.null_samples !== undefined) {
      const sel = $("#null-select"), has = Array.from(sel.options).some((o) => o.value === String(s.null_samples));
      if (has) sel.value = String(s.null_samples); else notes.push(`The saved number of random patients (${s.null_samples}) is not offered in this page, so ${sel.value} stays.`);
    }
    const fitted = fittedBeta();
    if (s.beta !== undefined && Math.abs(s.beta - fitted) > 1e-9) { state.betaTouched = true; $("#beta-input").value = String(s.beta); }
    else { state.betaTouched = false; $("#beta-input").value = fitted; }
    updateBetaNote();
    return notes;
  }
  // Read a saved results file: refuse it with a message (the list stays as it was) or replace the list, the settings and the ruled-out diseases by the file's,
  // compute the ranking again and say whether it matches the saved one. The saved ranking is never shown as if it were current.
  async function loadSaved(text) {
    if (!state.engine) { say("The HPO index is not loaded yet, so the file cannot be read. Try again in a moment. Nothing was loaded."); return; }
    const r = GE.readSavedResult(state.engine, text);
    if (!r.ok) { say(r.message); return; }
    state.terms = r.terms.map((t) => ({ id: t.id, name: t.name, status: t.status, input_id: t.input_id || null }));
    state.excluded = r.excluded.slice();
    const extra = applySavedSettings(r.settings);
    renderTerms(); renderExcluded();
    clearTimeout(state.timer);
    const res = await run({ final: true }); // the saved status is compared with the final one, so no provisional first step
    const cmp = res ? GE.compareRankings(r.saved, res) : null;
    say(r.message + (extra.length ? ` ${extra.join(" ")}` : "") + (cmp && cmp.checked ? ` ${cmp.message}` : ""));
  }
  function setupLoad() {
    const input = $("#load-file");
    $("#load-saved").addEventListener("click", () => input.click());
    input.addEventListener("change", () => {
      const file = input.files && input.files[0];
      if (!file) return;
      if (file.size > GE.SAVED_MAX_BYTES) { say(`The file is larger than ${GE.SAVED_MAX_BYTES / 1000000} MB, far more than a results file from this page. Nothing was loaded.`); input.value = ""; return; }
      const reader = new FileReader();
      reader.onload = () => { input.value = ""; loadSaved(String(reader.result)); }; // clearing the field lets the same file be chosen again
      reader.onerror = () => { input.value = ""; say("The file could not be read. Nothing was loaded."); };
      reader.readAsText(file);
    });
  }
  function applyDefaults() {
    const s = state.engine.settings({});
    const radio = document.querySelector(`input[name="universe"][value="${s.universe}"]`); if (radio) radio.checked = true;
    $("#mode-select").value = s.mode; $("#beta-input").value = s.beta; $("#null-select").value = String(s.null_samples);
    state.betaTouched = false;
    updateBetaNote();
    // F14: the share above which a term is flagged starts at exp(-eig_min_ic) of the loaded calibration, computed from the index at run time.
    const share = GE.broadThreshold(state.engine);
    state.broadShare = share; $("#broad-input").value = String(Math.round(share * 1000) / 10);
    state.broadNote = `Default ${pct1(share)}: the share at which a term’s information content falls to ${s.eig_min_ic} nat, the least the engine asks of a phenotype it suggests next. ` +
      "A term above the share is flagged as uninformative, never blocked.";
    $("#broad-note").textContent = state.broadNote;
  }
  // F14: a value of the absent weight outside the range the field offers is still used as typed; say so.
  function updateBetaNote() {
    const el = $("#beta-note"), inp = $("#beta-input"); if (!el) return;
    const v = inp.value === "" ? null : Number(inp.value), lo = Number(inp.min), hi = Number(inp.max);
    el.textContent = v !== null && Number.isFinite(v) && (v > hi || v < lo) ? `${inp.value} is outside the range this field offers (${lo} to ${hi}). The analysis uses the value as entered.` : "";
  }
  // F14: the warning share, typed as a percentage from 1 to 100.
  function setBroadShare(raw) {
    const v = Number(raw), note = $("#broad-note");
    if (raw !== "" && Number.isFinite(v) && v >= 1 && v <= 100) { state.broadShare = v / 100; note.textContent = state.broadNote; return true; }
    note.textContent = `Enter a number from 1 to 100. The warning share stays at ${pct1(state.broadShare)}.`;
    return false;
  }
  function loadExample(key, quiet) {
    const ex = EXAMPLES.find((x) => x.key === key); if (!ex || !state.engine) return;
    state.terms = []; state.excluded = [];
    ex.present.forEach((id) => addTermQuiet(id, "present")); ex.absent.forEach((id) => addTermQuiet(id, "absent"));
    renderTerms(); renderExcluded(); if (!quiet) schedule();
    if (FU && !quiet) FU.exampleLoaded(ex); // F05: say that the list is an example, not a patient
  }
  function addTermQuiet(id, status) {
    const [i] = state.engine.resolve(id); if (i === null) return;
    state.terms.push({ id: state.engine.kb.termIds[i], name: state.engine.kb.names[i], status });
  }
  // F22: the page asks for "health" only when the host opted in with <meta name="genoarch-server" content="detect"> (see FU.serverDetectionOn and docs/DEPLOY.md).
  // Without the tag a static host is never asked for a file it does not have. The old guess by host name is gone: a container host can share a name ending with a static host's.
  async function detectServer() {
    if (!FU || !FU.serverDetectionOn(document, location)) return;
    try {
      const r = await fetch("health", { headers: { Accept: "application/json" } });
      const j = r.ok ? await r.json() : null;
      if (j && j.status === "ok") { state.serverHealth = j; $("#engine-switch").hidden = false; }
    } catch (e) { /* static hosting: no API */ }
  }

  // ------------------------------------------------------------------ method page
  // Figures with the case's own paper withheld (strict leave-publication-out, experiment E0b; see docs/EVALUATION.md). They are not in
  // data/method_card.json, so they are plain text here: default configuration, 6,726 test cases, 95% cluster-bootstrap intervals.
  const LPO = {
    gene_top1: "0.305 (0.244-0.360)", gene_top3: "0.392 (0.326-0.453)", gene_top10: "0.489 (0.424-0.549)", gene_mrr: "0.367 (0.307-0.423)",
    disease_top1: "0.232 (0.175-0.284)", disease_top10: "0.393 (0.324-0.453)", disease_mrr: "0.289 (0.228-0.344)",
    ece_15: "0.090 (0.065-0.126)", auroc: "0.824 (0.783-0.859)", coverage: "0.249 (0.206-0.294)", accuracy_answered: "0.570 (0.454-0.656)", mean_confidence: "0.318",
  };
  // The strict open-world abstain rate on the repository's 200-case subsample (Wilson 95% interval 0.241 to 0.367; E0b, docs/EVALUATION.md). It is kept outside LPO
  // because LPO holds the 6,726-case figures that the method card carries; a test ties this value to docs/EVALUATION.md and, where the file is present, to E0b_results.tsv.
  const LPO_OPEN_WORLD = { abstain_rate: 0.300, ci95: [0.241, 0.367] };
  // The one sentence beside the confidence values (F33). Its figures come from LPO above, so they have a single source in this file.
  const STRICT_VARIANT = "strict-leave-publication-out"; // the optional data/calibration_strict.json carries this marker in its "variant" field
  const firstNumber = (s) => String(s).split(" ")[0];
  function confidenceNote(strict) {
    return strict ? `Confidence uses a temperature refit with the case’s own paper removed from the index (<a href="#method">Method</a>).` :
      `Confidence was fitted on the full index, with the case’s own paper in it, and runs too high without that paper: top-1 accuracy was ${firstNumber(LPO.disease_top1)} (disease) and ${firstNumber(LPO.gene_top1)} (gene) with the paper withheld, against a mean top-1 confidence of ${LPO.mean_confidence} (<a href="#method">Method</a>).`;
  }
  function renderMethod() {
    const m = state.method, box = $("#method-body");
    if (!m) { box.innerHTML = state.engine ? `<p class="status">The method card is not available in this build.</p>` : `<p class="status">Loading the method card…</p>`; return; }
    if (box.dataset.done) return;
    const md = m.method, pm = m.parameters, data = m.data, ev = m.evaluation || {};
    const dc = ev.default_config || {};
    const defs = [["Information content", md.information_content], ["Similarity", md.similarity],
      ["Blended mode (default)", md.modes.blended], ["Asymmetric mode", md.modes.asymmetric], ["Symmetric mode", md.modes.symmetric],
      ["Absent phenotypes", md.absent_terms], ["Disease probability", md.posterior], ["Gene probability", md.gene_posterior],
      ["Uncertainty", md.uncertainty], ["Open-world test", md.open_world], ["Next phenotypes", md.next_phenotypes], ["Gene hypotheses", md.hypotheses]];
    const fitted = Object.entries(pm.fitted || {}).flatMap(([mode, us]) => Object.entries(us).map(([u, p]) =>
      `<tr><td>${esc(mode)}</td><td>${esc(u)}</td><td class="num">${num(p.T, 4)}</td><td class="num">${num(p.beta, 2)}</td><td class="num">${num(p.w, 2)}</td></tr>`)).join("");
    // Third column: figures with the case's own source paper withheld (internal re-evaluation of 2026-12-23, see docs/EVALUATION.md).
    // First column: the value of the method card with its 95% interval from the same E0b file as the third column (UX03-04; web/data/strict_evaluation.json,
    // block with_own_paper, written by scripts/build_strict_evaluation.py). A row the E0b file does not measure (negative log-likelihood, expected calibration error
    // before temperature scaling, and the gene row that firstuse.js adds) is called without a key and prints NOT_IN_E0B in place of a number (FIX04 item 3).
    const own = ((m.strict_leave_publication_out || {}).with_own_paper || {}).default_config || {};
    const NOT_IN_E0B = "not measured in E0b";
    const metric = (label, v, fmt, strict, key) => {
      const iv = key && own[key] && Array.isArray(own[key].ci95) ? own[key].ci95 : null;
      const first = !key ? NOT_IN_E0B : v == null ? "n/a" : iv ? `${fmt(v)} (${fmt(iv[0])}-${fmt(iv[1])})` : fmt(v);
      return `<tr><td>${label}</td><td class="num">${first}</td><td class="num">${strict || "not measured"}</td></tr>`;
    };
    const f3 = (v) => Number(v).toFixed(3);
    const ow = ev.open_world || {}, sim = (ev.next_phenotype_simulation || {});
    const rel = (ev.reliability_10 || []).filter((b) => b.n > 0);
    const relSVG = rel.length ? reliabilitySVG(rel) : "";
    const allCfg = Object.entries(ev.all_configs || {}).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="num">${f3(v.gene_top1)}</td><td class="num">${f3(v.gene_top10)}</td><td class="num">${f3(v.disease_top1)}</td><td class="num">${f3(v.disease_top10)}</td><td class="num">${f3(v.ece_15)}</td></tr>`).join("");
    box.innerHTML = `<p class="ruo-strong">${esc(m.research_use_only)}</p>
      <p>${esc(m.intended_use)}</p>
      <h2>Not intended for</h2><ul>${m.not_intended_for.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <h2>Inputs</h2><p>${esc(m.inputs)}</p>
      <h2>Definitions</h2><dl class="defs">${defs.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
      <h2>Fitted parameters</h2>
      <p>Default: ${esc(pm.default_mode)} mode, ${esc(pm.default_universe)} disease sources. Fitted on ${esc((pm.fitted_on || {}).dataset || "n/a")}, ${nf((pm.fitted_on || {}).n_cases || 0)} cases from ${nf((pm.fitted_on || {}).n_diseases || 0)} diseases (${esc((pm.fitted_on || {}).split_rule || "")}).</p>
      <div class="table-scroll"><table class="metrics"><thead><tr><th>Mode</th><th>Sources</th><th class="num">T</th><th class="num">Absent weight</th><th class="num">w</th></tr></thead><tbody>${fitted}</tbody></table></div>
      <p class="meta">Constants: ${Object.entries(pm.constants || {}).map(([k, v]) => `${esc(k)} ${esc(v)}`).join(", ")}.</p>
      <h2>Evaluation</h2>
      <p class="ruo-strong"><strong>Correction (December 2026).</strong> The first column below was measured with the case’s own paper in the index (inflated by source-publication overlap): for 5,346 of the 6,726 test cases (79.5%) that paper is cited by the annotation rows of the case’s own disease, so the index already held evidence from the very paper that reports the case. The second column withholds it (strict leave-publication-out); use it when quoting accuracy. The second column comes from an internal re-evaluation run on 23 December 2026 that has not been peer reviewed, and the files behind it are not in this repository. Neither column is a measurement on undiagnosed patients.</p>
      <p>Test slice of Phenopacket Store with no disease shared with the calibration slice: ${nf(ev.n_cases || 0)} cases, ${nf(ev.n_diseases || 0)} diseases. The split is by disease, not by paper or date, so the index still holds the annotations of every test disease. Default configuration. These are solved phenopacket cases used as a retrospective proxy for undiagnosed cases; no open cohort of truly undiagnosed patients is available to us, so the figures below describe solved, published cases. Log: <code>${esc(ev.log || "")}</code>.</p>
      <div class="table-scroll"><table class="metrics"><thead><tr><th>Metric</th><th class="num">Case’s own paper in the index</th><th class="num">Case’s own paper withheld</th></tr></thead><tbody>
        ${metric("Gene top-1 accuracy", dc.gene_top1, f3, LPO.gene_top1, "gene_top1")}${metric("Gene top-3 accuracy", dc.gene_top3, f3, LPO.gene_top3, "gene_top3")}${metric("Gene top-10 accuracy", dc.gene_top10, f3, LPO.gene_top10, "gene_top10")}${metric("Gene mean reciprocal rank", dc.gene_mrr, f3, LPO.gene_mrr, "gene_mrr")}
        ${metric("Disease top-1 accuracy", dc.disease_top1, f3, LPO.disease_top1, "disease_top1")}${metric("Disease top-10 accuracy", dc.disease_top10, f3, LPO.disease_top10, "disease_top10")}${metric("Disease mean reciprocal rank", dc.disease_mrr, f3, LPO.disease_mrr, "disease_mrr")}
        ${metric("Negative log-likelihood of the true disease", dc.nll, f3)}${metric("Disease expected calibration error, 15 bins", dc.ece_15, f3, LPO.ece_15, "ece_15")}${metric("Expected calibration error before temperature scaling", dc.ece_15_T1, f3)}
        ${metric("AUROC of confidence for a correct top-1", dc.auroc_conf_vs_correct, f3, LPO.auroc, "auroc_conf_vs_correct")}${metric("Share of cases with confidence at least 0.5", dc["coverage_conf_ge_0.5"], f3, LPO.coverage, "coverage_conf_ge_0.5")}${metric("Top-1 accuracy within that share", dc["accuracy_conf_ge_0.5"], f3, LPO.accuracy_answered, "accuracy_conf_ge_0.5")}
      </tbody></table></div>
      <p>Strict leave-publication-out removes the case’s paper (its PMID) from the annotation rows of the case’s disease, drops rows that cite no other PMID, removes a disease left with no annotation from the index (its cases count as misses) and re-pools the rest by the repository’s rule. Second-column intervals are 95% cluster-bootstrap intervals over the 537 test diseases. For papers published in 2020 or later, strict disease top-1 is 0.14 (0.08-0.21) and gene top-1 is 0.18 (0.12-0.25). At the reported temperature (T 0.1736) the strict confidence values are over-confident: mean top-1 confidence 0.318 against disease top-1 accuracy 0.232 (a refit under the same removal gives T 0.2478). The lower calibration error in the second column (0.090 against 0.119) is not a sign of better calibration: it is an average gap over bins, and the same column shows confidence above accuracy. The second column comes from experiment E0b, an internal re-evaluation of 23 December 2026 that has not been peer reviewed. Method, all tables and sources: <a href="https://github.com/ilkimaydar/genoarch/blob/main/docs/EVALUATION.md">docs/EVALUATION.md</a>.</p>
      <h3>What was not tested</h3>
      <p>The strict figures can still be optimistic for cases that are not yet published.</p>
      <ul>
        <li>Citations that cannot be traced to a paper: after strict removal, 18.7% of the remaining disease-term pairs of surviving diseases carry no PMID; if any of that evidence comes from the case’s own paper, it is still in the index. Retained rows that cite several PMIDs may also pool the paper’s patients in their frequencies.</li>
        <li>One patient reported in several papers cannot be detected from PMIDs.</li>
        <li>Gene-disease links stay in the index, so the gene figures say nothing about newly discovered genes.</li>
        <li>The split is by disease, not by paper or date, and the blend weight and temperature were chosen with the case’s own paper in the index.</li>
        <li>The comparison within the 57 diseases that have both overlapping and non-overlapping cases cannot exclude a residual advantage of up to about 0.14.</li>
        <li>The cases without a resolved citation to their paper (disease top-1 0.138, gene top-1 0.262) are not a random sample: one disease, Glass syndrome, supplies 157 of the 1,380.</li>
        <li>The publication dates behind the 2020-or-later figures were looked up in Europe PMC and not cross-checked against a second source.</li>
        <li>No case that is not yet published was used: Phenopacket Store holds solved, published cases.</li>
      </ul>
      ${relSVG}
      <h3>All configurations (case’s own paper in the index)</h3>
      <div class="table-scroll"><table class="metrics"><thead><tr><th>Mode and sources</th><th class="num">Gene top-1</th><th class="num">Gene top-10</th><th class="num">Disease top-1</th><th class="num">Disease top-10</th><th class="num">ECE</th></tr></thead><tbody>${allCfg}</tbody></table></div>
      <h3>Open-world test</h3>
      <p>Case’s own paper in the index: on ${nf(ow.n_cases || 0)} test cases with ${nf(ow.null_samples || 0)} random patients each (alpha ${esc(ow.alpha)}), the test abstained on ${pct(ow.abstain_rate_in_kb)} of cases whose disease is in the index, ${pct(ow.abstain_rate_gene_removed)} after removing every disease of the causal gene, and ${pct(ow.abstain_rate_random_patient)} of random phenotype sets. With the case’s own paper withheld, it abstained on 30.0% of the same 200 cases (Wilson 95% interval 24.1% to 36.7%; 27.9% of the 43 whose disease left the index). The test asks whether a phenotype set resembles any disease more than random sets do, not whether the right disease is present, so it does not register the loss of accuracy.</p>
      <h3>Terms that would most change the ranking</h3>
      <p>Case’s own paper in the index (not repeated with it withheld): simulation starting from half of each patient’s terms (${nf((sim.eig_top1 || {}).n || 0)} cases): the top suggestion could be answered from the full record in ${nf(((sim.eig_top1 || {}).answer_present || 0) + ((sim.eig_top1 || {}).answer_absent || 0))} cases and improved the rank of the true disease in ${pct((sim.eig_top1 || {}).fraction_rank_improved_when_answered)} of those; a random candidate could be answered in ${nf(((sim.random_candidate || {}).answer_present || 0) + ((sim.random_candidate || {}).answer_absent || 0))} cases.</p>
      <h2>Data</h2>
      <p>HPO ontology release ${esc(data.hpo_ontology_version)}, annotation release ${esc(data.hpo_annotation_version)}: ${nf(data.counts.terms)} phenotype terms, ${nf(data.counts.diseases)} diseases, ${nf(data.counts.genes)} genes, ${nf(data.counts.annotations || 0)} annotations. ${esc(data.evaluation_dataset)}</p>
      <ul>${Object.entries(data.inputs || {}).map(([k, v]) => `<li><a href="${esc(v.url)}">${esc(k)}</a>, sha256 <code>${esc(v.sha256)}</code></li>`).join("")}</ul>
      <h2>Limitations</h2><ul>${m.limitations.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <h2>License</h2><p>${esc(m.license)}</p>
      <h2>AI-use disclosure</h2><p>${esc(m.ai_use_disclosure)}</p>`;
    if (FU) FU.afterMethod(box, state);
    box.dataset.done = "1"; syncScrollSoon();
  }
  function reliabilitySVG(bins) {
    const W = 360, H = 260, L = 44, B = 36, T = 12, R = 12, pw = W - L - R, ph = H - T - B;
    const x = (v) => L + v * pw, y = (v) => T + (1 - v) * ph;
    const ticks = [0, 0.25, 0.5, 0.75, 1];
    const grid = ticks.map((t) => `<line class="gl" x1="${x(0)}" y1="${y(t)}" x2="${x(1)}" y2="${y(t)}"/><text x="${L - 6}" y="${y(t) + 4}" text-anchor="end">${t}</text><text x="${x(t)}" y="${H - B + 16}" text-anchor="middle">${t}</text>`).join("");
    const pts = bins.map((b) => [x(b.mean_conf), y(b.accuracy), Number(b.n)]);
    return `<figure class="reliability"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Reliability diagram of top-1 disease confidence on the test slice, with the case’s own paper in the index">
      ${grid}<line class="axis" x1="${x(0)}" y1="${y(0)}" x2="${x(0)}" y2="${y(1)}"/><line class="axis" x1="${x(0)}" y1="${y(0)}" x2="${x(1)}" y2="${y(0)}"/>
      <line class="diag" x1="${x(0)}" y1="${y(0)}" x2="${x(1)}" y2="${y(1)}"/>
      <polyline class="ln" points="${pts.map((p) => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ")}"/>
      ${pts.map((p) => `<circle class="pt" cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="${(2.5 + Math.sqrt(p[2]) / 12).toFixed(1)}"><title>${p[2]} cases</title></circle>`).join("")}
      <text x="${L + pw / 2}" y="${H - 4}" text-anchor="middle">mean confidence in bin</text>
      <text x="12" y="${T + ph / 2}" text-anchor="middle" transform="rotate(-90 12 ${T + ph / 2})">observed accuracy</text></svg>
      <figcaption class="meta">Reliability of the top-1 disease confidence with the case’s own paper in the index (10 bins; dot area grows with the number of cases; dashed line is perfect calibration; dots above it mean the observed accuracy exceeds the confidence). With that paper withheld the sign reverses: mean confidence 0.318 against accuracy 0.232.</figcaption></figure>`;
  }

  // ------------------------------------------------------------------ literature page
  // Records are read from data/literature.json (or the copy embedded in the single-file build) the first time the page is opened.
  // Filter and sort state lives in this object only: the hash never carries it. Pure helpers (filter, sort, links) are in literature.js.
  const lit = { opened: false, entries: [], meta: {}, q: "", topic: "", role: "", free: false, sort: { key: "year", dir: "desc" }, shown: [], page: 0, sig: "" };
  const SORT_DEFAULT_DIR = { year: "desc", author: "asc", topic: "asc" };
  const SORT_WORDS = { year: { asc: "year, oldest first", desc: "year, newest first" }, author: { asc: "first author, A to Z", desc: "first author, Z to A" },
    topic: { asc: "topic, A to Z", desc: "topic, Z to A" } };

  function litNoRecords() {
    $("#lit-body").hidden = true;
    const s = $("#lit-status"); s.textContent = "No records are loaded."; s.hidden = false;
  }
  async function openLiterature() {
    if (lit.opened) return;
    lit.opened = true;
    let doc = null;
    try { doc = GL ? await loadJSON("ga-literature", "data/literature.json") : null; } catch (e) { doc = null; }
    const entries = doc && Array.isArray(doc.entries) ? doc.entries.filter((e) => e && typeof e === "object") : [];
    if (!entries.length) { litNoRecords(); return; }
    lit.entries = entries; lit.meta = doc.meta || {};
    $("#lit-status").hidden = true;
    $("#lit-body").hidden = false;
    $("#lit-second-pass").hidden = lit.meta.second_pass !== true;
    const checked = GL.checkedDate({ verified_utc: lit.meta.last_checked_utc });
    $("#lit-data-line").textContent = `${nf(entries.length)} record${entries.length === 1 ? "" : "s"}.` + (checked ? ` Last checked ${checked}.` : "");
    const count = (k, v) => entries.filter((e) => e[k] === v).length;
    $("#lit-topic").innerHTML = `<option value="">All topics (${entries.length})</option>` +
      GL.TOPICS.map((t) => `<option value="${esc(t)}">${esc(GL.TOPIC_LABELS[t])} (${count("topic", t)})</option>`).join("");
    $("#lit-role").innerHTML = `<option value="">All roles (${entries.length})</option>` +
      GL.ROLES.map((r) => `<option value="${esc(r)}">${esc(r)} (${count("role", r)})</option>`).join("");
    renderLiterature();
  }

  function litLink(rec, l) {
    // Plain anchors, same tab; the URL comes from GL.linkUrl and is escaped for the attribute.
    return `<a href="${esc(l.url)}" rel="noopener noreferrer" referrerpolicy="no-referrer" aria-label="${esc(l.label)}: ${esc(rec.title)}">${esc(l.label)}</a>`;
  }
  function litRow(e) {
    const tu = GL.titleUrl(e);
    const authors = String(e.authors || "");
    const title = tu ? `<a href="${esc(tu)}" rel="noopener noreferrer" referrerpolicy="no-referrer">${esc(e.title)}</a>` : esc(e.title);
    const erratum = String(e.flags || "").split(";").includes("ERRATUM") ? " Erratum notice linked." : "";
    const vol = GL.volumeText(e);
    return `<tr>
      <td class="lit-year">${esc(e.year)}</td>
      <td class="lit-ref"><span class="lit-au">${esc(authors)}${/[.?!]$/.test(authors) ? "" : "."}</span> ${title}<span class="sub-line">${esc(e.note)}${erratum}</span></td>
      <td class="lit-venue">${esc(e.venue)}${vol ? `<span class="sub-line">${esc(vol)}</span>` : ""}</td>
      <td>${esc(GL.topicLabel(e.topic))}<span class="sub-line">${esc(e.role)}</span></td>
      <td class="lit-access">${esc(GL.ACCESS_LABELS[e.access] || e.access)}</td>
      <td class="lit-links">${GL.recordLinks(e).map((l) => litLink(e, l)).join(" ")}</td>
      <td class="id">${esc(GL.checkedDate(e))}</td></tr>`;
  }
  function renderLiterature() {
    const f = { q: lit.q, topic: lit.topic, role: lit.role, free: lit.free };
    lit.shown = GL.sortRecords(GL.filterRecords(lit.entries, f), lit.sort.key, lit.sort.dir);
    // F30: one page of the table at a time; a new filter or sort goes back to the first page
    const A = window.GenoarchA11y, sig = JSON.stringify([f, lit.sort]);
    if (sig !== lit.sig) { lit.sig = sig; lit.page = 0; }
    const info = A ? A.pageInfo(lit.shown.length, lit.page, A.LIT_PAGE_SIZE) : null;
    if (info) lit.page = info.page;
    $("#lit-rows").innerHTML = (info ? lit.shown.slice(info.from ? info.from - 1 : 0, info.to) : lit.shown).map(litRow).join("") ||
      `<tr><td colspan="7" class="empty-row">No record matches these filters.</td></tr>`;
    $("#lit-count").textContent = info ? A.countText(info, lit.entries.length) : `Showing ${nf(lit.shown.length)} of ${nf(lit.entries.length)}`;
    if (info) A.renderPagers(document, info);
    $("#lit-caption").textContent = `Literature records, sorted by ${SORT_WORDS[lit.sort.key][lit.sort.dir]}.`;
    document.querySelectorAll("#lit-table th button[data-sort]").forEach((b) => {
      const on = b.dataset.sort === lit.sort.key;
      b.closest("th").setAttribute("aria-sort", on ? (lit.sort.dir === "asc" ? "ascending" : "descending") : "none");
      b.classList.toggle("is-sorted", on);
    });
  }
  function setupLiterature() {
    $("#lit-q").addEventListener("input", (e) => { lit.q = e.target.value; renderLiterature(); });
    $("#lit-topic").addEventListener("change", (e) => { lit.topic = e.target.value; renderLiterature(); });
    $("#lit-role").addEventListener("change", (e) => { lit.role = e.target.value; renderLiterature(); });
    $("#lit-free").addEventListener("change", (e) => { lit.free = e.target.checked; renderLiterature(); });
    $("#lit-reset").addEventListener("click", () => {
      lit.q = ""; lit.topic = ""; lit.role = ""; lit.free = false; lit.sort = { key: "year", dir: "desc" };
      $("#lit-q").value = ""; $("#lit-topic").value = ""; $("#lit-role").value = ""; $("#lit-free").checked = false;
      renderLiterature();
    });
    $("#lit-table thead").addEventListener("click", (e) => {
      const b = e.target.closest("button[data-sort]"); if (!b) return;
      const key = b.dataset.sort;
      lit.sort = { key, dir: lit.sort.key === key ? (lit.sort.dir === "asc" ? "desc" : "asc") : SORT_DEFAULT_DIR[key] };
      renderLiterature(); // the header buttons stay in place, so keyboard focus is kept
    });
    const copy = async (text, label) => {
      const note = $("#lit-copy-note");
      try { await navigator.clipboard.writeText(text); note.textContent = `Copied ${lit.shown.length} record${lit.shown.length === 1 ? "" : "s"} as ${label} to the clipboard.`; }
      catch (err) { note.textContent = "The browser blocked clipboard access."; }
    };
    document.addEventListener("click", (e) => { // F30: the pager buttons (an aria-disabled one stays focusable and does nothing)
      const b = e.target.closest ? e.target.closest("[data-lit-page]") : null;
      if (b && b.getAttribute("aria-disabled") !== "true") { lit.page = Number(b.dataset.litPage); renderLiterature(); }
    });
    $("#lit-copy-csv").addEventListener("click", () => copy(GL.toCSV(lit.shown), "CSV"));
    $("#lit-copy-ris").addEventListener("click", () => copy(GL.toRIS(lit.shown), "RIS"));
  }

  // ------------------------------------------------------------------ boot
  async function boot() {
    route();
    window.addEventListener("hashchange", () => {
      const [name, payload] = splitHash();
      if (name === "analyze" && payload !== null && state.engine) openPermalink(payload, false); // a link pasted into the address bar of the open page
      if (!route()) return;
      window.scrollTo(0, 0); syncScrollSoon();
      const m = $("#main"); if (m) m.focus({ preventScroll: true }); // move keyboard and screen-reader position into the new view
    });
    // F23: the skip link focuses #main and leaves the address alone, so the current view and its title stay (WCAG 2.4.1).
    const skip = document.querySelector(".skip");
    if (skip) skip.addEventListener("click", (e) => { const m = $("#main"); if (!m) return; e.preventDefault(); m.focus(); });
    window.addEventListener("resize", syncScrollSoon);
    const results = $("#results");
    if (results && !$("#result-announce")) { // polite live region outside the hidden results block; announces the top line after each analysis
      const a = document.createElement("p"); a.id = "result-announce"; a.className = "sr-only"; a.setAttribute("role", "status"); a.setAttribute("aria-live", "polite");
      results.parentNode.insertBefore(a, results);
    }
    setupSearch(); setupControls();
    if (GL) setupLiterature();
    if (GP) GP.setupSmallScreen({ win: window }); // F32: the Jump to results bar and the foldable phenotype list on small screens
    const A11Y = window.GenoarchA11y;
    const start = async () => {
    state.loadSeq = (state.loadSeq || 0) + 1; state.loadFailed = false;
    const support = A11Y ? A11Y.detectSupport(window) : null; // F34: say what the browser lacks before trying to load anything
    if (support && !support.ok) { const m = A11Y.unsupportedMessage(support); setStatus(m, true); $("#data-line").textContent = m; A11Y.showFailure(document, { kind: "unsupported" }); return; }
    try {
      const [bytes, cal, mc, build] = await Promise.all([loadIndex(), loadCalibration(), loadJSON("ga-method", "data/method_card.json"), loadBuild()]);
      state.calibration = cal; state.method = mc; state.build = build;
      setStatus("Preparing the analysis engine…");
      state.backend = await openBackend(bytes, state.calibration); // F31: the engine is built in a worker when the browser has one
      state.engine = state.backend.engine;
      const meta = state.engine.kb.meta, counts = meta.counts || {}, ann = (meta.annotation_header || {}).version;
      const fo = state.calibration.fitted_on || {}, strict = state.calibration.variant === STRICT_VARIANT;
      $("#data-line").innerHTML = `HPO release ${mono(meta.ontology_version)}, annotations ${mono(ann)}: ${nf(counts.terms)} phenotype terms, ${nf(counts.diseases)} diseases and ${nf(counts.genes)} genes.` +
        (strict ? ` Confidence temperature refit with the case’s own paper removed from the index (strict variant; <a href="#method">evaluation and limits</a>).` :
          fo.n_cases ? ` Confidence temperature fitted on ${nf(fo.n_cases)} Phenopacket Store cases (<a href="#method">evaluation and limits</a>).` : "");
      $("#confidence-note").innerHTML = confidenceNote(strict);
      $("#footer-versions").textContent = `Genoarch engine ${GE.ENGINE_VERSION}, HPO ${meta.ontology_version}, annotations ${ann}, build ${state.build.short}`;
      applyDefaults();
      const [hashRoute, payload] = splitHash(); // F13: a permalink in the address opens its own list; any other address opens an empty list (F05: examples are buttons)
      if (hashRoute === "analyze" && payload !== null) openPermalink(payload, true);
      if (FU) FU.start({ state, examples: EXAMPLES, strict: LPO, notice: HPO_NOTICE });
      await run();
      if (!$("#method-body").dataset.done && !$('[data-view="method"]').hidden) renderMethod();
      detectServer();
      if (A11Y) A11Y.clearFailure(document);
    } catch (e) {
      state.loadFailed = true;
      setStatus(e.message || String(e), true);
      $("#data-line").textContent = e.message || String(e);
      if (A11Y) A11Y.showFailure(document, { kind: "load" });
    }
    };
    if (A11Y) A11Y.onRetry(() => { state.retrying = true; setStatus("Loading the HPO index…"); return start(); });
    await start();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
