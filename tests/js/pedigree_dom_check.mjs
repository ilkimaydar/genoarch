// DOM tests for the pedigree form editor (IMP77), in jsdom. The real web/pedigree.html is booted with its own script; the network, storage, console and window.open are stubs that
// record every use. Run: GENOARCH_JSDOM_PREFIX=<folder that holds node_modules/jsdom> node --test tests/js/pedigree_dom_check.mjs   (see tests/js/conftest.py for how jsdom is found)
// Every family is made up (SYNTHETIC, not a real person); every mutation is made on a copy. Nothing here leaves this process.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const prefix = [process.env.GENOARCH_JSDOM_PREFIX, path.join(root, "tests", "js")].find((p) => p && fs.existsSync(path.join(p, "node_modules", "jsdom", "package.json")));
if (!prefix) { console.log("# SKIP: jsdom not found (set GENOARCH_JSDOM_PREFIX)"); process.exit(0); }
const { JSDOM } = createRequire(path.join(prefix, "x.js"))("jsdom");

// The page without its script tags (they only name files that the test loads itself). They are removed through the DOM, not with a pattern.
const HTML = (() => {
  const page = new JSDOM(fs.readFileSync(path.join(root, "web", "pedigree.html"), "utf8"));
  page.window.document.querySelectorAll("script").forEach((node) => node.remove());
  const html = page.serialize();
  page.window.close();
  return html;
})();
const MOD_JS = fs.readFileSync(path.join(root, "web", "js", "pedigree.js"), "utf8");
const P = createRequire(import.meta.url)(path.join(root, "web", "js", "pedigree.js"));

