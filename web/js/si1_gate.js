/* Genoarch SI1 gate preview (IMP100, spec SI1 section 2 screens SC02 sign-in, SC03 terms, SC04 case limits; task SI1-T03).
 *
 * Research use only. The page is connected to nothing: no sign-in, no terms record, no attestation and no case exists behind it. Every binding act of the gate
 * (accept the terms, attest) is its own human click in the full design, with no preset, script, key or accept-all. Here the buttons that stand for those acts do
 * nothing but say so, and no line of this file ticks a box, picks an answer or presses a button for the visitor.
 * The completeness rules below are this preview's reading of the wireframe and the spec: part 1 needs a data class, part 2 a basis, a reference of letters, digits
 * and dashes only and two dates in year-month-day order, part 3 all five flags answered (unknown counts as answered), part 4 at least one limit, part 5 is always on,
 * part 6 follows once parts 1 to 4 are done, part 7 is the ticked statement. They are UNVERIFIED against the governance specs, which this page does not read.
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchSi1Gate = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const Core = root.GenoarchSi1Core || (typeof require === "function" ? require("./si1_core.js") : null);
  const PARTS = 7;
  const REFERENCE_RX = /^[A-Za-z0-9-]+$/;
  const DATE_RX = /^(\d{4})-(\d{2})-(\d{2})$/;
  const FLAGS = ["sharing", "recontact", "linkage", "return", "familial"];
  const LIMITS = ["limit_general", "limit_health", "limit_disease", "limit_nonprofit"];

  function isIsoDate(s) {
    const m = DATE_RX.exec(String(s));
    if (!m) return false;
    const y = Number(m[1]), mo = Number(m[2]), d = Number(m[3]);
    if (mo < 1 || mo > 12 || d < 1) return false;
    const days = [31, (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0 ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    return d <= days[mo - 1];
  }

  // form: {dataClass, basis, reference, validFrom, validTo, flags: {name: answer or ""}, limits: {id: bool}, attested: bool}. Returns seven booleans, part 1 first.
  function partsComplete(form) {
    const f = form || {};
    const p = [];
    p[0] = ["c0", "c1", "c2", "c3"].indexOf(f.dataClass) >= 0;
    p[1] = !!f.basis && REFERENCE_RX.test(String(f.reference || "")) && isIsoDate(f.validFrom) && isIsoDate(f.validTo) && String(f.validFrom) <= String(f.validTo);
    p[2] = FLAGS.every(function (n) { return ["yes", "no", "unknown", "na"].indexOf((f.flags || {})[n]) >= 0; });
    p[3] = LIMITS.some(function (id) { return !!(f.limits || {})[id]; });
    p[4] = true;
    p[5] = p[0] && p[1] && p[2] && p[3];
    p[6] = !!f.attested;
    return p;
  }

  function completeCount(parts) { return parts.filter(Boolean).length; }
  function attestReady(parts) { return parts.slice(0, 6).every(Boolean); }
  function firstIncomplete(parts) { for (let i = 0; i < 6; i++) if (!parts[i]) return i + 1; return 0; }
  function fillN(text, n) { return text.split("{n}").join(String(n)); }

  function readForm(ctx) {
    const els = ctx.els;
    const radio = function (name) { const r = (els["radios:" + name] || []).filter(function (x) { return x.checked; })[0]; return r ? r.value : ""; };
    const flags = {};
    FLAGS.forEach(function (n) { flags[n] = radio("flag_" + n); });
    const limits = {};
    LIMITS.forEach(function (id) { limits[id] = !!els["control:" + id].checked; });
    return {
      dataClass: radio("data_class"), basis: els["control:basis"].value, reference: els["control:reference"].value, validFrom: els["control:valid_from"].value, validTo: els["control:valid_to"].value,
      flags: flags, limits: limits, attested: !!els["control:attest_ack"].checked
    };
  }

  function wire(ctx) {
    const x = ctx.data.extra;
    const count = ctx.els["slot:count"];
    const reason = ctx.els["slot:reason"];
    const attest = ctx.els["control:attest"];
    let ready = false;
    let why = "";
    function refresh() {
      const parts = partsComplete(readForm(ctx));
      count.textContent = fillN(x.count_line.text, completeCount(parts));
      const first = firstIncomplete(parts);
      ready = attestReady(parts);
      why = first === 0 ? "" : fillN(first === 1 ? x.incomplete_first.text : x.incomplete_other.text, first);
      reason.textContent = why;
      if (ready) attest.removeAttribute("aria-disabled"); else attest.setAttribute("aria-disabled", "true");
      return { parts: parts, ready: ready, why: why };
    }
    attest.addEventListener("click", function () { if (!ready && why) ctx.say(why); });
    ctx.doc.getElementById("s1-main").addEventListener("input", refresh);
    ctx.doc.getElementById("s1-main").addEventListener("change", refresh);
    ctx.refresh = refresh;
    refresh();
  }

  function start() { return Core.boot("gate", { afterRender: wire }); }
  Core.autoBoot("gate", { afterRender: wire });

  return { PARTS: PARTS, FLAGS: FLAGS, LIMITS: LIMITS, REFERENCE_RX: REFERENCE_RX, isIsoDate: isIsoDate, partsComplete: partsComplete, completeCount: completeCount, attestReady: attestReady, firstIncomplete: firstIncomplete, start: start };
});
