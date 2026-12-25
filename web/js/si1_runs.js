/* Genoarch SI1 run history, replay and compare preview (IMP100, spec SI1 section 4.5; screen SC14; task SI1-T11).
 *
 * Research use only. The page is connected to nothing and every run, hash and difference is SYNTHETIC. Replay (a run's own pins) and as-of (a day you choose) are two
 * separate actions and both buttons are inert here: a replay is a new run and starts only after a plan preview and a confirmation (SI1 4.5). Comparing only reads two
 * stored records; this preview holds the record of one pair. The comparison lists differences and never scores a run or says which is better; a declined answer in one
 * run and an answer in the other is a difference of status, never "missing". The summary line of the replay report is counted from the rows of the table, so the two
 * cannot disagree. Hashes are data and are never computed. How the page looks and behaves in a browser is UNVERIFIED (no browser here).
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchSi1Runs = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const Core = root.GenoarchSi1Core || (typeof require === "function" ? require("./si1_core.js") : null);
  const CLASSES = ["identical", "tolerance", "reread", "differs"];

  function has(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }

  // The summary counts, one per verdict class. A row with a class that is not one of the four is counted nowhere and the check below reports it.
  function countVerdicts(rows) {
    const c = { identical: 0, tolerance: 0, reread: 0, differs: 0, unknown: 0 };
    rows.forEach(function (r) { if (CLASSES.indexOf(r.verdict) >= 0) c[r.verdict] += 1; else c.unknown += 1; });
    return c;
  }

  // The verdict words of one row. A tolerance verdict always shows its bound; a row with no bound is not a verdict, so it is shown as a mismatch of the data.
  function verdictText(row, verdicts) {
    if (!has(verdicts, row.verdict)) return null;
    if (row.verdict === "tolerance" && !row.bound) return null;
    return Core.fillTemplate(verdicts[row.verdict], { bound: row.bound || "" });
  }

  function pairKey(a, b) { return [a, b].sort().join("|"); }

  // Which runs can be compared: exactly two ticked boxes. A third box is disabled while two are ticked.
  function selection(ids) { return { n: ids.length, ready: ids.length === 2 }; }

  function inputsRows(rec) {
    return rec.inputs.rows.map(function (r) { return { cells: r, differs: r[1] !== r[2] }; });
  }

  function wire(ctx) {
    const h = ctx.h, x = ctx.data.extra, els = ctx.els;
    const state = { picked: [] };

    function scroller(label, child) { return h("div", { class: "s1-scroll", role: "region", "aria-label": label, tabindex: "0" }, [child]); }
    function table(id, caption, headers, rows, opts) {
      const t = h("table", { class: "s1-table", id: "s1-tbl-" + id }, [h("caption", { text: caption })]);
      t.appendChild(h("thead", {}, [h("tr", {}, headers.map(function (c, i) { return h("th", { scope: "col", id: opts && opts.headIds ? "s1-th-" + id + "-" + i : false, text: c }); }))]));
      const tb = h("tbody");
      rows.forEach(function (r) { tb.appendChild(r); });
      t.appendChild(tb);
      return t;
    }

    // 1. History, with two boxes to tick
    const runRows = x.runs.map(function (r) {
      const box = h("input", { type: "checkbox", id: "s1-pick-" + r.id, "aria-labelledby": "s1-th-history-0 s1-run-" + r.id });
      box.addEventListener("change", function () { setPicked(r.id, box.checked); });
      return h("tr", { id: "s1-row-" + r.id }, [
        h("td", {}, [box]), h("th", { scope: "row", id: "s1-run-" + r.id, class: "s1-mono", text: r.id }), h("td", { text: r.started }), h("td", { text: r.asof }),
        h("td", { text: r.result }), h("td", { text: r.credits }), h("td", { text: r.state })
      ]);
    });
    els["slot:history"].setAttribute("role", "group");
    els["slot:history"].appendChild(scroller(x.history_caption, table("history", x.history_caption, x.history_headers, runRows, { headIds: true })));

    const bar = els["slot:compare-bar"];
    const compare = h("button", { type: "button", class: "s1-btn", id: "s1-compare", text: x.compare_idle });
    compare.disabled = true;
    const status = h("p", { class: "s1-note", id: "s1-selected-status" });
    bar.appendChild(h("div", { class: "s1-actions" }, [compare]));
    bar.appendChild(status);

    function setPicked(id, on) {
      state.picked = state.picked.filter(function (p) { return p !== id; });
      if (on) state.picked.push(id);
      const sel = selection(state.picked);
      x.runs.forEach(function (r) { const b = ctx.doc.getElementById("s1-pick-" + r.id); b.disabled = sel.ready && state.picked.indexOf(r.id) < 0; });
      compare.disabled = !sel.ready;
      compare.textContent = sel.ready ? Core.fillTemplate(x.compare_label, { n: sel.n }) : x.compare_idle;
      status.textContent = sel.ready ? Core.fillTemplate(x.selected_status, { n: sel.n }) : "";
      els["slot:compare-result"].textContent = "";
    }

    // 2. Two different actions: both buttons are inert in the preview
    const act = x.actions.map(function (a) {
      return h("tr", {}, [h("th", { scope: "row", text: a.action }), h("td", { text: a.uses }), h("td", { text: a.answers }), h("td", {}, [ctx.inertButton(a.button, "action-" + (a.action === "Replay" ? "replay" : "asof"))])]);
    });
    els["slot:actions"].setAttribute("role", "group");
    els["slot:actions"].appendChild(scroller(x.actions_caption, table("actions", x.actions_caption, x.actions_headers, act)));

    // 3. Replay report, counted from its own rows
    const rp = x.replay, counts = countVerdicts(rp.rows);
    const rowNodes = rp.rows.map(function (r, i) {
      const v = verdictText(r, rp.verdicts);
      return h("tr", { id: "s1-replay-" + i, "data-verdict": v === null ? "invalid" : r.verdict, "data-differs": r.verdict === "differs" ? "true" : false }, [
        h("th", { scope: "row", text: r.step }), h("td", { text: r.how }), h("td", { class: "s1-mono", text: r.original }), h("td", { class: "s1-mono", text: r.replay }), h("td", { text: v === null ? "" : v })
      ]);
    });
    const rep = els["slot:report"];
    rep.setAttribute("role", "group");
    if (counts.unknown || rowNodes.some(function (n) { return n.getAttribute("data-verdict") === "invalid"; })) throw new Error("a replay row has no known verdict class or no bound");
    rep.appendChild(h("p", { id: "s1-replay-summary", class: "s1-lede", text: Core.fillTemplate(rp.summary, counts) }));
    rep.appendChild(h("p", { class: "s1-note", text: rp.caption + " " + rp.note }));
    rep.appendChild(scroller(rp.caption, table("replay", rp.caption, rp.headers, rowNodes)));

    // 4. Compare: only the stored record of one pair is held
    const cr = x.compare, result = els["slot:compare-result"];
    result.setAttribute("role", "group");
    compare.addEventListener("click", function () {
      result.textContent = "";
      if (pairKey(state.picked[0], state.picked[1]) !== pairKey(cr.left.run, cr.right.run)) { result.appendChild(h("p", { text: Core.PREVIEW.one_pair })); ctx.say(Core.PREVIEW.one_pair); return; }
      const line = Core.fillTemplate(cr.line, { a: cr.left.run, a_asof: cr.left.as_of, b: cr.right.run, b_asof: cr.right.as_of });
      result.appendChild(h("p", { id: "s1-compare-line", text: line }));
      result.appendChild(h("p", { text: cr.rule }));
      result.appendChild(h("h3", { text: cr.inputs.caption }));
      result.appendChild(h("p", { class: "s1-note", text: cr.inputs.note }));
      const ir = inputsRows(cr).map(function (r) {
        return h("tr", { "data-differs": r.differs ? "true" : false }, [h("th", { scope: "row", text: r.cells[0] }), h("td", { class: "s1-mono", text: r.cells[1] }), h("td", { class: "s1-mono", text: r.cells[2] }), h("td", { text: r.differs ? cr.inputs.different : cr.inputs.same })]);
      });
      result.appendChild(scroller(cr.inputs.caption, table("inputs", cr.inputs.caption, cr.inputs.headers, ir)));
      result.appendChild(h("h3", { text: cr.outputs.caption }));
      result.appendChild(h("p", { class: "s1-note", text: cr.outputs.note }));
      const orows = cr.outputs.rows.map(function (r) {
        return h("tr", { "data-differs": "true" }, [h("th", { scope: "row", text: r[0] }), h("td", { text: r[1] }), h("td", { text: r[2] }), h("td", { text: r[3] }), h("td", { text: r[4] })]);
      });
      result.appendChild(scroller(cr.outputs.caption, table("outputs", cr.outputs.caption, cr.outputs.headers, orows)));
      result.appendChild(h("p", { class: "s1-note", text: cr.outputs.status_note }));
      ctx.say(line);
    });
  }

  function start() { return Core.boot("runs", { afterRender: wire }); }
  Core.autoBoot("runs", { afterRender: wire });

  return { CLASSES: CLASSES, countVerdicts: countVerdicts, verdictText: verdictText, pairKey: pairKey, selection: selection, inputsRows: inputsRows, start: start };
});
