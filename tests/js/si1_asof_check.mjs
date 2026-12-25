// Tests of the as-of control preview (web/si1_asof.html, web/js/si1_asof.js; IMP100, task SI1-T08; screen SC09).
// Run: GENOARCH_JSDOM_PREFIX=<folder with node_modules/jsdom> node --test tests/js/si1_asof_check.mjs      Every case is SYNTHETIC, not a real person.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import path from "node:path";
import fs from "node:fs";
import { JSDOM, root, bootPage, canaryTour } from "./si1_harness.mjs";

const require = createRequire(import.meta.url);
const Core = require(path.join(root, "web", "js", "si1_core.js"));
globalThis.GenoarchSi1Core = Core;
const Asof = require(path.join(root, "web", "js", "si1_asof.js"));
const SRC = JSON.parse(fs.readFileSync(path.join(root, "web", "data", "si1_asof.synthetic.json"), "utf8"));
const X = SRC.extra;
const maybe = JSDOM ? test : (name) => test(name, { skip: "jsdom not found (set GENOARCH_JSDOM_PREFIX)" }, () => {});
const REG = JSON.parse(fs.readFileSync(path.join(root, "web", "data", "si1_asof.synthetic.json"), "utf8")).messages_used;
const IN = (o) => ({ mode: "day", day: "2024-06-01", rule: "onorbefore", approx: true, ...o });
const names = (r) => r.rows.map((z) => [z.resource, z.release, z.match, z.gap]);

test("typed days: exactly year-month-day, real calendar days only", () => {
  for (const ok of ["2024-06-01", "2024-02-29", "2000-02-29", "0001-01-01", "2026-12-23"]) assert.equal(Asof.parseDay(ok).iso, ok, ok);
  for (const bad of ["2023-02-29", "1900-02-29", "2024-13-01", "2024-00-10", "2024-06-00", "2024-06-31", "2024-6-1", "20240601", " 2024-06-01", "2024-06-01 ", "01-06-2024", "2024/06/01", "", "tomorrow", "0000-01-01"]) assert.equal(Asof.parseDay(bad), null, JSON.stringify(bad));
});

test("whole days between two days, from the calendar alone: the worked example of the wireframe and the leap rules", () => {
  assert.equal(Asof.daysBetween("2024-04-26", "2024-06-01"), 36);
  assert.equal(Asof.daysBetween("2024-04-19", "2024-06-01"), 43);
  assert.equal(Asof.daysBetween("2013-12-31", "2024-06-01"), 3805);
  assert.equal(Asof.daysBetween("2024-06-01", "2024-06-01"), 0);
  assert.equal(Asof.daysBetween("2024-02-28", "2024-03-01"), 2);
  assert.equal(Asof.daysBetween("2023-02-28", "2023-03-01"), 1);
  assert.equal(Asof.daysBetween("1900-02-28", "1900-03-01"), 1);
  assert.equal(Asof.daysBetween("2000-02-28", "2000-03-01"), 2);
  assert.equal(Asof.daysBetween("2024-06-01", "2024-04-26"), -36);
  assert.equal(Asof.grouped(3805), "3,805");
  assert.equal(Asof.grouped(36), "36");
  assert.equal(Asof.grouped(1234567), "1,234,567");
});

test("the register text ASOF_NO_SNAPSHOT splits into its head and its two endings", () => {
  const text = "Head sentence {a}. [First ending {b}.] or [{c} second ending.]";
  assert.deepEqual(Asof.variants(text), { head: "Head sentence {a}.", first: "First ending {b}.", second: "{c} second ending." });
  assert.equal(Asof.variants("No endings here."), null);
  assert.equal(Asof.variants("Only [one] ending."), null);
  assert.deepEqual(REG, ["SI1-M132", "SI1-M133"]);
});

test("the stand-in resolver: latest releases need no day; a day must be real and not in the future; the rule must be chosen (it has no default)", () => {
  assert.deepEqual(Asof.resolve(X, { mode: "latest" }), { kind: "latest", mode: "current" });
  assert.deepEqual(Asof.resolve(X, IN({ day: "2026-12-23" })).kind, "usable");  // today itself is allowed
  for (const day of ["2026-12-24", "2027-01-01", "2024-02-30", "", "soon"]) assert.deepEqual(Asof.resolve(X, IN({ day })), { kind: "invalid", field: "day" }, day);
  for (const rule of ["", "default", undefined, "ONORBEFORE"]) assert.deepEqual(Asof.resolve(X, IN({ rule })), { kind: "invalid", field: "rule" }, String(rule));
});

