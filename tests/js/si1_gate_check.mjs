// Tests of the gate preview (web/si1_gate.html, web/js/si1_gate.js; IMP100, task SI1-T03; screens SC02 sign-in, SC03 terms, SC04 case limits).
// Run: GENOARCH_JSDOM_PREFIX=<folder with node_modules/jsdom> node --test tests/js/si1_gate_check.mjs      Every case is SYNTHETIC, not a real person.
// The test plays the person: it is the only place where a box is ticked or a button pressed. The page itself must never do either (binding acts stay human clicks).
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import path from "node:path";
import { JSDOM, root, bootPage, canaryTour, type, visibleText } from "./si1_harness.mjs";

const require = createRequire(import.meta.url);
const Core = require(path.join(root, "web", "js", "si1_core.js"));
globalThis.GenoarchSi1Core = Core;
const Gate = require(path.join(root, "web", "js", "si1_gate.js"));
const maybe = JSDOM ? test : (name) => test(name, { skip: "jsdom not found (set GENOARCH_JSDOM_PREFIX)" }, () => {});

const FULL = () => ({ dataClass: "c0", basis: "synthetic", reference: "SYN-REF-001", validFrom: "2026-01-01", validTo: "2026-12-31", flags: { sharing: "no", recontact: "unknown", linkage: "na", return: "no", familial: "yes" }, limits: { limit_general: true }, attested: false });

test("isIsoDate accepts real calendar days in year-month-day order and nothing else", () => {
  for (const ok of ["2026-12-25", "2024-02-29", "2000-02-29", "1999-01-31"]) assert.equal(Gate.isIsoDate(ok), true, ok);
  for (const no of ["2026-13-01", "2026-00-10", "2026-02-30", "2023-02-29", "1900-02-29", "26-12-25", "2026/12/25", "2026-1-5", "", "2026-12-25 ", "x"]) assert.equal(Gate.isIsoDate(no), false, no);
});

test("each part has its rule and a negative case", () => {
  const p = (mutate) => { const f = FULL(); mutate(f); return Gate.partsComplete(f); };
  assert.deepEqual(Gate.partsComplete(FULL()), [true, true, true, true, true, true, false]);
  assert.deepEqual(Gate.partsComplete({}), [false, false, false, false, true, false, false]);
  assert.equal(p((f) => { f.dataClass = ""; })[0], false);
  assert.equal(p((f) => { f.dataClass = "c9"; })[0], false);
  assert.equal(p((f) => { f.basis = ""; })[1], false);
  for (const ref of ["", "has space", "under_score", "dot.dot", "ünï"]) assert.equal(p((f) => { f.reference = ref; })[1], false, ref);
  assert.equal(p((f) => { f.reference = "A-1"; })[1], true);
  assert.equal(p((f) => { f.validFrom = "2026-12-31"; f.validTo = "2026-01-01"; })[1], false);
  assert.equal(p((f) => { f.validFrom = "2026-12-31"; f.validTo = "2026-12-31"; })[1], true);
  assert.equal(p((f) => { f.validTo = "soon"; })[1], false);
  assert.equal(p((f) => { f.flags.sharing = ""; })[2], false);
  assert.equal(p((f) => { f.flags.familial = "maybe"; })[2], false);
  assert.equal(p((f) => { Object.keys(f.flags).forEach((k) => { f.flags[k] = "unknown"; }); })[2], true);  // unknown is an answer
  assert.equal(p((f) => { f.limits = {}; })[3], false);
  assert.equal(p((f) => { f.limits = { limit_general: false, limit_health: false }; })[3], false);
  assert.equal(p((f) => { f.limits = { limit_nonprofit: true }; })[3], true);
  assert.equal(p((f) => { f.dataClass = ""; })[5], false);  // part 6 follows parts 1 to 4
  assert.equal(p((f) => { f.limits = {}; })[5], false);
  assert.equal(p((f) => { f.flags.sharing = ""; })[5], false);
  assert.equal(p((f) => { f.basis = ""; })[5], false);
  assert.equal(p((f) => { f.attested = true; })[6], true);
});

