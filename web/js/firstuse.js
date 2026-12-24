/* Genoarch first use, explanation and citation (UX01 F04, F05, F06, F16, F19, F21, F22).
 * Optional file: web/js/app.js guards every call to it, so the page still works without it. The pure helpers also run under Node (tests/js/firstuse_check.mjs).
 * The functions that touch the page are called by app.js once the analysis has been drawn. Nothing here reads a clock or a random number, sends a request,
 * or stores anything. Research use only: not a medical device, not for diagnosis. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchFirstUse = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";
  const UNKNOWN = "unknown";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const mono = (s) => `<span class="mono">${esc(s)}</span>`;
  const page = () => (typeof document !== "undefined" ? document : null);
  const byId = (id) => (page() ? page().getElementById(id) : null);
  let ctx = null, started = false;

  // =====================================================================================================================================
  // F05: rows of the Diseases table that need care. The index lists OMIM, Orphanet and DECIPHER entries separately and does not merge entries that
  // name the same condition, so one condition can take probability in two rows (UX01 found Marfan syndrome at rank 2 as ORPHA:558, with no linked
  // gene, and at rank 4 as OMIM:154700). The only evidence of "the same condition" the index holds is the name, so the mark says "same name", never
  // "same disease".
  // =====================================================================================================================================
  // A disease name reduced to lower-case letters and digits, so that "Marfan syndrome" and "MARFAN SYNDROME." compare equal.
  const nameKey = (s) => String(s == null ? "" : s).normalize("NFKD").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  const sourceOf = (id) => String(id).split(":")[0];
  const groupCache = new WeakMap();
  // The diseases of an index by name key (a Map of key to disease positions), made once per index.
  function nameGroups(kb) {
    if (!kb || !Array.isArray(kb.diseaseNames)) return new Map();
    if (groupCache.has(kb)) return groupCache.get(kb);
    const groups = new Map();
    kb.diseaseNames.forEach((n, i) => { const k = nameKey(n); if (!k) return; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(i); });
    groupCache.set(kb, groups);
    return groups;
  }
  // One entry per ranked disease: no_gene (no gene is linked to it in the index) and same_name (the ids of entries of another source that carry the same
  // name). Only sources that take part in the ranking count: with the "OMIM and DECIPHER" setting an Orphanet entry cannot split any probability.
  function diseaseFlags(kb, diseases, universeSources) {
    const groups = nameGroups(kb), inRanking = Array.isArray(universeSources) ? new Set(universeSources) : null;
    return diseases.map((d) => {
      const own = sourceOf(d.id);
      const same = (groups.get(nameKey(d.name)) || []).map((i) => kb.diseaseIds[i]).filter((id) => id !== d.id && sourceOf(id) !== own && (!inRanking || inRanking.has(sourceOf(id))));
      return { id: d.id, no_gene: !(Array.isArray(d.genes) && d.genes.length), same_name: same };
    });
  }
  const MAX_LISTED = 3;
  const idList = (ids) => ids.slice(0, MAX_LISTED).join(", ") + (ids.length > MAX_LISTED ? ` and ${ids.length - MAX_LISTED} more` : "");
  // The summary line "Without a linked gene", in plain words. pctText is the share already formatted by the page (for example "49%").
  const noGeneHtml = (pctText) => `${mono(pctText)} of the disease probability sits on diseases that have no gene linked in this index. That share goes to no gene, so the genes’ ` +
    "probabilities together fall short of 100% by the same amount. Rows of these diseases are marked “no linked gene” in the Diseases table.";
  // The sentence under the Diseases heading that says what the marks on the rows mean; only the marks that are on a row are explained.
  function flagLegend(flags) {
    const parts = [];
    if (flags.some((f) => f.no_gene)) parts.push("A dashed edge and the label “no linked gene” mark a disease with no gene linked in this index; its probability goes to no gene.");
    if (flags.some((f) => f.same_name.length)) parts.push("“Possible duplicate” marks a disease whose name another source also lists: the index does not merge OMIM, Orphanet and DECIPHER entries, so each entry keeps its own probability.");
    return parts.join(" ");
  }
  // Mark the rows of the Diseases table the page has just drawn (visually by a dashed edge and a label, and in text).
  function decorateDiseases(res, kb) {
    const d = page(); if (!d || !res || !Array.isArray(res.diseases)) return [];
    const rows = Array.from(d.querySelectorAll("#disease-list tr[data-select]"));
    const universes = typeof GenoarchEngine !== "undefined" && GenoarchEngine ? GenoarchEngine.UNIVERSES : null, universe = res.settings && res.settings.universe;
    const flags = diseaseFlags(kb, res.diseases.slice(0, rows.length), universes && universe ? universes[universe] : null);
    flags.forEach((f, k) => {
      const tr = rows[k]; if (!tr) return;
      tr.classList.toggle("no-gene", f.no_gene);
      const gene = tr.querySelector("td.mono-list .sans");
      if (gene && f.no_gene) gene.classList.add("flag", "flag-nogene");
      const cell = tr.querySelector("td.name");
      if (cell && f.same_name.length) {
        cell.insertAdjacentHTML("beforeend", `<span class="sub-line flag-line"><span class="flag flag-dup">possible duplicate</span> Same name as ${mono(idList(f.same_name))}, listed separately in the index.</span>`);
      }
    });
    const note = byId("disease-flags-note"), text = flagLegend(flags);
    if (note) { note.textContent = text; note.hidden = !text; }
    return flags;
  }

  // =====================================================================================================================================
  // F05: the page starts with an empty phenotype list and offers the example sets as buttons (see app.js boot). A set the visitor chooses is still a
  // made-up set, so the page says so twice: in the status line under the search box (read aloud) and in a note above the list, which stays while the
  // list is the example and is printed with it (the status line is not).
  // =====================================================================================================================================
  const exampleMessage = (ex) => {
    const n = (ex.present || []).length + (ex.absent || []).length;
    return `Example phenotype set “${ex.label}” loaded: ${n} HPO term${n === 1 ? "" : "s"} chosen for this page, not a patient. Clear all phenotypes removes ${n === 1 ? "it" : "them"}.`;
  };
  const exampleNoteText = (ex) => `Example phenotype set “${ex.label}”: terms chosen for this page, not a patient.`;
  const listSignature = (terms) => JSON.stringify((terms || []).map((t) => [t.id, t.status]));
  let example = null; // { ex, signature }: the example set the list was filled with, and the list as it was then
  const exampleNote = () => byId("example-note");
  // The note stays only while the list is exactly the example: any added, removed or changed term, link, saved file or Clear ends it.
  function syncExampleNote() {
    const el = exampleNote(); if (!el) return;
    const same = !!(example && ctx && ctx.state && listSignature(ctx.state.terms) === example.signature);
    if (!same) example = null;
    el.hidden = !same;
    el.textContent = same ? exampleNoteText(example.ex) : "";
  }
  let watcher = null;
  function exampleLoaded(ex) {
    const d = page(); if (!d || !ex || !ctx || !ctx.state) return;
    example = { ex, signature: listSignature(ctx.state.terms) };
    const el = byId("input-status"); if (el) el.textContent = exampleMessage(ex);
    syncExampleNote();
    const list = byId("term-list");
    if (!watcher && list && typeof MutationObserver === "function") { watcher = new MutationObserver(syncExampleNote); watcher.observe(list, { childList: true, subtree: true, attributes: true, attributeFilter: ["aria-pressed"] }); }
  }

  // app.js calls start once, when the index is loaded and before the first (empty) analysis. c: { state, examples, strict, notice }.
  function start(c) {
    ctx = c;
    started = true;
  }

  // app.js calls afterResults at the end of renderResults, after the tables are in the page.
  function afterResults(c) {
    const state = (c && c.state) || (ctx && ctx.state);
    if (!state || !state.result || !state.engine) return;
    try { decorateDiseases(state.result, state.useServer ? null : state.engine.kb); } // a server may hold another index, so names are compared only with this page's own
    catch (e) { /* the marks are an aid: a failure here must never take the ranking off the screen */ }
  }

  return { UNKNOWN, nameKey, nameGroups, diseaseFlags, idList, noGeneHtml, flagLegend, exampleMessage, exampleNoteText, exampleLoaded, decorateDiseases, start, afterResults };
});
