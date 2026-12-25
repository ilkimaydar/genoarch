/* Genoarch SI1 as-of control preview (IMP100, spec SI1 section 4.4; screen SC09; task SI1-T08).
 *
 * Research use only. The page is connected to nothing and the table of releases is SYNTHETIC. "Check this day" runs a STAND-IN resolver over that table, in this
 * browser, because there is no server here: the real resolver is the reference-data layer (SF5) and the interface only shows what it returns (SI1 section 6). The
 * stand-in's rules (newest release on or before, or strictly before, the chosen day; a replaced file only as an approximate release; an optional resource left out)
 * are read from the wireframe and the message register and are UNVERIFIED against SF5. Nothing is started by any button on this page; the rule is not preselected,
 * because which one is the default is an owner decision; the approximate box is unticked. Days are read from typed text by integer arithmetic; no clock is used,
 * so "today" is the synthetic day in the data. How the page looks and behaves in a browser is UNVERIFIED (no browser here).
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchSi1Asof = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const Core = root.GenoarchSi1Core || (typeof require === "function" ? require("./si1_core.js") : null);
  const DIM = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];

  function leap(y) { return (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0; }

  // A typed day: exactly year-month-day, a real calendar day, or null.
  function parseDay(s) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(s));
    if (!m) return null;
    const y = Number(m[1]), mo = Number(m[2]), d = Number(m[3]);
    if (mo < 1 || mo > 12 || y < 1) return null;
    if (d < 1 || d > DIM[mo - 1] + (mo === 2 && leap(y) ? 1 : 0)) return null;
    return { y: y, mo: mo, d: d, iso: m[0] };
  }

  // Whole days since a fixed origin, from the calendar fields only (no clock, no Date object).
  function dayNumber(p) {
    const y = p.mo <= 2 ? p.y - 1 : p.y;
    const era = Math.floor(y / 400), yoe = y - era * 400;
    const doy = Math.floor((153 * (p.mo + (p.mo > 2 ? -3 : 9)) + 2) / 5) + p.d - 1;
    return era * 146097 + yoe * 365 + Math.floor(yoe / 4) - Math.floor(yoe / 100) + doy;
  }

  function daysBetween(fromIso, toIso) { return dayNumber(parseDay(toIso)) - dayNumber(parseDay(fromIso)); }
  function grouped(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ","); }
  function fill(template, values) { return Core.fillTemplate(template, values); }

  // The two endings of the register text ASOF_NO_SNAPSHOT: "<head> [<first ending>] or [<second ending>]".
  function variants(text) {
    const m = /^([\s\S]*?)\s*\[([^[\]]+)\]\s+or\s+\[([^[\]]+)\]\s*$/.exec(text);
    return m ? { head: m[1], first: m[2], second: m[3] } : null;
  }

  // The stand-in resolver. input: { mode: "latest" | "day", day, rule: "onorbefore" | "before" | "", approx: boolean }.
  function resolve(x, input) {
    if (input.mode !== "day") return { kind: "latest", mode: "current" };
    const day = parseDay(input.day), today = parseDay(x.today);
    if (!day || dayNumber(day) > dayNumber(today)) return { kind: "invalid", field: "day" };
    if (input.rule !== "onorbefore" && input.rule !== "before") return { kind: "invalid", field: "rule" };
    const rows = [], refusals = [];
    x.resources.forEach(function (r) {
      const rels = r.releases.slice().sort(function (a, b) { return a.date < b.date ? -1 : a.date > b.date ? 1 : 0; });
      const earliest = rels[0].date;
      if (r.kind === "replaced") {
        if (!input.approx) { refusals.push({ resource: r.name, variant: "second" }); return; }
        if (!(input.rule === "onorbefore" ? rels[0].date <= day.iso : rels[0].date < day.iso)) { refusals.push({ resource: r.name, variant: "first", earliest: earliest }); return; }
        rows.push({ resource: r.name, release: rels[0].release, match: "approximate", gap: daysBetween(rels[0].date, day.iso), means: "approximate" });
        return;
      }
      const usable = rels.filter(function (q) { return input.rule === "onorbefore" ? q.date <= day.iso : q.date < day.iso; });
      if (usable.length) {
        const q = usable[usable.length - 1];
        rows.push({ resource: r.name, release: q.release, match: "exact", gap: daysBetween(q.date, day.iso), means: rows.some(function (z) { return z.match === "exact"; }) ? "same" : "first" });
      } else if (r.required) refusals.push({ resource: r.name, variant: "first", earliest: earliest });
      else rows.push({ resource: r.name, release: null, match: "left_out", gap: null, means: "left_out", first: earliest });
    });
    if (refusals.length) return { kind: "refused", day: day.iso, rule: input.rule, refusals: refusals };
    return { kind: "usable", day: day.iso, rule: input.rule, mode: rows.some(function (z) { return z.match === "approximate"; }) ? "approximate" : "exact", rows: rows };
  }

  function wire(ctx) {
    const h = ctx.h, doc = ctx.doc, x = ctx.data.extra, els = ctx.els;
    const change = els["control:change"], check = els["control:check"], cancel = els["control:cancel"];
    const panel = els["group:panel"], slot = els["slot:result"];
    const modeRadios = els["radios:asof-mode"], ruleRadios = els["radios:asof-rule"];
    const dayInput = els["control:day"], approx = els["control:approx"], ruleSet = els["control:asof-rule"];
    const m132 = ctx.idx["SI1-M132"], parts = variants(m132.text);

    change.setAttribute("aria-label", x.closed_name);
    change.setAttribute("aria-expanded", "false");
    change.setAttribute("aria-controls", "s1-panel");
    ruleSet.setAttribute("role", "radiogroup");
    slot.setAttribute("role", "group");  // the outcome is announced once, in short, through the page's live line; the slot itself is not a live region
    panel.hidden = true;

    function chosen(radios) { const r = radios.filter(function (i) { return i.checked; })[0]; return r ? r.value : ""; }
    function applyMode() {
      const past = chosen(modeRadios) === "day";
      dayInput.disabled = !past; approx.disabled = !past;
      ruleRadios.forEach(function (r) { r.disabled = !past; });
    }
    modeRadios.forEach(function (r) { r.addEventListener("change", applyMode); });
    applyMode();

    function setOpen(open, focus) {
      panel.hidden = !open;
      change.setAttribute("aria-expanded", open ? "true" : "false");
      if (focus) (open ? modeRadios[0] : change).focus();
    }
    change.addEventListener("click", function () { setOpen(panel.hidden, true); });
    cancel.addEventListener("click", function () { slot.textContent = ""; setOpen(false, true); });

    function clearInvalid() { dayInput.removeAttribute("aria-invalid"); ruleSet.removeAttribute("aria-invalid"); }
    function chooseAnother() { const b = h("div", { class: "s1-actions" }, [h("button", { type: "button", class: "s1-btn", text: x.choose_another })]); b.firstChild.addEventListener("click", function () { slot.textContent = ""; dayInput.focus(); }); return b; }
    function para(text, cls) { return h("p", { class: cls || false, text: text }); }

    function refusalNode(res, f) {
      const values = { date: res.day, resource: f.resource, "on or before|before": res.rule === "onorbefore" ? "on or before" : "before", e: f.earliest || "" };
      const text = parts.head + " " + (f.variant === "first" ? parts.first : parts.second);
      const p = ctx.segmentsNode("p", Core.fillSegments(text, values));
      p.setAttribute("data-message", m132.id);
      p.setAttribute("data-variant", f.variant);
      return p;
    }

    function tableNode(res) {
      const t = h("table", { class: "s1-table", id: "s1-tbl-resolved" }, [h("caption", { text: fill(x.table_caption, { day: res.day }) })]);
      t.appendChild(h("thead", {}, [h("tr", {}, x.headers.map(function (c) { return h("th", { scope: "col", text: fill(c, { day: res.day }) }); }))]));
      const tb = h("tbody");
      res.rows.forEach(function (r) {
        tb.appendChild(h("tr", { "data-match": r.match }, [
          h("th", { scope: "row", text: r.resource }), h("td", { text: r.release === null ? x.none : r.release }), h("td", { text: x.match[r.match] }),
          h("td", { text: r.gap === null ? x.not_applicable : grouped(r.gap) }), h("td", { text: fill(x.means[r.means], { date: r.first || "" }) })
        ]));
      });
      t.appendChild(tb);
      return h("div", { class: "s1-scroll", role: "region", "aria-label": t.firstChild.textContent, tabindex: "0" }, [t]);
    }

    function show(res) {
      slot.textContent = "";
      if (res.kind === "latest") {
        slot.appendChild(para(fill(x.mode_template, { mode: x.modes.current }), "s1-lede"));
        slot.appendChild(para(x.latest_text));
        ctx.say(fill(x.mode_template, { mode: x.modes.current }));
        return;
      }
      if (res.kind === "refused") {
        slot.appendChild(h("h3", { text: x.refused_heading }));
        res.refusals.forEach(function (f) { slot.appendChild(refusalNode(res, f)); });
        slot.appendChild(para(x.resolve_text));
        slot.appendChild(h("div", { class: "s1-actions" }, [ctx.inertButton(x.start_refused, "start-refused")]));
        slot.appendChild(chooseAnother());
        slot.appendChild(para(x.nothing_started, "s1-note"));
        ctx.say(x.refused_heading);
        return;
      }
      const head = fill(x.mode_template, { mode: x.modes[res.mode] });
      slot.appendChild(para(head + " " + x.replay_possible + " " + x.weakest, "s1-lede"));
      slot.appendChild(tableNode(res));
      if (res.mode === "approximate") slot.appendChild(para(x.direction_stale));
      slot.appendChild(h("div", { class: "s1-actions" }, [ctx.inertButton(fill(res.mode === "approximate" ? x.start_approximate : x.start_exact, { day: res.day }), "start-resolved")]));
      slot.appendChild(chooseAnother());
      slot.appendChild(para(x.nothing_started, "s1-note"));
      ctx.say(head);
    }

    check.addEventListener("click", function () {
      clearInvalid();
      const res = resolve(x, { mode: chosen(modeRadios), day: dayInput.value.trim(), rule: chosen(ruleRadios), approx: approx.checked });
      if (res.kind === "invalid") {
        slot.textContent = "";
        const field = res.field === "day" ? dayInput : ruleSet;
        field.setAttribute("aria-invalid", "true");
        ctx.say(res.field === "day" ? doc.getElementById("s1-day-hint").textContent : ruleSet.querySelector("p").textContent);  // the field's own hint is the reason
        (res.field === "day" ? dayInput : ruleRadios[0]).focus();
        return;
      }
      show(res);
    });
    ctx.setOpen = setOpen;
  }

  function start() { return Core.boot("asof", { afterRender: wire }); }
  Core.autoBoot("asof", { afterRender: wire });

  return { parseDay: parseDay, dayNumber: dayNumber, daysBetween: daysBetween, variants: variants, resolve: resolve, grouped: grouped, start: start };
});
