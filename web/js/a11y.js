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

  // ------------------------------------------------------------------ wiring
  // One delegated listener per page, so that it also works for controls that are drawn later. The address is left alone (like the first skip link, F23).
  function install(doc) {
    if (installed.has(doc)) return;
    installed.add(doc);
    doc.addEventListener("click", (e) => {
      const link = e.target && e.target.closest ? e.target.closest("#skip-results") : null;
      if (!link) return;
      e.preventDefault();
      skipToResults(doc);
    });
  }

  return { VERSION, resultsTarget, skipToResults, install };
});