test("the worked example: 2024-06-01 resolves to the wireframe's table under either rule, approximate because of the replaced file", () => {
  for (const rule of ["onorbefore", "before"]) {
    const r = Asof.resolve(X, IN({ rule }));
    assert.equal(r.kind, "usable");
    assert.equal(r.mode, "approximate");
    assert.deepEqual(names(r), [["HPO ontology", "v2024-04-26", "exact", 36], ["HPO annotations", "v2024-04-26", "exact", 36], ["gnomAD", "v4.1, 2024-04-19", "exact", 43],
      ["Genome-build chain", "replaced file, 2013-12-31", "approximate", 3805], ["GenCC (optional)", null, "left_out", null]]);
    assert.deepEqual(r.rows.map((z) => z.means), ["first", "same", "same", "approximate", "left_out"]);
    assert.equal(r.rows[4].first, "2026-12-23");
  }
});

test("the rule decides on the day itself: a release published on the chosen day counts only under on-or-before", () => {
  const on = Asof.resolve(X, IN({ day: "2024-04-26", rule: "onorbefore" }));
  assert.equal(on.kind, "usable");
  assert.deepEqual(on.rows[0].gap, 0);
  const before = Asof.resolve(X, IN({ day: "2024-04-26", rule: "before" }));
  assert.equal(before.kind, "refused");
  assert.deepEqual(before.refusals.map((f) => [f.resource, f.variant, f.earliest]), [["HPO ontology", "first", "2024-04-26"], ["HPO annotations", "first", "2024-04-26"]]);
  const today = Asof.resolve(X, IN({ day: "2026-12-23", rule: "before" }));
  assert.equal(today.rows[4].match, "left_out");  // the optional resource released on the chosen day does not count under strictly before
  assert.equal(Asof.resolve(X, IN({ day: "2026-12-23", rule: "onorbefore" })).rows[4].match, "exact");
});

test("refusals: no release held for that day, or a resource that keeps no dated history without the approximate choice; nothing is substituted", () => {
  const off = Asof.resolve(X, IN({ approx: false }));
  assert.equal(off.kind, "refused");
  assert.deepEqual(off.refusals, [{ resource: "Genome-build chain", variant: "second" }]);
  const old = Asof.resolve(X, IN({ day: "2012-01-01" }));
  assert.equal(old.kind, "refused");
  assert.deepEqual(old.refusals.map((f) => [f.resource, f.variant, f.earliest]),
    [["HPO ontology", "first", "2024-04-26"], ["HPO annotations", "first", "2024-04-26"], ["gnomAD", "first", "2024-04-19"], ["Genome-build chain", "first", "2013-12-31"]]);
  assert.ok(old.refusals.every((f) => f.resource !== "GenCC (optional)"));  // an optional resource is left out, never a reason to refuse
  assert.equal(old.rows, undefined);
});

test("mode is the weakest pin: without the replaced file every row is exact, and the mode is exact", () => {
  const y = JSON.parse(JSON.stringify(X));
  y.resources = y.resources.filter((r) => r.kind !== "replaced");
  const r = Asof.resolve(y, IN({ approx: false }));
  assert.equal(r.kind, "usable");
  assert.equal(r.mode, "exact");
});

function type(w, el, v) { el.value = v; el.dispatchEvent(new w.Event("input", { bubbles: true })); }
function pick(w, doc, id) { const e = doc.getElementById(id); e.checked = true; e.dispatchEvent(new w.Event("change", { bubbles: true })); }
function openPast(w, doc) {
  doc.getElementById("s1-change").click();
  pick(w, doc, "s1-asof-mode-day");
}

