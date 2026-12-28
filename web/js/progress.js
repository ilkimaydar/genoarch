/* Genoarch page helpers for loading, background analysis and small screens (UX01 F31, F32, F36).
 *
 * A classic script that defines window.GenoarchProgress (module.exports under Node, for the tests). It is named for its first job, the download
 * progress of the HPO index; it also holds the page's side of the analysis worker (js/worker.js) and the two small-screen helpers, so that js/app.js
 * needs only short hook lines. Sections:
 *   1  download progress          readBody, progressText
 *   2  background analysis        openBackend (worker, or the main thread when no worker can be used), lightEngine
 *   3  focus kept across a redraw keepPlace
 *   4  build identifier           readBuild (a build-time file; "unknown" when it is not there)
 *   5  small screens              setupSmallScreen (Jump to results, collapsible phenotype list)
 * The only request this file makes is the same-origin read of data/build-info.json. No storage, no cookies, no third-party host.
 * If this file does not load (the single-file build until scripts/build_static.py inlines it), js/app.js keeps working on the main thread.
 */
(function (root) {
  "use strict";
  const IDLE_MS = 700; // how long the page waits after the last change before it starts the abstention test by itself
  const SMALL_PX = 600; // the narrow layout is any width below this many CSS pixels

  // ------------------------------------------------------------------ 1  download progress
  const mb = (n) => (n / 1e6).toFixed(1);
  // The sentence for the progress line. total is 0 when the size is not known.
  function progressText(loaded, total) {
    if (total > 0) return `Downloading the HPO index: ${mb(Math.min(loaded, total))} of ${mb(total)} MB (${Math.min(100, Math.floor((loaded / total) * 100))}%).`;
    return `Downloading the HPO index: ${mb(loaded)} MB so far.`;
  }
  // The byte count the server announced, or 0 when it is not usable: no Content-Length, or a Content-Encoding (the bytes read are then not the bytes counted).
  function expectedBytes(res) {
    const h = res && res.headers && typeof res.headers.get === "function" ? res.headers : null;
    if (!h) return 0;
    const n = Number(h.get("Content-Length")), enc = h.get("Content-Encoding");
    return Number.isFinite(n) && n > 0 && (!enc || enc.toLowerCase() === "identity") ? n : 0;
  }
  // Read the body of a response, reporting progress: a <progress> element and a line of text that change with every chunk (not announced), and
  // hooks.say(text) at the start and at every quarter of the download (or every half megabyte when the size is unknown), for a live region.
  // Returns a Uint8Array, or the ArrayBuffer of a response that cannot be read in pieces. Throws what the response throws.
  async function readBody(res, hooks) {
    hooks = hooks || {};
    const doc = hooks.doc || (typeof document !== "undefined" ? document : null);
    const el = (id) => (doc ? doc.getElementById(id) : null), box = el("load-progress-box"), bar = el("load-progress"), label = el("load-progress-text");
    const total = expectedBytes(res);
    let lastStep = -1;
    const show = (loaded) => {
      const text = progressText(loaded, total);
      if (box) box.hidden = false;
      if (bar) { if (total > 0) { bar.max = 100; bar.value = Math.min(100, Math.floor((loaded / total) * 100)); } else bar.removeAttribute("value"); }
      if (label) label.textContent = text;
      const step = total > 0 ? Math.min(4, Math.floor((loaded / total) * 4)) : Math.floor(loaded / 500000);
      if (step > lastStep) { lastStep = step; if (hooks.say) hooks.say(text); }
    };
    try {
      show(0);
      if (!res.body || typeof res.body.getReader !== "function") { const buf = await res.arrayBuffer(); show(buf.byteLength); return buf; }
      const reader = res.body.getReader(), chunks = [];
      let loaded = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        chunks.push(value); loaded += value.byteLength; show(loaded);
      }
      const out = new Uint8Array(loaded);
      let at = 0;
      for (const c of chunks) { out.set(c, at); at += c.byteLength; }
      return out;
    } finally { if (box) box.hidden = true; }
  }

  // ------------------------------------------------------------------ 2  background analysis
  const PROTOCOL = 1; // must equal PROTOCOL in worker.js
  // The message the page shows when the index bytes cannot be turned into an index; the same words js/app.js uses for a body that cannot be read.
  const INDEX_UNREADABLE = (detail) => { // F34 wording (one plain sentence that points to Retry); the technical detail goes to the console only
    if (typeof console !== "undefined") console.warn("Genoarch: the index could not be decoded:", detail);
    return "The HPO index could not be read, so the file may be incomplete or damaged. Press Retry; if this message stays, the site files are incomplete.";
  };

  // The engine the page keeps on its own thread when the analysis runs in the worker: an Engine whose index holds only what typing, pasting, links and
  // saved files need (resolve, search, exactTerms, settings and the page helpers of engine.js work on it). It cannot analyze.
  function lightEngine(GE, light, calibration) {
    const e = Object.create(GE.Engine.prototype);
    e.kb = { meta: light.meta || {}, nT: light.nT, nD: light.nD, termIds: light.termIds, names: light.names, synonyms: light.synonyms, cnt: light.cnt, ic: light.ic,
      termIndex: new Map(light.termIds.map((t, i) => [t, i])), altMap: new Map(light.alt), otherTerms: new Map(light.other),
      diseaseIds: light.diseaseIds, diseaseNames: light.diseaseNames, diseaseIndex: new Map(light.diseaseIds.map((d, i) => [d, i])) };
    e.calibration = calibration || {}; e.version = GE.ENGINE_VERSION; e._universes = new Map(); e._search = null;
    e.analyze = () => { throw new Error("This engine holds the search tables only; the analysis runs in the background worker (backend.analyze)."); };
    return e;
  }

  // One request at a time goes to the worker. A request that arrives while another is running waits in a single slot, and a newer one takes the slot
  // (the older one is rejected with .superseded = true), so a burst of edits costs one analysis of the last list and not one per edit. A running
  // analysis cannot be interrupted; the page drops its result when it arrives.
  function workerBackend(w, light, o) {
    const engine = lightEngine(o.GE, light, o.calibration);
    let nextId = 0, inflight = null, queued = null, dead = null;
    const pump = () => {
      if (inflight || !queued || dead) return;
      inflight = queued; queued = null;
      w.postMessage({ type: "analyze", id: inflight.id, present: inflight.present, absent: inflight.absent, opts: inflight.opts });
    };
    w.onmessage = (ev) => {
      const m = (ev && ev.data) || {};
      if (!inflight || m.id !== inflight.id) return;
      const job = inflight; inflight = null;
      if (m.type === "result") job.resolve(m.result);
      else if (m.type === "error") job.reject(Object.assign(new Error(m.message), { workerErrorName: m.name }));
      pump();
    };
    w.onerror = () => {
      dead = new Error("The background analysis stopped unexpectedly. Reload the page to continue.");
      for (const j of [inflight, queued]) if (j) j.reject(dead);
      inflight = queued = null;
    };
    return {
      mode: "worker", engine,
      analyze(present, absent, opts) {
        if (dead) return Promise.reject(dead);
        return new Promise((resolve, reject) => {
          if (queued) { const old = queued; old.reject(Object.assign(new Error("A newer analysis replaced this one."), { superseded: true })); }
          queued = { id: ++nextId, present, absent, opts, resolve, reject };
          pump();
        });
      },
      close() { try { w.terminate(); } catch (e) { /* already stopped */ } },
    };
  }

  // Start the worker and wait for it to be ready. Rejects when the worker cannot be created, does not start, reports an error, comes from another
  // version, or stays silent for o.initTimeoutMs; the caller then falls back to the main thread.
  function openWorker(Ctor, o) {
    return new Promise((resolve, reject) => {
      let w = null, settled = false, timer = null;
      const finish = (fn, v) => { if (settled) return; settled = true; clearTimeout(timer); fn(v); };
      const fail = (err) => { try { if (w) w.terminate(); } catch (e) { /* already stopped */ } finish(reject, err); };
      timer = setTimeout(() => fail(new Error("The analysis worker did not answer in time.")), o.initTimeoutMs || 60000);
      try { w = new Ctor(o.workerUrl || "js/worker.js"); } catch (e) { fail(e); return; }
      w.onerror = (ev) => fail(new Error((ev && ev.message) || "The analysis worker could not be started."));
      w.onmessage = (ev) => {
        const m = (ev && ev.data) || {};
        if (m.type === "stage") { if (o.onStage) o.onStage(m.stage); }
        else if (m.type === "init-error") fail(new Error(m.message));
        else if (m.type === "ready") {
          if (m.protocol !== PROTOCOL || m.engine_version !== o.GE.ENGINE_VERSION) { fail(new Error("The worker and the page come from different versions.")); return; }
          let backend; try { backend = workerBackend(w, m.light, o); } catch (e) { fail(e); return; }
          finish(resolve, backend);
        }
      };
      try { w.postMessage({ type: "init", bytes: o.bytes, calibration: o.calibration }); } catch (e) { fail(e); }
    });
  }

  // Decode the index and build the whole engine on this thread: what the page did before the worker existed.
  async function openMain(o) {
    let doc;
    try { doc = await o.GE.decodeIndexBytes(o.bytes); } catch (e) { throw new Error(INDEX_UNREADABLE(e && e.message ? e.message : String(e))); }
    const engine = new o.GE.Engine(doc, o.calibration);
    return { mode: "main", engine, analyze: async (present, absent, opts) => engine.analyze(present, absent, opts), close() { /* nothing to stop */ } };
  }

  // o: { GE, bytes, calibration, workerUrl, WorkerCtor, forceMain, onStage, initTimeoutMs }. Resolves to a backend:
  //   { mode: "worker" | "main", engine, analyze(present, absent, opts) -> Promise<result>, close(), fallbackReason? }
  // "worker": the engine is the light one and the analysis runs in js/worker.js. "main": the full engine on this thread, because there is no
  // Worker in this browser, it could not be started (a file opened from disk, a blocked script, a version mismatch) or o.forceMain is set.
  async function openBackend(o) {
    const Ctor = o.WorkerCtor === undefined ? (typeof Worker === "function" ? Worker : null) : o.WorkerCtor;
    let why = null;
    if (Ctor && !o.forceMain) {
      try { return await openWorker(Ctor, o); } catch (e) { why = e; }
    }
    const b = await openMain(o);
    b.fallbackReason = why ? String((why && why.message) || why) : o.forceMain ? "forced" : "no Worker in this browser";
    return b;
  }

  // ------------------------------------------------------------------ 3  focus kept across a redraw
  // Call before the page redraws a table or list; call the function it returns afterwards. When the redraw removed the element that had keyboard focus,
  // focus goes to the element in the same place of the new content: the same row of the same table or list and the same control in it. Focus that was
  // not lost is left alone. Returns true when it moved focus.
  function keepPlace(doc) {
    doc = doc || (typeof document !== "undefined" ? document : null);
    const a = doc && doc.activeElement;
    if (!a || a === doc.body || a === doc.documentElement || !a.closest) return () => false;
    const holder = a.closest("tbody[id], ul[id], ol[id]"), rowEl = holder ? a.closest("tr, li") : null;
    if (!holder || !rowEl || rowEl.parentNode !== holder) return () => false;
    const FOCUSABLE = "a[href], button, input, select, textarea, [tabindex]";
    const id = holder.id, row = Array.prototype.indexOf.call(holder.children, rowEl), nth = Array.prototype.indexOf.call(rowEl.querySelectorAll(FOCUSABLE), a);
    return () => {
      const now = doc.activeElement;
      if (now && now !== doc.body && now !== doc.documentElement) return false; // focus is somewhere, so it was not lost
      const h = doc.getElementById(id), r = h && h.children[row], target = r && nth >= 0 ? r.querySelectorAll(FOCUSABLE)[nth] : null;
      if (!target) return false;
      target.focus({ preventScroll: true });
      return doc.activeElement === target;
    };
  }

  // ------------------------------------------------------------------ 4  build identifier
  // The identifier of the commit a deployed copy was built from, read from a file the build writes into the data folder (data/build-info.json, or the
  // element #ga-build in the single-file build). Anything that is not 7 to 40 hexadecimal digits counts as not there. "unknown" when absent.
  const UNKNOWN_BUILD = { commit: "unknown", short: "unknown" };
  function buildFrom(raw) {
    const c = raw && typeof raw === "object" && typeof raw.commit === "string" ? raw.commit.trim().toLowerCase() : "";
    return /^[0-9a-f]{7,40}$/.test(c) ? { commit: c, short: c.slice(0, 7) } : Object.assign({}, UNKNOWN_BUILD);
  }
  // o: { doc, fetch, local }. local is true for a page opened from disk or built as a single file: the file is then not requested.
  async function readBuild(o) {
    o = o || {};
    const doc = o.doc || (typeof document !== "undefined" ? document : null), emb = doc && doc.getElementById("ga-build");
    if (emb && emb.textContent.trim()) { try { return buildFrom(JSON.parse(emb.textContent)); } catch (e) { return Object.assign({}, UNKNOWN_BUILD); } }
    if (o.local || typeof o.fetch !== "function") return Object.assign({}, UNKNOWN_BUILD);
    try { const r = await o.fetch("data/build-info.json", { cache: "no-cache" }); return r && r.ok ? buildFrom(await r.json()) : Object.assign({}, UNKNOWN_BUILD); } catch (e) { return Object.assign({}, UNKNOWN_BUILD); }
  }

  // ------------------------------------------------------------------ 5  small screens (F32)
  // Below SMALL_PX CSS pixels (a) a "Jump to results" bar sticks to the top of the analysis view once results exist, and (b) the phenotype list can be
  // folded behind a button. The list folds by itself once, the first time results appear on a narrow screen and only if the user has not touched the
  // button and focus is not inside the list; after that the button decides. On wider screens nothing here is visible and the list is always open.
  function setupSmallScreen(o) {
    o = o || {};
    const win = o.win || (typeof window !== "undefined" ? window : null);
    if (!win) return null;
    const doc = win.document, $ = (id) => doc.getElementById(id);
    const bar = $("jump-bar"), link = $("jump-results"), toggle = $("toggle-terms"), fold = $("term-fold"), live = $("fold-status"), results = $("results"), heading = $("results-title");
    if (!results || !heading) return null;
    const mq = typeof win.matchMedia === "function" ? win.matchMedia(`(max-width: ${SMALL_PX - 0.02}px)`) : null;
    const narrow = () => !!(mq && mq.matches);
    let collapsed = false, userChose = false, autoDone = false;
    const terms = () => doc.querySelectorAll("#term-list > li").length;
    const counts = () => { const t = $("term-count"); return t ? t.textContent.trim() : ""; };
    function render() {
      const n = terms(), on = narrow() && n > 0, folded = on && collapsed;
      if (toggle) {
        toggle.hidden = !on;
        toggle.setAttribute("aria-expanded", String(!folded));
        toggle.textContent = folded ? `Show phenotype list (${n})` : "Hide phenotype list";
      }
      if (fold) fold.classList.toggle("is-collapsed", folded);
      if (bar) bar.hidden = results.hidden;
    }
    function say(text) { if (live) live.textContent = text; }
    function onResults() {
      render();
      if (results.hidden || !narrow() || userChose || autoDone || !terms()) return;
      if (fold && fold.contains(doc.activeElement)) return; // folding now would take the list from under the user's focus; try again at the next result
      autoDone = true; collapsed = true; render();
      say(`Phenotype list collapsed${counts() ? ": " + counts() + "." : "."} Use Show phenotype list to see or change it.`);
    }
    if (toggle) toggle.addEventListener("click", () => { userChose = true; collapsed = !collapsed; render(); });
    if (link) link.addEventListener("click", (e) => {
      e.preventDefault();
      heading.focus({ preventScroll: true });
      if (typeof heading.scrollIntoView === "function") heading.scrollIntoView({ block: "start" });
    });
    if (typeof win.MutationObserver === "function") {
      new win.MutationObserver(onResults).observe(results, { attributes: true, attributeFilter: ["hidden"] });
      const summary = $("summary"); // redrawn by every ranking: a list that could not be folded under the keyboard user's focus is folded at a later one
      if (summary) new win.MutationObserver(onResults).observe(summary, { childList: true });
      const list = $("term-list");
      if (list) new win.MutationObserver(() => { if (!terms()) collapsed = false; render(); }).observe(list, { childList: true });
    }
    if (mq) { const again = () => render(); if (typeof mq.addEventListener === "function") mq.addEventListener("change", again); else if (typeof mq.addListener === "function") mq.addListener(again); }
    render();
    return { render, onResults, state: () => ({ collapsed, userChose, autoDone }) };
  }

  const api = { config: { idleMs: IDLE_MS }, IDLE_MS, SMALL_PX, PROTOCOL, progressText, expectedBytes, readBody, INDEX_UNREADABLE, lightEngine, openBackend, keepPlace, buildFrom, readBuild, setupSmallScreen };
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchProgress = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
