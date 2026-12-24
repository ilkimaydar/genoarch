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

  // ------------------------------------------------------------------ wiring
  // One delegated listener per page, so that it also works for controls that are drawn later. The address is left alone (like the first skip link, F23).
  function install(doc) {
    if (installed.has(doc)) return;
    installed.add(doc);
    watchList(doc);
    doc.addEventListener("click", (e) => {
      const link = e.target && e.target.closest ? e.target.closest("#skip-results") : null;
      if (!link) return;
      e.preventDefault();
      skipToResults(doc);
    });
  }

  return { VERSION, resultsTarget, skipToResults, removedMessage, markedMessage, clearedMessage, exampleMessage, announce, install };
});