maybe("the page starts closed on latest releases, with no rule chosen and the approximate box unticked; Change opens it and Cancel closes it", async () => {
  const { w, doc, result, log, close } = await bootPage("asof");
  assert.equal(result.ok, true, JSON.stringify(result.errors));
  assert.equal(doc.querySelector("h1").textContent, "As-of control");
  const change = doc.getElementById("s1-change");
  assert.equal(change.textContent, "Change");
  assert.equal(change.getAttribute("aria-label"), "Knowledge as of: latest releases. Change.");
  assert.ok(change.getAttribute("aria-label").includes(change.textContent));  // the name contains the visible label
  assert.equal(change.getAttribute("aria-expanded"), "false");
  const panel = doc.getElementById("s1-panel");
  assert.equal(panel.hidden, true);
  assert.deepEqual([doc.getElementById("s1-asof-mode-latest").checked, doc.getElementById("s1-asof-mode-day").checked], [true, false]);
  assert.deepEqual([...doc.querySelectorAll("input[name=asof-rule]")].map((r) => r.checked), [false, false]);  // no preselected rule: an owner decision
  assert.equal(doc.getElementById("s1-approx").checked, false);
  assert.equal(doc.getElementById("s1-day").disabled, true);
  assert.equal(doc.getElementById("s1-slot-result").textContent, "");
  change.click();
  assert.equal(panel.hidden, false);
  assert.equal(change.getAttribute("aria-expanded"), "true");
  assert.equal(doc.activeElement.id, "s1-asof-mode-latest");
  doc.getElementById("s1-cancel").click();
  assert.equal(panel.hidden, true);
  assert.equal(doc.activeElement, change);
  assert.deepEqual([log.net, log.storage, log.console, log.opened, log.timers], [[], [], [], [], []]);
  close();
});

maybe("checking the worked example shows the wireframe's table and an inert button that says what will happen; nothing starts", async () => {
  const { w, doc, log, close } = await bootPage("asof");
  openPast(w, doc);
  assert.equal(doc.getElementById("s1-day").disabled, false);
  type(w, doc.getElementById("s1-day"), "2024-06-01");
  pick(w, doc, "s1-asof-rule-before");
  doc.getElementById("s1-approx").click();
  doc.getElementById("s1-check").click();
  const slot = doc.getElementById("s1-slot-result");
  assert.equal(slot.getAttribute("role"), "group");
  assert.equal(slot.firstElementChild.textContent, "Run mode: approximate. Replay is possible. The weakest required resource sets the mode.");
  const t = doc.getElementById("s1-tbl-resolved");
  assert.equal(t.querySelector("caption").textContent, "Releases that would be used for 2024-06-01");
  assert.deepEqual([...t.querySelectorAll("thead th")].map((c) => c.textContent), ["Resource", "Release used", "Match", "Days before 2024-06-01", "What it means"]);
  const rows = [...t.querySelectorAll("tbody tr")].map((r) => [...r.children].map((c) => c.textContent));
  assert.deepEqual(rows, [
    ["HPO ontology", "v2024-04-26", "Exact", "36", "The publisher's release list is complete, so this was the newest release that day."],
    ["HPO annotations", "v2024-04-26", "Exact", "36", "As above."],
    ["gnomAD", "v4.1, 2024-04-19", "Exact", "43", "As above."],
    ["Genome-build chain", "replaced file, 2013-12-31", "Approximate: may not be what was current", "3,805", "The source keeps only its latest files, so another chain may have been current in between. Direction: stale."],
    ["GenCC (optional)", "none", "Left out", "not applicable", "Its first held release is dated 2026-12-23, after the chosen day. The step runs without it and says so."]]);
  assert.equal(t.closest(".s1-scroll").getAttribute("aria-label"), "Releases that would be used for 2024-06-01");
  assert.ok(slot.textContent.includes("Stale: the release used may not be the one that was current on that day."));
  const start = doc.getElementById("s1-start-resolved");
  assert.equal(start.getAttribute("aria-disabled"), "true");
  assert.ok(start.textContent.startsWith("Start run as of 2024-06-01, labelled approximate"));
  start.click();
  assert.equal(doc.getElementById("s1-live").textContent, Core.PREVIEW.inert);
  assert.ok(slot.textContent.includes("Nothing started yet."));
  assert.deepEqual([log.net, log.storage, log.console, log.opened, log.timers], [[], [], [], [], []]);
  close();
});

