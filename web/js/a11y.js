/* Genoarch accessibility helpers (IMP13): the skip link to the results, spoken changes of the phenotype list, page sections for assistive
   technology, the check of what the browser must provide, and the failure state of the page. Loaded before app.js; app.js works without it.
   No network access. Nothing here changes a number or a rank. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchA11y = api;
  if (typeof document !== "undefined" && document.addEventListener) api.install(document);
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";
  const VERSION = "1";
  const installed = new WeakSet();

  // ------------------------------------------------------------------ F25: skip to the results
  // The element that "Skip to results" moves focus to: the Results heading once a ranking is shown, otherwise the results block itself (which holds the
  // status line: "Add at least one present phenotype…", "Analyzing…" or an error), so the link never leads nowhere.
  function resultsTarget(doc) {
    const results = doc.getElementById("results"), title = doc.getElementById("results-title");
    if (results && !results.hidden && title) return title;
    return doc.getElementById("results-region");
  }
  // Move focus there. Returns true when focus is on the target afterwards.
  function skipToResults(doc) {
    const target = resultsTarget(doc);
    if (!target || typeof target.focus !== "function") return false;
    target.focus();
    return doc.activeElement === target;
  }

  // ------------------------------------------------------------------ F26: say what changed in the phenotype list, and only that
  // The list used to be a live region and was rebuilt on every change, so a screen reader could read the whole list again. It is not a live region now.
  // Additions are said by the line under the search box (#input-status, which also gives the count of suggestions and "No HPO term matches"), and the
  // result announcer says the rest after a ranking; this line says the changes nothing else says: a removal, a changed status, Clear all, an example.
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const countsText = (text) => (text ? ` ${text}.` : " No phenotypes are left.");
  function removedMessage(name, counts) { return `Removed ${name}.${countsText(counts)}`; }
  function markedMessage(name, status, counts) { return `${name} marked ${status}.${countsText(counts)}`; }
  function clearedMessage(n) { return n ? `Removed all ${plural(n, "phenotype")}.` : "The phenotype list was already empty."; }
  function exampleMessage(label, counts) { return `Loaded the example ${label}.${countsText(counts)}`; }
  const timers = new WeakMap();
  // Clear the line first so that the same words twice in a row are still announced; the change is made after a short pause.
  function announce(doc, message) {
    const el = doc.getElementById("list-status");
    if (!el) return false;
    clearTimeout(timers.get(el));
    el.textContent = "";
    timers.set(el, setTimeout(() => { el.textContent = message; }, 40));
    return true;
  }
  const norm = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
  const countNow = (doc) => { const c = doc.getElementById("term-count"); return c ? norm(c.textContent) : ""; };
  // Read before the page's own handler changes the list (capture phase); the counts are read after it ran.
  function watchList(doc) {
    doc.addEventListener("click", (e) => {
      const t = e.target;
      if (!t || !t.closest) return;
      const later = (fn) => setTimeout(() => announce(doc, fn()), 0);
      const remove = t.closest("[data-remove]");
      if (remove && remove.closest("#term-list")) {
        const name = norm((remove.closest("li").querySelector(".t-name") || {}).textContent);
        later(() => removedMessage(name, countNow(doc)));
        return;
      }
      const radio = t.closest("#term-list input[data-k][data-status]");
      if (radio) {
        const name = norm((radio.closest("li").querySelector(".t-name") || {}).textContent), status = radio.dataset.status;
        later(() => markedMessage(name, status, countNow(doc)));
        return;
      }
      if (t.closest("#clear-terms")) { const n = doc.querySelectorAll("#term-list li").length; later(() => clearedMessage(n)); return; }
      const ex = t.closest("[data-example]");
      if (ex) { const label = `“${norm(ex.textContent)}”`; later(() => exampleMessage(label, countNow(doc))); }
    }, true);
  }

  // ------------------------------------------------------------------ F34: what the browser must provide, and the failure state
  // Every browser feature the page's scripts need, with the first version of each browser that has it, from MDN browser-compat-data 8.1.14 (read from the
  // npm package of that version on 2026-12-23; the gzip format of DecompressionStream has no entry of its own there). Versions are the ones the data gives
  // for Chrome, Edge, Firefox and Safari; the mobile versions of those browsers are the same or later in the data. test: (window) -> boolean.
  const has = (w, name) => typeof w[name] === "function";
  const REQUIRED = [
    { id: "fetch", why: "loads the HPO index and the calibration file", test: (w) => has(w, "fetch"), since: { chrome: "42", edge: "14", firefox: "39", safari: "10.1" } },
    { id: "DecompressionStream", why: "reads the gzip-compressed HPO index", test: (w) => has(w, "DecompressionStream"), since: { chrome: "80", edge: "80", firefox: "113", safari: "16.4" } },
    { id: "Blob.prototype.stream", why: "feeds the compressed index to the decompressor", test: (w) => !!(w.Blob && w.Blob.prototype && typeof w.Blob.prototype.stream === "function"),
      since: { chrome: "76", edge: "79", firefox: "69", safari: "14.1" } },
    // A window that exposes ReadableStream is judged by its prototype. One that does not (jsdom) is judged by the stream a Blob gives, the object that engine.js pipes.
    { id: "ReadableStream.prototype.pipeThrough", why: "connects the index stream to the decompressor",
      test: (w) => (w.ReadableStream ? typeof (w.ReadableStream.prototype || {}).pipeThrough === "function" : typeof new w.Blob([]).stream().pipeThrough === "function"),
      since: { chrome: "59", edge: "79", firefox: "102", safari: "10.1" } },
    { id: "Response", why: "collects the decompressed index", test: (w) => has(w, "Response"), since: { chrome: "42", edge: "14", firefox: "39", safari: "10.1" } },
    { id: "TextDecoder", why: "reads the index text", test: (w) => has(w, "TextDecoder"), since: { chrome: "38", edge: "79", firefox: "19", safari: "10.1" } },
    { id: "TextEncoder", why: "hashes text for the provenance block", test: (w) => has(w, "TextEncoder"), since: { chrome: "38", edge: "79", firefox: "18", safari: "10.1" } },
    { id: "Array.prototype.flatMap", why: "draws the Method page", test: (w) => !!(w.Array && typeof w.Array.prototype.flatMap === "function"), since: { chrome: "69", edge: "79", firefox: "62", safari: "12" } },
  ];
  // Features whose absence takes one function away, not the page: said in the statement, not as a failure.
  const OPTIONAL = [
    { id: "URL.createObjectURL", why: "Download JSON and Download CSV", test: (w) => !!(w.URL && typeof w.URL.createObjectURL === "function") },
    { id: "FileReader", why: "Load saved results", test: (w) => has(w, "FileReader") },
    { id: "navigator.clipboard.writeText", why: "the copy buttons", test: (w) => !!(w.navigator && w.navigator.clipboard && typeof w.navigator.clipboard.writeText === "function") },
  ];
  const BROWSER_NAMES = { chrome: "Chrome", edge: "Edge", firefox: "Firefox", safari: "Safari" };
  const versionKey = (v) => String(v).split(".").map(Number);
  const newer = (a, b) => { const x = versionKey(a), y = versionKey(b); for (let i = 0; i < Math.max(x.length, y.length); i++) { const d = (x[i] || 0) - (y[i] || 0); if (d) return d > 0; } return false; };
  // The first version of each browser that has every required feature: the largest of the per-feature versions.
  function minimumVersions(list) {
    const out = {};
    for (const f of list || REQUIRED) for (const [b, v] of Object.entries(f.since)) if (!out[b] || newer(v, out[b])) out[b] = v;
    return out;
  }
  const browserList = (min) => Object.keys(BROWSER_NAMES).filter((b) => min[b]).map((b) => `${BROWSER_NAMES[b]} ${min[b]}`).join(", ");
  // Feature detection on a window. Nothing is guessed from the user agent string.
  function detectSupport(win) {
    const w = win || (typeof window !== "undefined" ? window : globalThis);
    const check = (f) => { try { return !!f.test(w); } catch (e) { return false; } };
    const missing = REQUIRED.filter((f) => !check(f)), optionalMissing = OPTIONAL.filter((f) => !check(f));
    return { ok: missing.length === 0, missing: missing.map((f) => ({ id: f.id, why: f.why })), optional_missing: optionalMissing.map((f) => ({ id: f.id, why: f.why })),
      minimum: minimumVersions(REQUIRED), browsers: browserList(minimumVersions(REQUIRED)) };
  }
  // The list of browsers is written only here, after detection found something missing.
  function unsupportedMessage(support) {
    const lacks = support.missing.map((m) => `${m.id} (${m.why})`).join("; ");
    return `This browser cannot run Genoarch: it lacks ${lacks}. Browsers that have every feature the page needs, by the first version that does (MDN browser-compat-data 8.1.14): ${support.browsers}.`;
  }

  const FORM_CONTROLS = "input, select, button, textarea";
  const mine = new WeakSet();
  // Turn the phenotype controls off (they could only do nothing), say why, and show Retry unless the browser itself is the problem.
  function showFailure(doc, opts) {
    const kind = (opts && opts.kind) || "load";
    const active = doc.activeElement;
    let lostFocus = false;
    doc.querySelectorAll(`.panel ${FORM_CONTROLS.split(", ").join(", .panel ")}`).forEach((el) => {
      if (el.disabled) return;
      el.disabled = true; mine.add(el);
      if (el === active) lostFocus = true;
    });
    const say = doc.getElementById("input-status");
    if (say) say.textContent = kind === "unsupported" ? "The phenotype controls are off because this browser lacks a feature the page needs." : "The phenotype controls are off because the HPO index did not load. Use Retry.";
    const row = doc.getElementById("load-retry"), btn = doc.getElementById("retry-load");
    if (row) row.hidden = kind === "unsupported";
    if (btn) { btn.disabled = false; btn.textContent = "Retry"; if (lostFocus && kind !== "unsupported") btn.focus(); }
    return { disabled: doc.querySelectorAll(".panel :disabled").length, retry_shown: !!row && !row.hidden };
  }
  // Back to a working page: the controls this module turned off are on again.
  function clearFailure(doc) {
    let restored = false;
    doc.querySelectorAll(`.panel ${FORM_CONTROLS.split(", ").join(", .panel ")}`).forEach((el) => { if (mine.has(el)) { el.disabled = false; mine.delete(el); restored = true; } });
    const row = doc.getElementById("load-retry"); if (row) row.hidden = true;
    const say = doc.getElementById("input-status"); if (say && restored) say.textContent = "";
    return restored;
  }
  let retryAction = null;
  const onRetry = (fn) => { retryAction = fn; };
  function wireRetry(doc) {
    doc.addEventListener("click", async (e) => {
      const btn = e.target && e.target.closest ? e.target.closest("#retry-load") : null;
      if (!btn || !retryAction || btn.disabled) return;
      e.preventDefault();
      const hadFocus = doc.activeElement === btn;
      btn.disabled = true; btn.textContent = "Retrying…";
      try { await retryAction(); } finally { btn.disabled = false; btn.textContent = "Retry"; }
      const row = doc.getElementById("load-retry"), search = doc.getElementById("term-search");
      if (hadFocus && row && row.hidden && search && !search.disabled) search.focus(); // the button is gone: focus goes to the first control, not to nowhere
    });
  }

  // ------------------------------------------------------------------ F30: pages of the literature table
  // The Literature view used to draw all records (619 rows, over 2,000 links) in one table. It draws LIT_PAGE_SIZE at a time, with a pager above and below.
  const LIT_PAGE_SIZE = 50;
  const group = (n) => Number(n).toLocaleString("en-US");
  // The window of a list of `total` items at `page` (0-based, clamped): the item numbers shown (1-based, inclusive), the number of pages and the sentence for the count line.
  function pageInfo(total, page, size) {
    const per = size || LIT_PAGE_SIZE, pages = Math.max(1, Math.ceil(total / per)), at = Math.min(Math.max(0, page | 0), pages - 1);
    const from = total ? at * per + 1 : 0, to = Math.min(total, (at + 1) * per);
    return { total, page: at, pages, from, to, hasPrev: at > 0, hasNext: at < pages - 1, size: per };
  }
  const pagerHtml = (i) => `<button type="button" class="btn neutral" data-lit-page="${i.page - 1}" data-lit-dir="prev" aria-disabled="${!i.hasPrev}">Previous page</button> ` +
    `<span class="meta">Page ${i.page + 1} of ${i.pages}</span> <button type="button" class="btn neutral" data-lit-page="${i.page + 1}" data-lit-dir="next" aria-disabled="${!i.hasNext}">Next page</button>`;
  // Draw both pagers. A pager button that had focus is replaced, so focus goes to the same button of the new pager, or to the table when that one is now disabled.
  function renderPagers(doc, info) {
    const active = doc.activeElement, mineBtn = active && active.closest ? active.closest("[data-lit-dir]") : null;
    const was = mineBtn ? { box: mineBtn.closest(".lit-pager").id, dir: mineBtn.dataset.litDir } : null;
    for (const id of ["lit-pager-top", "lit-pager-bottom"]) {
      const box = doc.getElementById(id);
      if (!box) continue;
      box.hidden = info.pages <= 1;
      box.innerHTML = info.pages <= 1 ? "" : pagerHtml(info);
    }
    if (was) {
      const again = doc.querySelector(`#${was.box} [data-lit-dir="${was.dir}"]`);
      const target = again && again.getAttribute("aria-disabled") !== "true" ? again : doc.querySelector(".lit-scroll");
      if (target) target.focus();
    }
  }
  const countText = (i, library) => (i.pages <= 1 ? `Showing ${group(i.total)} of ${group(library)}` :
    `Showing ${group(i.from)} to ${group(i.to)} of ${group(i.total)} matching records (page ${i.page + 1} of ${i.pages}); ${group(library)} in the library`);
  // "Skip past the literature table" moves focus to the element after the table and its lower pager.
  function wireLiterature(doc) {
    doc.addEventListener("click", (e) => {
      const link = e.target && e.target.closest ? e.target.closest("#lit-skip") : null;
      if (!link) return;
      e.preventDefault();
      const after = doc.getElementById("lit-after");
      if (after) after.focus();
    });
  }

  // ------------------------------------------------------------------ wiring
  // One delegated listener per page, so that it also works for controls that are drawn later. The address is left alone (like the first skip link, F23).
  function install(doc) {
    if (installed.has(doc)) return;
    installed.add(doc);
    watchList(doc);
    wireRetry(doc);
    wireLiterature(doc);
    doc.addEventListener("click", (e) => {
      const link = e.target && e.target.closest ? e.target.closest("#skip-results") : null;
      if (!link) return;
      e.preventDefault();
      skipToResults(doc);
    });
  }

  return { VERSION, resultsTarget, skipToResults, removedMessage, markedMessage, clearedMessage, exampleMessage, announce, REQUIRED, OPTIONAL, minimumVersions, detectSupport,
    unsupportedMessage, showFailure, clearFailure, onRetry, LIT_PAGE_SIZE, pageInfo, renderPagers, countText, install };
});
