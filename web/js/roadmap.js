/* Genoarch roadmap page: filters and renders the status table from data/roadmap.json.
 * The helpers at the top are pure (no DOM, no network), so Node can test them (tests/js/roadmap_check.mjs) and
 * scripts/build_roadmap_md.py can mirror the wording for the README. The page code at the bottom runs only on roadmap.html.
 * The one request is a same-origin fetch of data/roadmap.json. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchRoadmap = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const STATUSES = ["Built", "Preview built", "Specified", "Planned"];
  const str = (v) => (v == null ? "" : String(v));
  const plural = (n, one, many) => n + " " + (n === 1 ? one : many);

  /** Status as shown: the status word, plus the detail in brackets when the row has one ("Built (ranking only)"). */
  function statusText(row) { return row.status_detail ? row.status + " (" + row.status_detail + ")" : str(row.status); }

  /** Specification as shown: "SF1 (16 tasks)", "inside SF6" when the item is written inside another spec, or "none". */
  function specText(row) {
    if (row.spec_file) return row.spec + (row.tasks == null ? "" : " (" + plural(row.tasks, "task", "tasks") + ")");
    return row.spec ? "inside " + row.spec : "none";
  }

  /** Rows that match the filter. An empty or missing phase or status means no filter on it; input order is kept. */
  function filterRows(rows, filter) {
    const phase = str(filter && filter.phase), status = str(filter && filter.status);
    return rows.filter((r) => (phase === "" || r.phase === phase) && (status === "" || r.status === status));
  }

  /** Number of rows per value of a field, as an object. */
  function countBy(rows, key) {
    const out = {};
    for (const r of rows) out[r[key]] = (out[r[key]] || 0) + 1;
    return out;
  }

  /** The one-line count, in the form "N items: B built, V preview built, S specified, P planned." */
  function summaryText(rows) {
    const c = countBy(rows, "status");
    return plural(rows.length, "item", "items") + ": " + STATUSES.map((s) => (c[s] || 0) + " " + s.toLowerCase()).join(", ") + ".";
  }

  /** "Showing 12 of 39 items." for the polite live region. */
  function countText(shown, total) { return "Showing " + shown + " of " + plural(total, "item", "items") + "."; }

  function phaseLabel(phases, id) {
    const hit = (phases || []).find((p) => p.id === id);
    return hit ? hit.label : str(id);
  }

  /** The table caption states the filter in words. */
  function captionText(doc, filter) {
    const phase = str(filter && filter.phase), status = str(filter && filter.status);
    const parts = [];
    if (phase) parts.push(phaseLabel(doc.phases, phase));
    if (status) parts.push(status);
    return "Genoarch status as of " + str(doc.as_of) + (parts.length ? ", filtered to " + parts.join(", ") : ", all items") + ".";
  }

  /* page code ------------------------------------------------------------------------------------------------ */
  function el(tag, text, cls) {
    const e = document.createElement(tag);
    if (text != null) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }

  function render(doc) {
    const $ = (id) => document.getElementById(id);
    const rows = doc.rows;
    const phaseSel = $("rm-phase"), statusSel = $("rm-status-filter"), body = $("rm-rows");

    $("rm-scope").textContent = doc.scope;
    $("rm-caveat").textContent = doc.caveat;
    $("rm-source").textContent = doc.source;
    $("rm-summary").textContent = summaryText(rows);
    $("rm-substeps").textContent = doc.substeps.note;

    const fill = (select, allLabel, options) => {
      select.textContent = "";
      const all = el("option", allLabel); all.value = ""; select.appendChild(all);
      for (const o of options) { const opt = el("option", o.label); opt.value = o.value; select.appendChild(opt); }
    };
    const phaseCounts = countBy(rows, "phase"), statusCounts = countBy(rows, "status");
    fill(phaseSel, "All phases", doc.phases.map((p) => ({ value: p.id, label: p.label + " (" + (phaseCounts[p.id] || 0) + ")" })));
    fill(statusSel, "All statuses", doc.statuses.map((s) => ({ value: s.id, label: s.id + " (" + (statusCounts[s.id] || 0) + ")" })));

    const legend = $("rm-legend");
    legend.textContent = "";
    for (const group of [doc.statuses, doc.releases]) {
      for (const item of group) { legend.appendChild(el("dt", item.id)); legend.appendChild(el("dd", item.meaning)); }
    }

    const draw = () => {
      const filter = { phase: phaseSel.value, status: statusSel.value };
      const shown = filterRows(rows, filter);
      body.textContent = "";
      for (const r of shown) {
        const tr = document.createElement("tr");
        tr.appendChild(el("td", r.id, "rm-id"));
        tr.appendChild(el("td", r.name, "rm-name"));
        tr.appendChild(el("td", phaseLabel(doc.phases, r.phase)));
        tr.appendChild(el("td", statusText(r), r.status === "Built" ? "rm-built" : ""));
        tr.appendChild(el("td", r.release));
        const spec = el("td", specText(r), "rm-spec");
        if (r.spec_file) spec.appendChild(el("span", r.spec_file, "rm-file"));
        tr.appendChild(spec);
        tr.appendChild(el("td", r.note, "rm-note"));
        body.appendChild(tr);
      }
      if (!shown.length) {
        const tr = document.createElement("tr"), td = el("td", "No items match these filters.", "empty-row");
        td.colSpan = 7; tr.appendChild(td); body.appendChild(tr);
      }
      $("rm-count").textContent = countText(shown.length, rows.length);
      $("rm-caption").textContent = captionText(doc, filter);
    };

    phaseSel.addEventListener("change", draw);
    statusSel.addEventListener("change", draw);
    $("rm-reset").addEventListener("click", () => { phaseSel.value = ""; statusSel.value = ""; draw(); phaseSel.focus(); });
    draw();
    $("rm-status").hidden = true;
    $("rm-body").hidden = false;
  }

  function init() {
    const status = document.getElementById("rm-status");
    status.hidden = false;  // without a script the line stays hidden, and the noscript note says what is missing
    fetch("data/roadmap.json")
      .then((resp) => { if (!resp.ok) throw new Error("HTTP " + resp.status); return resp.json(); })
      .then(render)
      .catch(() => {
        status.textContent = "The roadmap data could not be loaded. The status table is also in the README of the source repository.";
        status.className = "status error";
      });
  }

  if (typeof document !== "undefined" && document.getElementById("rm-rows")) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
  }

  return { STATUSES, statusText, specText, filterRows, countBy, summaryText, countText, phaseLabel, captionText };
});