maybe("an unchosen rule or an unusable day stops the check, marks the field and gives the field's own hint as the reason", async () => {
  const { w, doc, close } = await bootPage("asof");
  openPast(w, doc);
  const slot = doc.getElementById("s1-slot-result");
  type(w, doc.getElementById("s1-day"), "2024-06-01");
  doc.getElementById("s1-check").click();  // rule not chosen
  assert.equal(doc.getElementById("s1-asof-rule").getAttribute("aria-invalid"), "true");
  assert.equal(doc.getElementById("s1-asof-rule").getAttribute("role"), "radiogroup");
  assert.equal(doc.activeElement.id, "s1-asof-rule-onorbefore");
  assert.equal(slot.textContent, "");
  assert.ok(doc.getElementById("s1-live").textContent.startsWith("Strictly before is the rule the reference-data checks use"));
  pick(w, doc, "s1-asof-rule-onorbefore");
  for (const bad of ["2026-12-24", "2024-02-30", "", "1 June 2024"]) {
    type(w, doc.getElementById("s1-day"), bad);
    doc.getElementById("s1-check").click();
    assert.equal(doc.getElementById("s1-day").getAttribute("aria-invalid"), "true", bad);
    assert.equal(doc.getElementById("s1-asof-rule").hasAttribute("aria-invalid"), false);
    assert.equal(doc.activeElement.id, "s1-day");
    assert.equal(slot.textContent, "", bad);
    assert.ok(doc.getElementById("s1-live").textContent.startsWith("Type the day as 2024-06-01. Days in the future are not accepted."));
  }
  type(w, doc.getElementById("s1-day"), "2024-06-01");
  doc.getElementById("s1-approx").click();
  doc.getElementById("s1-check").click();
  assert.equal(doc.getElementById("s1-day").hasAttribute("aria-invalid"), false);
  assert.ok(slot.textContent.startsWith("Run mode:"));
  close();
});

maybe("a refused day shows the register text word for word with its values, the right ending for each resource, what would resolve it and an inert start", async () => {
  const { w, doc, close } = await bootPage("asof");
  openPast(w, doc);
  type(w, doc.getElementById("s1-day"), "2012-01-01");
  pick(w, doc, "s1-asof-rule-onorbefore");
  doc.getElementById("s1-check").click();
  const slot = doc.getElementById("s1-slot-result");
  assert.equal(slot.querySelector("h3").textContent, "This day cannot be used");
  assert.equal(doc.getElementById("s1-tbl-resolved"), null);
  const ps = [...slot.querySelectorAll("[data-message=SI1-M132]")];
  assert.equal(ps.length, 4);
  const head = (n) => `This run cannot be reproduced as of 2012-01-01: no release of ${n} dated on or before that day is held, so nothing was substituted.`;
  assert.equal(ps[0].textContent, head("HPO ontology") + " The earliest held release is dated 2024-04-26; choose that date or later, or supply an archived copy of HPO ontology released before it.");
  assert.equal(ps[2].textContent, head("gnomAD") + " The earliest held release is dated 2024-04-19; choose that date or later, or supply an archived copy of gnomAD released before it.");
  assert.equal(ps[3].getAttribute("data-variant"), "second");  // the approximate box is off: the replaced file has no dated history to offer
  assert.equal(ps[3].textContent, head("Genome-build chain") + " Genome-build chain keeps no dated history; use a resource that does, or run without an as-of date.");
  doc.getElementById("s1-approx").click();
  doc.getElementById("s1-check").click();
  const withApprox = [...slot.querySelectorAll("[data-message=SI1-M132]")];
  assert.equal(withApprox[3].getAttribute("data-variant"), "first");  // ticked: the file is held, but it is dated after the chosen day
  assert.ok(withApprox[3].textContent.endsWith("The earliest held release is dated 2013-12-31; choose that date or later, or supply an archived copy of Genome-build chain released before it."));
  doc.getElementById("s1-approx").click();
  doc.getElementById("s1-check").click();
  assert.ok(slot.textContent.includes("What would resolve it: a day at or after the earliest held release; an archived copy whose hash matches a known release; or running without an as-of day."));
  assert.equal(doc.getElementById("s1-start-refused").getAttribute("aria-disabled"), "true");
  assert.ok(doc.getElementById("s1-start-refused").textContent.startsWith("Start run"));
  // strictly before changes the words of the rule, and an off approximate box gives the other ending for the replaced file
  type(w, doc.getElementById("s1-day"), "2024-06-01");
  pick(w, doc, "s1-asof-rule-before");
  doc.getElementById("s1-check").click();
  const one = [...slot.querySelectorAll("[data-message=SI1-M132]")];
  assert.equal(one.length, 1);
  assert.equal(one[0].getAttribute("data-variant"), "second");
  assert.equal(one[0].textContent, "This run cannot be reproduced as of 2024-06-01: no release of Genome-build chain dated before that day is held, so nothing was substituted. Genome-build chain keeps no dated history; use a resource that does, or run without an as-of date.");
  // Choose another day clears the answer and goes to the day field
  [...slot.querySelectorAll("button")].filter((b) => b.textContent === "Choose another day")[0].click();
  assert.equal(slot.textContent, "");
  assert.equal(doc.activeElement.id, "s1-day");
  close();
});

