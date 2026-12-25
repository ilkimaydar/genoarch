/* Genoarch SI1 evidence drawer and method card preview (IMP100, spec SI1 sections 4.2 and 4.3; screens SC12 and SC13; task SI1-T09).
 *
 * Research use only. The page is connected to nothing and shows a SYNTHETIC case. A number is shown only when it has a label and a provenance id that resolves in the
 * list the page holds; otherwise the row says "not shown" and the reason (SI1 4.2). A missing or unknown label never falls back to "calibrated" (SI1 5 item 1, UX01 F33).
 * The drawer keeps the focus rules of 4.2: opening moves focus to its heading, Escape or Close shuts it and returns focus to the Evidence button. Whether it sits beside
 * the card or opens as a dialog at a given width is not built: UNVERIFIED, no browser here. Dates and gaps in days are data, never computed (SI1 section 6).
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchSi1Evidence = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const Core = root.GenoarchSi1Core || (typeof require === "function" ? require("./si1_core.js") : null);
  const PROV_RX = /^(?:prov_event|pin|ledger|reg):[A-Za-z0-9_-]+$/;

  function has(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }

  // One number of the answer. It is shown only with a value, a known label word and a provenance id that is in the page's list.
  function resolveNumber(n, ids, words, text) {
    const t = text || { not_shown: "not shown", withheld_label: "withheld", no_prov: "no provenance id" };
    const resolvable = typeof n.prov === "string" && PROV_RX.test(n.prov) && ids.indexOf(n.prov) >= 0;
    const labelled = typeof n.label === "string" && has(words, n.label);
    const shown = resolvable && labelled && n.value !== null && n.value !== undefined && String(n.value) !== "";
    return { name: n.name, shown: shown, value: shown ? String(n.value) : t.not_shown, label: shown ? words[n.label] : t.withheld_label, prov: resolvable ? n.prov : t.no_prov };
  }

  function resolveNumbers(numbers, ids, words, text) { return numbers.map(function (n) { return resolveNumber(n, ids, words, text); }); }

  function termCounts(terms) {
    const matched = terms.present.filter(function (x) { return x.matched === true; });
    const unmatched = terms.present.filter(function (x) { return x.matched !== true; });
    const list = function (xs) { return xs.map(function (x) { return x.id + " (" + x.label + ")"; }).join("; "); };
    return { n: terms.present.length, m: matched.length, k: unmatched.length, matched: list(matched), unmatched: list(unmatched), absent: terms.absent_count };
  }

  function fill(template, values) {
    let out = template;
    Object.keys(values).forEach(function (k) { out = out.split("{" + k + "}").join(String(values[k])); });
    return out;
  }

  function wire(ctx) {
    const h = ctx.h, doc = ctx.doc, x = ctx.data.extra, els = ctx.els;
    const drawer = els["group:drawer"];
    const heading = doc.getElementById("s1-drawer-h");
    heading.setAttribute("tabindex", "-1");
    const toggle = h("button", { type: "button", class: "s1-btn", id: "s1-evidence-toggle", "aria-expanded": "true", "aria-controls": "s1-drawer", text: x.toggle_label });
    const close = h("button", { type: "button", class: "s1-btn", id: "s1-evidence-close", "aria-controls": "s1-drawer", text: x.close_label });
    els["slot:toggle"].appendChild(toggle);
    els["slot:close"].appendChild(close);
    function setOpen(open, focus) {
      drawer.hidden = !open;
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      if (focus) (open ? heading : toggle).focus();
    }
    toggle.addEventListener("click", function () { setOpen(drawer.hidden, true); });
    close.addEventListener("click", function () { setOpen(false, true); });
    doc.addEventListener("keydown", function (ev) { if (ev.key === "Escape" && !drawer.hidden) { ev.preventDefault(); setOpen(false, true); } });

    const rows = resolveNumbers(x.numbers, x.provenance_ids, x.label_words, x);
    const table = h("table", { class: "s1-table", id: "s1-tbl-numbers" }, [h("caption", { text: x.numbers_caption })]);
    table.appendChild(h("thead", {}, [h("tr", {}, x.numbers_headers.map(function (t) { return h("th", { scope: "col", text: t }); }))]));
    const tb = h("tbody");
    rows.forEach(function (r, i) {
      tb.appendChild(h("tr", { id: "s1-number-" + x.numbers[i].key, "data-shown": r.shown ? "true" : "false" }, [
        h("th", { scope: "row", text: r.name }), h("td", { text: r.value }), h("td", { text: r.label }), h("td", { class: "s1-mono", text: r.prov })
      ]));
    });
    table.appendChild(tb);
    els["slot:numbers"].appendChild(h("div", { class: "s1-scroll", role: "region", "aria-label": x.numbers_caption, tabindex: "0" }, [table]));
    if (rows.some(function (r) { return !r.shown; })) els["slot:numbers"].appendChild(h("p", { class: "s1-note", id: "s1-withheld-reason", text: x.withheld_reason }));

    const c = termCounts(x.terms);
    const dl = h("dl", { class: "s1-kv" });
    [[x.terms.labels.present, fill(x.terms.template, c)], [x.terms.labels.matched, c.matched], [x.terms.labels.unmatched, c.unmatched], [x.terms.labels.absent, fill(x.terms.absent_template, { n: c.absent })]].forEach(function (p) {
      dl.appendChild(h("dt", { text: p[0] }));
      dl.appendChild(h("dd", { text: p[1] }));
    });
    els["slot:terms"].appendChild(dl);
    ctx.setOpen = setOpen;
  }

  function start() { return Core.boot("evidence", { afterRender: wire }); }
  Core.autoBoot("evidence", { afterRender: wire });

  return { PROV_RX: PROV_RX, resolveNumber: resolveNumber, resolveNumbers: resolveNumbers, termCounts: termCounts, fill: fill, start: start };
});