/* Boot the page. opts.settings: settings of initPage. opts.auto: use the module's own start-up. */
function boot(opts = {}) {
  const dom = new JSDOM(HTML, { url: "http://127.0.0.1:8123/pedigree.html", runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window;
  const log = { net: [], storage: [], console: [], opened: [] };
  for (const name of ["fetch", "XMLHttpRequest", "WebSocket", "EventSource"]) w[name] = function () { log.net.push(name); throw new Error("network is not available"); };
  w.navigator.sendBeacon = () => { log.net.push("sendBeacon"); return false; };
  w.open = (...a) => { log.opened.push(a); return null; };
  for (const m of ["log", "info", "warn", "error", "debug"]) w.console[m] = (...a) => log.console.push(a.map(String).join(" "));
  const stub = { getItem(k) { log.storage.push(["get", k]); return null; }, setItem(k) { log.storage.push(["set", k]); }, removeItem(k) { log.storage.push(["remove", k]); }, clear() { log.storage.push(["clear"]); }, key() { return null; }, length: 0 };
  Object.defineProperty(w, "localStorage", { value: stub, configurable: true });
  Object.defineProperty(w, "sessionStorage", { value: stub, configurable: true });
  let page = null;
  if (opts.auto) w.eval(MOD_JS);
  else {
    w.GenoarchPedigreeNoBoot = true;
    w.eval(MOD_JS);
    page = w.GenoarchPedigree.initPage(w.document, { settings: opts.settings });
  }
  const $ = (s) => w.document.querySelector(s), $$ = (s) => Array.from(w.document.querySelectorAll(s));
  const text = (s) => (typeof s === "string" ? $(s) : s).textContent.replace(/\s+/g, " ").trim();
  const change = (sel, value) => { const n = typeof sel === "string" ? $(sel) : sel; n.value = value; n.dispatchEvent(new w.Event("change", { bubbles: true })); };
  const click = (sel) => { (typeof sel === "string" ? $(sel) : sel).dispatchEvent(new w.MouseEvent("click", { bubbles: true, cancelable: true })); };
  const active = () => w.document.activeElement && w.document.activeElement.id;
  const loadDemo = () => { click("#pd-demo"); };
  return { dom, w, doc: w.document, log, page, $, $$, text, change, click, active, loadDemo };
}
const rowsOf = (p) => p.$$("#pd-rows tr").filter((r) => r.querySelector("th"));
const checkCodes = (p) => p.$$("#pd-checks code").map((c) => c.textContent);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ------------------------------------------------------------------ the page
test("the page boots: one h1, the research-use-only line right under it, the preview banner, the footer line, and an empty form", () => {
  const p = boot();
  assert.equal(p.page.ok, true);
  assert.equal(p.$$("h1").length, 1);
  assert.equal(p.text("h1"), "Pedigree form editor");
  assert.equal(p.$("h1").nextElementSibling.id, "pd-ruo");
  assert.match(p.text("#pd-ruo"), /^Research use only\. .* no diagnosis, no risk figure for any person and no advice/);
  assert.match(p.text("#pd-preview"), /SYNTHETIC family .* connected to nothing: it makes no network request, stores nothing, and has no download or copy button/);
  assert.match(p.text("footer"), /Research use only\. Not a medical device\. Not for diagnosis\./);
  assert.equal(rowsOf(p).length, 0);
  assert.match(p.text("#pd-rows"), /No people yet/);
  assert.equal(p.text("#pd-verdict"), "No people yet. Nothing was checked.");
});

test("the module's own start-up draws the page when the document is ready", async () => {
  const p = boot({ auto: true });
  await sleep(30);
  assert.match(p.text("#pd-cap-note"), /^Size cap: 12 people/);
  assert.equal(p.$("#pd-add").getAttribute("aria-disabled"), "false");
});

test("headings are in order and never jump a level; the sections are named by their headings; no heading says results or conclusion", () => {
  const p = boot();
  assert.deepEqual(p.$$("h2").map((e) => e.textContent), ["People", "Read PED text", "Checks", "Diagram", "Family block", "For the intake form", "What this page does not do"]);
  let last = 0;
  for (const h of p.$$("h1,h2,h3")) {
    const lvl = Number(h.tagName[1]);
    assert.ok(lvl <= last + 1, "heading level jumps to h" + lvl);
    assert.doesNotMatch(h.textContent, /\b(results?|interpretation|conclusions?)\b/i);
    last = lvl;
  }
  for (const s of p.$$("section")) assert.ok(p.doc.getElementById(s.getAttribute("aria-labelledby")), "section without a heading");
});

test("names: every control has a name, every table a caption, every scroll region is focusable and named, ids are unique, references resolve", () => {
  const p = boot();
  p.loadDemo();
  for (const c of p.$$("select, textarea, input, button")) {
    const named = c.getAttribute("aria-label") || (c.id && p.$("label[for=" + c.id + "]")) || c.textContent.trim();
    assert.ok(named, "no name: " + (c.id || c.tagName));
  }
  for (const t of p.$$("table")) assert.ok(t.querySelector("caption") && t.querySelector("caption").textContent.length > 8);
  for (const r of p.$$(".pd-scroll")) { assert.equal(r.getAttribute("tabindex"), "0"); assert.equal(r.getAttribute("role"), "region"); assert.ok(r.getAttribute("aria-label")); }
  const ids = p.$$("[id]").map((e) => e.id);
  assert.equal(ids.length, new Set(ids).size, "an id is used twice");
  for (const el of p.$$("[aria-labelledby],[aria-describedby]")) for (const ref of (el.getAttribute("aria-labelledby") || el.getAttribute("aria-describedby")).split(/\s+/)) assert.ok(p.doc.getElementById(ref), ref);
  for (const th of p.$$("th")) assert.ok(["col", "row"].includes(th.getAttribute("scope")));
});

// ------------------------------------------------------------------ people
test("Add a person adds S1, moves focus to its sex list, announces it, and names the controls of the row", () => {
  const p = boot();
  p.click("#pd-add");
  assert.equal(rowsOf(p).length, 1);
  assert.equal(p.text("#pd-rows th"), "S1");
  assert.equal(p.active(), "pd-sex-S1");
  assert.match(p.text("#pd-live"), /^Added S1\. 1 people\./);
  for (const f of ["sex", "status", "father", "mother", "twin"]) assert.match(p.$("#pd-" + f + "-S1").getAttribute("aria-label"), /, S1$/);
  assert.equal(p.$("#pd-remove-S1").getAttribute("aria-label"), "Remove S1");
  assert.match(p.text("#pd-verdict"), /^Structure check: 1 error/);
});

test("the size cap stops Add a person with a spoken reason, and a different cap changes where it stops", () => {
  const p = boot({ settings: { sizeCap: 3 } });
  for (let i = 0; i < 3; i++) p.click("#pd-add");
  assert.equal(rowsOf(p).length, 3);
  assert.equal(p.$("#pd-add").getAttribute("aria-disabled"), "true");
  assert.match(p.text("#pd-cap-note"), /Size cap: 3 people .* The cap is reached/);
  p.click("#pd-add");
  assert.equal(rowsOf(p).length, 3);
  assert.match(p.text("#pd-live"), /^The size cap of 3 people is reached/);
  const q = boot();
  for (let i = 0; i < 3; i++) q.click("#pd-add");
  assert.equal(q.$("#pd-add").getAttribute("aria-disabled"), "false");
});

test("Remove clears the person, tells how many rows pointed at it, and moves focus to the next row (or to Add when none is left)", () => {
  const p = boot();
  p.loadDemo();
  assert.equal(rowsOf(p).length, 9);
  p.click("#pd-remove-S1");
  assert.equal(rowsOf(p).length, 8);
  assert.match(p.text("#pd-live"), /^Removed S1, and cleared it from 3 other rows\. 8 people left\./);
  assert.equal(p.active(), "pd-remove-S2");
  for (const id of p.$$("#pd-rows tr th .pd-id").map((e) => e.textContent)) assert.notEqual(id, "S1");
  const q = boot();
  q.click("#pd-add");
  q.click("#pd-remove-S1");
  assert.equal(q.active(), "pd-add");
});

test("the parent lists leave out the person themselves, start with Not in this family, and show each other person with sex and status in words", () => {
  const p = boot();
  p.loadDemo();
  const opts = Array.from(p.$("#pd-father-S6").options).map((o) => o.textContent);
  assert.equal(opts[0], "Not in this family");
  assert.equal(opts.length, 9);
  assert.ok(!opts.some((o) => o.startsWith("S6 ")));
  assert.ok(opts.includes("S5 (male, unaffected)"));
  assert.ok(opts.includes("S1 (male, status unknown)"));
  assert.equal(p.$("#pd-father-S6").value, "S5");
  assert.equal(p.$("#pd-mother-S6").value, "S3");
});

// ------------------------------------------------------------------ the synthetic example, the checks and the blocks
test("the synthetic example fills nine rows, marks the proband, finds no error, and fills the diagram, the PED block, the CaseSpec block and the id map", () => {
  const p = boot();
  p.loadDemo();
  assert.equal(rowsOf(p).length, 9);
  assert.equal(p.$$(".pd-proband-tag").length, 1);
  assert.equal(p.text("#pd-rows tr:nth-child(7) th"), "S6 Proband");
  assert.equal(p.$("#pd-proband").value, "S6");
  assert.match(p.text("#pd-verdict"), /^Structure check: no errors, 0 warnings, 0 notes\. This page computes no segregation result and no evidence strength\.$/);
  assert.equal(p.$("#pd-verdict").getAttribute("data-state"), "ok");
  assert.equal(p.text("#pd-checks"), "No findings.");
  assert.match(p.text("#pd-live"), /^Loaded the synthetic example family SYN-F1\. 9 people\. Checks: 0 errors, 0 warnings, 0 notes\.$/);
  const expected = P.parsePed(P.DEMO.ped_text).family;
  expected.proband = "S6";
  assert.equal(p.$("#pd-ped").textContent, P.toPed(expected, "SYNTHETIC, not a real person"));
  const json = JSON.parse(p.$("#pd-casespec").textContent);
  assert.deepEqual(Object.keys(json), ["members"]);
  assert.equal(json.members.length, 9);
  assert.ok(json.members.some((m) => m.id === "P" && m.father === "F" && m.mother === "M"));
  assert.equal(p.$$("#pd-idmap tr").length, 9);
  assert.match(p.text("#pd-casespec-note"), /^Pseudonyms: the proband is P, its father F, its mother M/);
  assert.match(p.text("#pd-summary"), /People 9 Affected 4 Genotypes typed 0 \(this page collects none\) Loop in the pedigree no Parents who share an ancestor none found/);
});

test("the diagram has one symbol per person: squares for male, circles for female, a filled symbol for each affected person, one question mark, and one proband label", () => {
  const p = boot();
  p.loadDemo();
  const svg = p.$("#pd-diagram svg");
  assert.equal(svg.getAttribute("role"), "img");
  for (const id of svg.getAttribute("aria-labelledby").split(" ")) assert.ok(p.doc.getElementById(id));
  assert.equal(p.$$("#pd-diagram .pd-node").length, 9);
  assert.equal(p.$$("#pd-diagram rect.pd-sym").length, 4);
  assert.equal(p.$$("#pd-diagram circle.pd-sym").length, 5);
  assert.equal(p.$$("#pd-diagram .pd-sym-affected").length, 4);
  assert.equal(p.$$("#pd-diagram .pd-mark").length, 1);
  assert.equal(p.$$("#pd-diagram .pd-proband-label").length, 1);
  assert.deepEqual(p.$$("#pd-diagram text.pd-label").map((t) => t.textContent).filter((t) => /^S\d$/.test(t)).sort(), ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"]);
  assert.equal(p.$$("[style]").length, 0, "no style attribute anywhere");
  assert.equal(p.$$("script,img,iframe,object,embed,form").length, 0);
});

test("a consanguineous couple is drawn with a double line", () => {
  const p = boot();
  const f = P.newFamily();
  const add = (id, father, mother, sex, status) => f.persons.push({ id, father, mother, sex, status, mzTwinOf: null });
  add("S1", null, null, "M", "N"); add("S2", null, null, "F", "N"); add("S3", "S1", "S2", "M", "N"); add("S4", "S1", "S2", "F", "N");
  add("S8", null, null, "F", "N"); add("S9", null, null, "M", "N"); add("S5", "S3", "S8", "M", "N"); add("S6", "S9", "S4", "F", "N"); add("S7", "S5", "S6", "F", "A");
  f.proband = "S7";
  p.page.load(f, false);
  assert.match(p.text("#pd-checks"), /I_PEDIGREE_LOOP/);
  assert.match(p.text("#pd-checks"), /I_CONSANGUINEOUS_MATING/);
  assert.match(p.text("#pd-summary"), /Loop in the pedigree yes Parents who share an ancestor yes/);
  assert.match(p.text("#pd-intake"), /Parental consanguinity YES/);
});

test("editing a sex to an impossible one gives an error finding in words and in the verdict, focus stays on the list, and putting it back clears it", () => {
  const p = boot();
  p.loadDemo();
  p.change("#pd-sex-S5", "F");
  assert.equal(p.active(), "pd-sex-S5");
  assert.deepEqual(checkCodes(p), ["E_FATHER_CODED_FEMALE", "E_FATHER_CODED_FEMALE", "E_FATHER_CODED_FEMALE"], "one finding for each of the three children of S5");
  assert.match(p.text("#pd-checks"), /^Error E_FATHER_CODED_FEMALE: a person listed as a father is coded female\. People: S5, S6\. To fix:/);
  assert.match(p.text("#pd-verdict"), /^Structure check: 3 errors, 0 warnings, 0 notes\. A later segregation step would refuse this pedigree until the errors are fixed\. Nothing is computed on this page\.$/);
  assert.equal(p.$("#pd-verdict").getAttribute("data-state"), "errors");
  assert.equal(p.$("#pd-checks .pd-tag").getAttribute("data-severity"), "error");
  assert.match(p.text("#pd-casespec"), /"members"/, "the member block is still built: the structure itself can be placed");
  p.change("#pd-sex-S5", "M");
  assert.equal(p.text("#pd-checks"), "No findings.");
});

test("choosing no proband is an error, and choosing one clears it and moves the tag", () => {
  const p = boot();
  p.loadDemo();
  p.change("#pd-proband", "");
  assert.deepEqual(checkCodes(p), ["E_PROBAND_MISSING"]);
  assert.equal(p.$$(".pd-proband-tag").length, 0);
  assert.match(p.text("#pd-casespec"), /^Not available yet: E_PROBAND_MISSING, the proband id is not in the pedigree \(proband\)\./);
  assert.match(p.text("#pd-intake"), /Affected relatives not suggested: choose the proband first/);
  p.change("#pd-proband", "S7");
  assert.deepEqual(checkCodes(p), []);
  assert.equal(p.text("#pd-rows tr:nth-child(8) th"), "S7 Proband");
  assert.equal(p.active(), "pd-proband");
});

test("the declared-consanguinity answer is compared with the pedigree and the result is a note, not an error", () => {
  const p = boot();
  p.loadDemo();
  p.change("#pd-consang", "YES");
  assert.deepEqual(checkCodes(p), ["I_CONSANGUINITY_DECLARED_MISMATCH"]);
  assert.equal(p.$("#pd-checks .pd-tag").getAttribute("data-severity"), "info");
  assert.match(p.text("#pd-verdict"), /^Structure check: no errors, 0 warnings, 1 note\./);
  assert.match(p.text("#pd-intake"), /Parental consanguinity YES/);
  p.change("#pd-consang", "UNKNOWN");
  assert.deepEqual(checkCodes(p), []);
});

test("the intake panel states the four family flags of the intake form, never suggests parents' availability, and links to the intake page", () => {
  const p = boot();
  p.loadDemo();
  assert.equal(p.$$("#pd-intake dt").length, 4);
  assert.match(p.text("#pd-intake"), /Pedigree STRUCTURED_AVAILABLE Affected relatives TWO_OR_MORE Parental consanguinity UNKNOWN Parents available not suggested/);
  assert.equal(p.$("#pd-h-intake").parentNode.querySelector("a").getAttribute("href"), "intake.html#s-family");
});

// ------------------------------------------------------------------ replace, keep, clear
test("loading over a filled form asks first: Keep leaves everything and returns focus, Replace goes ahead", () => {
  const p = boot();
  p.loadDemo();
  p.click("#pd-clear");
  assert.equal(p.$("#pd-confirm").hidden, false);
  assert.equal(p.active(), "pd-confirm-yes");
  assert.equal(p.text("#pd-confirm-text"), "This replaces the 9 people now in the form.");
  p.click("#pd-confirm-no");
  assert.equal(p.$("#pd-confirm").hidden, true);
  assert.equal(rowsOf(p).length, 9);
  assert.equal(p.active(), "pd-clear");
  assert.equal(p.text("#pd-live"), "Kept what you have.");
  p.click("#pd-clear");
  p.click("#pd-confirm-yes");
  assert.equal(rowsOf(p).length, 0);
  assert.equal(p.$("#pd-confirm").hidden, true);
  assert.equal(p.$("#pd-proband").value, "");
  assert.equal(p.$("#pd-ped").textContent, "\n");
});

// ------------------------------------------------------------------ PED import
const demoText = P.DEMO.ped_text;

test("PED text is not read until the confirmation box is ticked: a spoken message, focus on the box, nothing loaded", () => {
  const p = boot();
  p.$("#pd-import-text").value = demoText;
  p.click("#pd-import-go");
  assert.equal(rowsOf(p).length, 0);
  assert.equal(p.text("#pd-import-msg"), "Tick the confirmation box before reading PED text.");
  assert.equal(p.$("#pd-import-msg").getAttribute("data-state"), "refused");
  assert.equal(p.active(), "pd-attest");
  assert.equal(p.text("#pd-live"), "Tick the confirmation box before reading PED text.");
});

test("after the box is ticked the PED text loads nine people without a proband, the text box is emptied, and the proband error shows until one is chosen", () => {
  const p = boot();
  p.$("#pd-import-text").value = demoText;
  p.$("#pd-attest").checked = true;
  p.click("#pd-import-go");
  assert.equal(rowsOf(p).length, 9);
  assert.equal(p.$("#pd-import-text").value, "");
  assert.equal(p.text("#pd-import-msg"), "Read 9 people. Choose the proband to finish.");
  assert.deepEqual(checkCodes(p), ["E_PROBAND_MISSING"]);
  p.change("#pd-proband", "S6");
  assert.deepEqual(checkCodes(p), []);
});

test("the attestation is a setting: switched off, the box is hidden and the same text loads without it; switched on, it does not", () => {
  const off = boot({ settings: { attestationRequired: false } });
  assert.equal(off.$("#pd-attest-row").hidden, true);
  off.$("#pd-import-text").value = demoText;
  off.click("#pd-import-go");
  assert.equal(rowsOf(off).length, 9);
  assert.match(off.text("#pd-settings-note"), /no attestation before import/);
  const on = boot();
  assert.equal(on.$("#pd-attest-row").hidden, false);
  on.$("#pd-import-text").value = demoText;
  on.click("#pd-import-go");
  assert.equal(rowsOf(on).length, 0);
  assert.match(on.text("#pd-settings-note"), /an attestation before import/);
});

test("a refused import lists codes and row numbers, loads nothing, and never shows what was typed", () => {
  const p = boot();
  p.$("#pd-attest").checked = true;
  p.$("#pd-import-text").value = "FAM1 Anna 0 0 2 2\nFAM1 S1 Anna 0 1 2\n";
  p.click("#pd-import-go");
  assert.equal(rowsOf(p).length, 0);
  assert.match(p.text("#pd-import-msg"), /^Nothing was loaded\. 1 reason: E_ID_SHAPE: an id is not a short pseudonymous token .* \(rows 1\)\. Rename each person to P, F, M or S1 to S99, and the family to a short code such as FAM1\.$/);
  assert.ok(!p.doc.body.textContent.includes("Anna"), "the typed name is not on the page except in the text box value");
  assert.equal(p.text("#pd-live"), "Nothing was loaded. 1 reason are listed.".replace("reason are", "reason is").replace("is listed", "are listed"));
});

test("the two-family refusal asks for one family per case and does not suggest that anything is sent (VER24-IMP77-004)", () => {
  const p = boot();
  p.$("#pd-attest").checked = true;
  p.$("#pd-import-text").value = "FAM1 S1 0 0 1 2\nFAM2 S2 0 0 2 2\n";
  p.click("#pd-import-go");
  assert.equal(rowsOf(p).length, 0);
  assert.match(p.text("#pd-import-msg"), /E_PED_MULTIPLE_FAMILIES: the rows name more than one family; give one family per case\./);
  assert.ok(!/send/i.test(p.text("#pd-import-msg")));
});

test("coded ids of the platform's own PED samples are refused with the allowed form in words and no id (VER24-IMP77-002)", () => {
  const p = boot();
  p.$("#pd-attest").checked = true;
  p.$("#pd-import-text").value = "FAM1 SYN-P SYN-F SYN-M 2 2\nFAM1 SYN-F 0 0 1 1\nFAM1 SYN-M 0 0 2 1\n";
  p.click("#pd-import-go");
  assert.equal(rowsOf(p).length, 0);
  assert.match(p.text("#pd-import-msg"), /E_ID_SHAPE: .* \(rows 1, 2, 3\)\. Rename each person to P, F, M or S1 to S99, and the family to a short code such as FAM1\.$/);
  assert.ok(!p.text("#pd-import-msg").includes("SYN-P"));
});

test("a read that folded values says how many under the box, and a text above the limit is refused with the limit (VER24-IMP77-003)", () => {
  const p = boot();
  p.$("#pd-attest").checked = true;
  p.$("#pd-import-text").value = "FAM1 S1 0 0 1 <img-src-x>\n";
  p.click("#pd-import-go");
  assert.equal(p.text("#pd-import-msg"), "Read 1 people. 1 phenotype value was not recognised and is read as status unknown. Choose the proband to finish.");
  assert.equal(p.$("#pd-import-msg").getAttribute("data-state"), "ok");
  assert.ok(!p.doc.body.textContent.includes("img-src"), "the typed value is nowhere on the page");
  const q = boot();
  q.$("#pd-attest").checked = true;
  q.$("#pd-import-text").value = "FAM1 S1 0 0 1 2 " + "y".repeat(200000) + "\n";
  q.click("#pd-import-go");
  assert.equal(rowsOf(q).length, 0);
  assert.equal(q.text("#pd-import-msg"), "Nothing was loaded. 1 reason: E_PED_TOO_LONG: the text is longer than this page reads (at most 20000 characters).");
  assert.equal(q.$("#pd-import-msg").getAttribute("data-state"), "refused");
});

test("markup typed into the PED box is never turned into elements", () => {
  const p = boot();
  p.$("#pd-attest").checked = true;
  p.$("#pd-import-text").value = "FAM1 <img-src=x-onerror=run> 0 0 1 2\n";
  p.click("#pd-import-go");
  assert.equal(p.$$("img").length, 0);
  assert.ok(!/img/.test(p.text("#pd-import-msg")));
  assert.equal(p.$$("[onerror]").length, 0);
});

test("a family above the cap is refused, and a cap setting of 20 lets the same thirteen people in", () => {
  const rows = Array.from({ length: 13 }, (_, i) => "FAM1 S" + (i + 1) + " 0 0 1 2").join("\n");
  const p = boot();
  p.$("#pd-attest").checked = true;
  p.$("#pd-import-text").value = rows;
  p.click("#pd-import-go");
  assert.equal(rowsOf(p).length, 0);
  assert.match(p.text("#pd-import-msg"), /E_CAP_PEDIGREE: the pedigree has more people than the size cap\./);
  const q = boot({ settings: { sizeCap: 20 } });
  q.$("#pd-attest").checked = true;
  q.$("#pd-import-text").value = rows;
  q.click("#pd-import-go");
  assert.equal(rowsOf(q).length, 13);
  q.change("#pd-proband", "S1");
  assert.match(q.text("#pd-casespec"), /E_CAP_PEDIGREE, the pedigree has more than 12 people/, "the member block still stops at the CaseSpec limit of 12");
});

test("reading over a filled form asks before it replaces", () => {
  const p = boot();
  p.loadDemo();
  p.$("#pd-attest").checked = true;
  p.$("#pd-import-text").value = "FAM1 S1 0 0 1 2\n";
  p.click("#pd-import-go");
  assert.equal(p.$("#pd-confirm").hidden, false);
  assert.equal(rowsOf(p).length, 9);
  p.click("#pd-confirm-yes");
  assert.equal(rowsOf(p).length, 1);
});

// ------------------------------------------------------------------ what the page must not do
test("the page offers no download, copy, share or save control, and the settings note names each default with its decision id", () => {
  const p = boot();
  p.loadDemo();
  assert.equal(p.$$("a[download], a[href^='blob:'], a[href^='data:']").length, 0);
  for (const b of p.$$("button")) assert.doesNotMatch(b.textContent, /download|copy|export|save|share|print/i, b.textContent);
  assert.match(p.text("#pd-settings-note"), /DEFAULT_ASSUMED: size cap 12 and an attestation before import \(D-S16-8\); form and import first, no canvas editor \(D-S16-7\); export off \(D-S16-8\)\./);
});

test("nothing was sent, stored, logged or opened across a long session of edits, loads, refusals and removals", () => {
  const p = boot();
  p.loadDemo();
  p.change("#pd-sex-S5", "F"); p.change("#pd-sex-S5", "M");
  p.change("#pd-father-S3", "S9"); p.change("#pd-twin-S4", "S9"); p.change("#pd-consang", "NO");
  p.click("#pd-add"); p.click("#pd-remove-S10"); p.click("#pd-remove-S1");
  p.$("#pd-import-text").value = "bad"; p.click("#pd-import-go");
  p.$("#pd-attest").checked = true; p.click("#pd-import-go");
  p.click("#pd-clear"); p.click("#pd-confirm-yes");
  assert.deepEqual(p.log, { net: [], storage: [], console: [], opened: [] });
  assert.equal(p.w.location.href, "http://127.0.0.1:8123/pedigree.html", "the address did not change");
  assert.equal(p.w.history.length, 1, "no history entry was added");
  assert.equal(p.doc.cookie, "");
  const ids = p.$$("[id]").map((e) => e.id);
  assert.equal(ids.length, new Set(ids).size, "ids stay unique after many edits");
});

test("the page says in words everything it leaves out, and uses no clinical claim without a denial", () => {
  const p = boot();
  const t = p.text("main");
  for (const phrase of ["computes no segregation result", "no field for a name, a birth date or free text", "no download, copy or share control", "not a canvas editor", "no third-party pedigree library", "checks structure only"]) assert.ok(t.includes(phrase), phrase);
  for (const word of [/\bpathogenic\b/i, /\bpatient-ready\b/i, /\bsafe\b/i, /\btreatment\b/i, /\bdose\b/i]) assert.doesNotMatch(t, word);
});