test("the attest button needs parts 1 to 6 and never part 7; the first open part is named", () => {
  const T = true, F = false;
  assert.equal(Gate.attestReady([T, T, T, T, T, T, F]), true);
  assert.equal(Gate.attestReady([T, T, T, T, T, T, T]), true);
  for (let i = 0; i < 6; i++) { const a = [T, T, T, T, T, T, T]; a[i] = F; assert.equal(Gate.attestReady(a), false, "part " + (i + 1)); }
  assert.equal(Gate.firstIncomplete([F, F, T, T, T, T, F]), 1);
  assert.equal(Gate.firstIncomplete([T, F, F, T, T, T, F]), 2);
  assert.equal(Gate.firstIncomplete([T, T, T, T, T, T, F]), 0);
  assert.equal(Gate.completeCount([T, F, T, F, T, F, F]), 3);
});

test("script source never ticks, picks or presses anything for the visitor", async () => {
  const fs = await import("node:fs");
  const src = fs.readFileSync(path.join(root, "web", "js", "si1_gate.js"), "utf8");
  assert.ok(!/\.checked\s*=[^=]/.test(src) && !/\.click\s*\(/.test(src) && !/dispatchEvent/.test(src) && !/\.value\s*=[^=]/.test(src));
});

maybe("the page boots with nothing chosen, nothing ticked and every binding button off", async () => {
  const { doc, log, result, close } = await bootPage("gate");
  assert.equal(result.ok, true, JSON.stringify(result.errors));
  assert.equal(doc.querySelector("h1").textContent, "Before you start");
  assert.deepEqual([...doc.querySelectorAll("#s1-body h2")].map((h) => h.textContent), ["1. Research use only", "2. Sign in", "3. Terms of use", "4. What this case may be used for"]);
  assert.deepEqual([...doc.querySelectorAll("#s1-sec-limits h3")].map((h) => h.textContent.slice(0, 7)), ["Part 1.", "Part 2.", "Part 3.", "Part 4.", "Part 5.", "Part 6.", "Part 7."]);
  assert.equal([...doc.querySelectorAll("input[type=checkbox], input[type=radio]")].filter((x) => x.checked).length, 0);
  assert.equal(doc.getElementById("s1-terms_ack").checked, false);
  assert.equal(doc.getElementById("s1-attest_ack").checked, false);
  for (const id of ["accept", "attest", "continue", "signin_email", "signin_google", "signin_github", "signin_orcid", "signin_cilogon"]) {
    const b = doc.getElementById("s1-" + id);
    assert.equal(b.getAttribute("aria-disabled"), "true", id);
    assert.ok(b.textContent.includes("(not connected)"), id);
  }
  assert.equal(doc.getElementById("s1-slot-count").textContent, "Governance record: draft. 1 of 7 parts complete. The data-use gate for this case is closed until part 7 is done.");
  assert.equal(doc.getElementById("s1-slot-reason").textContent, "Part 1 is not complete: choose a data class to continue.");
  assert.equal(doc.querySelector("#s1-sec-signin input[type=text]"), null);  // no address is asked for
  assert.equal(doc.getElementById("s1-live").textContent.startsWith("Loaded."), true);
  assert.deepEqual([log.net, log.storage, log.console, log.opened, log.timers], [[], [], [], [], []]);
  close();
});

maybe("the register messages of the gate are on the page word for word, with their synthetic values marked", async () => {
  const { doc, close } = await bootPage("gate");
  const at = (id) => doc.querySelector(`[data-message="${id}"]`).textContent;
  assert.equal(at("SI1-M116"), "This action must be done by you in a signed-in browser session, not by a script or key.");
  assert.equal(at("SI1-M115"), "This action needs a second sign-in factor. Verify it and try again.");
  assert.equal(at("SI1-M160"), "This deployment cannot yet take cases or sign-ups from Exampleland (synthetic). The browser-only term tool needs no account.");
  assert.equal(at("SI1-M139"), "The terms changed on 2026-12-01. Read and accept version 2026-12 yourself to continue; no run was started.");
  assert.equal(at("SI1-M106"), "This would send data beyond what you allowed. Nothing was sent.");
  assert.equal(at("SI1-M110"), "This needs your attestation in this session.");
  assert.equal(at("SI1-M111"), "A person must decide this. Paused.");
  assert.equal(doc.querySelectorAll('[data-message="SI1-M160"] .s1-syn').length, 1);
  close();
});

maybe("a person fills the form: the count, the reason and the attest button follow, and pressing Accept or Attest records nothing", async () => {
  const { w, doc, log, result, close } = await bootPage("gate");
  const $ = (id) => doc.getElementById("s1-" + id);
  const count = () => $("slot-count").textContent.match(/(\d) of 7/)[1];
  const reason = () => $("slot-reason").textContent;
  const attestOn = () => $("attest").getAttribute("aria-disabled") !== "true";
  $("data_class-c0").click();
  assert.equal(count(), "2");  // part 1 and part 5
  assert.equal(reason(), "Part 2 is not complete");
  type(w, $("basis"), "synthetic");
  type(w, $("reference"), "SYN-REF-001");
  type(w, $("valid_from"), "2026-01-01");
  assert.equal(reason(), "Part 2 is not complete");
  type(w, $("valid_to"), "2025-12-31");
  assert.equal(reason(), "Part 2 is not complete");  // end before start
  type(w, $("valid_to"), "2026-12-31");
  assert.equal(count(), "3");
  assert.equal(reason(), "Part 3 is not complete");
  for (const n of ["sharing", "recontact", "linkage", "return", "familial"]) doc.querySelector(`input[name=flag_${n}][value=unknown]`).click();
  assert.equal(reason(), "Part 4 is not complete");
  assert.equal(attestOn(), false);
  $("attest").click();  // a press while off says why
  assert.equal($("live").textContent, "Part 4 is not complete");
  $("limit_general").click();
  assert.equal(count(), "6");
  assert.equal(reason(), "");
  assert.equal(attestOn(), true);
  $("attest").click();  // a press while on records nothing either
  assert.equal($("live").textContent, Core.PREVIEW.inert);
  $("accept").click();
  assert.equal($("live").textContent, Core.PREVIEW.inert);
  assert.equal($("terms_ack").checked, false);  // pressing Accept never ticks the box
  $("attest_ack").click();
  assert.equal(count(), "7");
  $("limit_general").click();  // the person withdraws the only limit: part 4, part 6 and the button go back
  assert.equal(count(), "5");
  assert.equal(attestOn(), false);
  assert.equal(reason(), "Part 4 is not complete");
  assert.deepEqual([log.net, log.storage, log.console, log.opened, log.timers], [[], [], [], [], []]);
  assert.equal(w.location.href, "http://127.0.0.1:8123/si1_gate.html");
  assert.equal(result.ok, true);
  close();
});

maybe("canary: text typed into every field goes nowhere (no request, storage, console, window, cookie or address)", async () => {
  const { w, doc, log, close } = await bootPage("gate");
  assert.deepEqual(canaryTour(w, doc, log), []);
  assert.ok(!visibleText(doc).includes("undefined"));
  close();
});

maybe("the page's own start-up runs without help, and missing or broken data gives the could-not-start sentence", async () => {
  const a = await bootPage("gate", { auto: true });
  assert.equal(a.doc.querySelector("h1").textContent, "Before you start");
  a.close();
  const b = await bootPage("gate", { auto: true, noData: true });
  assert.equal(b.doc.getElementById("s1-body").textContent, Core.PREVIEW.start_failed);
  assert.equal(b.doc.querySelectorAll("h1").length, 0);
  b.close();
  const data = JSON.parse((await import("node:fs")).readFileSync(path.join(root, "web", "data", "si1_gate.synthetic.json"), "utf8"));
  data.synthetic_notice = "real person";
  const c = await bootPage("gate", { auto: true, data });
  assert.equal(c.doc.getElementById("s1-body").textContent, Core.PREVIEW.start_failed);
  c.close();
});

maybe("keyboard order: the skip link comes first, every control has a label, and every table has a caption and row headers", async () => {
  const { doc, close } = await bootPage("gate");
  const focusable = [...doc.querySelectorAll("a[href], button, input, select, [tabindex='0']")];
  assert.equal(focusable[0].getAttribute("href"), "#s1-main");
  for (const el of doc.querySelectorAll("#s1-body input, #s1-body select")) assert.ok(doc.querySelector(`label[for="${el.id}"]`), el.id);
  for (const t of doc.querySelectorAll("table")) { assert.ok(t.querySelector("caption")); assert.ok(t.querySelector("tbody th[scope=row]")); }
  for (const fs of doc.querySelectorAll("fieldset")) assert.ok(fs.querySelector("legend"), fs.id);
  assert.equal(doc.querySelectorAll("[tabindex]:not([tabindex='0']):not([tabindex='-1'])").length, 0);
  close();
});