maybe("latest releases need no day; the stored-run refusal prints the register text with its invented values", async () => {
  const { w, doc, close } = await bootPage("asof");
  doc.getElementById("s1-change").click();
  doc.getElementById("s1-check").click();
  const slot = doc.getElementById("s1-slot-result");
  assert.equal(slot.firstElementChild.textContent, "Run mode: current.");
  assert.ok(slot.textContent.includes("Every pin is the newest release held. Gap in days is shown on each step."));
  const m = doc.querySelector("[data-message=SI1-M133]");
  assert.equal(m.textContent, "This stored run cannot be re-run exactly. ExampleDB release R12 is no longer available from its publisher and no copy is held. The stored result is unchanged. Supply a file whose SHA-256 starts 0f3a9c51d2e7, or accept a new run on the nearest release, labelled approximate.");
  assert.ok(doc.getElementById("s1-sec-replay").textContent.includes("ExampleDB, its release and the hash prefix are invented."));
  assert.deepEqual([...doc.querySelectorAll("#s1-sec-after li")].length, 5);
  close();
});

maybe("an exact outcome (data without the replaced file) says exact and offers the plain start button", async () => {
  const first = await bootPage("asof");
  const data = JSON.parse(JSON.stringify(first.w.GenoarchSi1Data.asof));
  first.close();
  data.extra.resources = data.extra.resources.filter((r) => r.kind !== "replaced");
  const { w, doc, close } = await bootPage("asof", { data });
  openPast(w, doc);
  type(w, doc.getElementById("s1-day"), "2024-06-01");
  pick(w, doc, "s1-asof-rule-onorbefore");
  doc.getElementById("s1-check").click();
  const slot = doc.getElementById("s1-slot-result");
  assert.equal(slot.firstElementChild.textContent, "Run mode: exact. Replay is possible. The weakest required resource sets the mode.");
  assert.ok(!slot.textContent.includes("Stale:"));
  assert.ok(doc.getElementById("s1-start-resolved").textContent.startsWith("Start run as of 2024-06-01 "));
  assert.ok(!doc.getElementById("s1-start-resolved").textContent.includes("labelled approximate"));
  close();
});

maybe("canary: nothing typed leaves the page; every control is reachable by keyboard; tables have captions and row headers", async () => {
  const { w, doc, log, close } = await bootPage("asof");
  doc.getElementById("s1-change").click();
  assert.deepEqual(canaryTour(w, doc, log), []);
  for (const el of doc.querySelectorAll("button, input, a[href]")) assert.notEqual(el.getAttribute("tabindex"), "-1", el.id);
  assert.equal(doc.querySelectorAll("label[for]").length, doc.querySelectorAll("input").length);
  close();
});

maybe("auto start-up and missing data", async () => {
  const a = await bootPage("asof", { auto: true });
  assert.equal(a.doc.querySelector("h1").textContent, "As-of control");
  assert.ok(a.doc.getElementById("s1-check"));
  a.close();
  const b = await bootPage("asof", { auto: true, noData: true });
  assert.equal(b.doc.getElementById("s1-body").textContent, Core.PREVIEW.start_failed);
  b.close();
});
