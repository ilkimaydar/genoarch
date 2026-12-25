// Audit of the case intake page that is already in the repository (web/intake.html, built by IMP06 before R12) against S19 task 12 (coded pickers, explicit unknown,
// none done and declined) and task 16 (field help), and the join with the pedigree form editor (IMP77). It changes no shared file. Every case is made up (SYNTHETIC, not a real person).
// Run: GENOARCH_JSDOM_PREFIX=<folder that holds node_modules/jsdom> node --test tests/js/intake_s19_form_check.mjs   (the jsdom tests are skipped when jsdom is not found)
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const require = createRequire(import.meta.url);
const GI = require(path.join(root, "web", "js", "intake_rules.js"));
const PD = require(path.join(root, "web", "js", "pedigree.js"));
const schema = JSON.parse(fs.readFileSync(path.join(root, "web", "data", "case_intake.schema.json"), "utf8"));
const defs = schema.$defs;
const sorted = (list) => Array.from(list).sort();

// ------------------------------------------------------------------ task 12: coded pickers, explicit unknown, none done and declined
const CONTRACT_ENUMS = {
  parents_available: defs.FamilySummary.properties.parents_available.enum,
  affected_relatives: defs.FamilySummary.properties.affected_relatives.enum,
  pedigree: defs.FamilySummary.properties.pedigree.enum,
  tri: defs.FamilySummary.properties.parental_consanguinity.enum,
  prior_tests_status: defs.CaseIntake.properties.prior_tests_status.enum,
  prior_variants_status: defs.CaseIntake.properties.prior_variants_status.enum,
  ancestry_status: defs.CaseIntake.properties.ancestry_status.enum,
};

test("every coded list of the family, earlier-test and ancestry questions offers exactly the values of the contract schema", () => {
  for (const [name, values] of Object.entries(CONTRACT_ENUMS)) {
    assert.deepEqual(sorted(GI.VALUES[name]), sorted(values), name);
    assert.equal(new Set(GI.VALUES[name]).size, GI.VALUES[name].length, name + " has no repeated value");
  }
});

test("each family question has an explicit 'Not known' value, and the page starts every one of them there", () => {
  for (const name of ["parents_available", "affected_relatives", "pedigree", "tri"]) {
    const entry = GI.ENUMS[name].find((x) => x[0] === "UNKNOWN");
    assert.ok(entry, name + " has UNKNOWN");
    assert.equal(entry[1], "Not known");
  }
  const state = GI.newState({ intake_year: 2026 });
  assert.deepEqual(state.family, { parents_available: "UNKNOWN", affected_relatives: "UNKNOWN", parental_consanguinity: "UNKNOWN", pedigree: "UNKNOWN" });
  assert.equal(state.prior_tests_status, "UNKNOWN");
  assert.equal(state.prior_variants_status, "UNKNOWN");
});

test("'none done', 'none reported' and 'declined' are their own values with their own words, apart from 'Not known'", () => {
  const label = (name, value) => GI.ENUMS[name].find((x) => x[0] === value)[1];
  assert.equal(label("prior_tests_status", "NONE_DONE"), "No genetic tests were done");
  assert.equal(label("prior_variants_status", "NONE_REPORTED"), "No variants were reported");
  assert.equal(label("ancestry_status", "DECLINED"), "The person declined to say");
  for (const name of ["prior_tests_status", "prior_variants_status"]) {
    const labels = GI.ENUMS[name].map((x) => x[1]);
    assert.equal(new Set(labels).size, labels.length, name + ": no two values share a word");
  }
});

test("an unknown family answer is reported as missing, never as none: R14 and R15 are missing for 'Not known' and present for a stated answer", () => {
  const unknown = GI.EXAMPLES.incomplete.state();
  unknown.family = { parents_available: "UNKNOWN", affected_relatives: "UNKNOWN", parental_consanguinity: "UNKNOWN", pedigree: "UNKNOWN" };
  const status = (state, rule) => GI.triageState(state).checklist.find((x) => x.rule === rule).status;
  assert.equal(status(unknown, "R14"), "MISSING");
  assert.equal(status(unknown, "R15"), "MISSING");
  const stated = GI.EXAMPLES.incomplete.state();
  stated.family = { parents_available: "BOTH", affected_relatives: "NONE", parental_consanguinity: "NO", pedigree: "NONE" };
  assert.equal(status(stated, "R14"), "PRESENT");
  assert.equal(status(stated, "R15"), "PRESENT");
});

// ------------------------------------------------------------------ the join: what the pedigree editor suggests is what the intake form takes
function suggestion(pedText, proband, declared) {
  const parsed = PD.parsePed(pedText);
  assert.ok(parsed.ok);
  const fam = parsed.family;
  fam.proband = proband;
  if (declared !== undefined) fam.declaredConsanguinity = declared;
  return PD.intakeSuggestion(fam, PD.validate(fam));
}
const ped = (rows) => "SYN-F1 " + rows.join("\nSYN-F1 ") + "\n";

test("every value the pedigree editor suggests is a value of the intake form, and a null stays 'Not known'", () => {
  const cases = [
    suggestion(PD.DEMO.ped_text, PD.DEMO.proband),
    suggestion(PD.DEMO.ped_text, PD.DEMO.proband, true),
    suggestion(PD.DEMO.ped_text, PD.DEMO.proband, false),
    suggestion(ped(["S1 0 0 1 2", "S2 0 0 2 1", "S3 S1 S2 2 2"]), "S3"),
    suggestion(ped(["S1 0 0 1 1", "S2 0 0 2 1", "S3 S1 S2 2 2", "S4 S1 S2 1 -9"]), "S3"),
  ];
  for (const s of cases) {
    assert.deepEqual(Object.keys(s).sort(), ["affected_relatives", "parental_consanguinity", "parents_available", "pedigree"]);
    for (const [field, value] of Object.entries(s)) {
      const list = field === "parental_consanguinity" ? GI.VALUES.tri : GI.VALUES[field];
      assert.ok(value === null || list.includes(value), field + " = " + value);
    }
    // the file the intake page writes with that suggestion is read back by the intake page's own loader
    const state = GI.EXAMPLES.incomplete.state();
    for (const [field, value] of Object.entries(s)) state.family[field] = value === null ? "UNKNOWN" : value;
    const back = GI.parseFile(GI.serializeFile(GI.buildFile(state)));
    assert.equal(back.ok, true);
    assert.deepEqual(back.state.family, state.family);
  }
});

test("a structured pedigree from the editor makes rule R16 present for a case with affected relatives; without it the rule is missing", () => {
  const status = (state) => GI.triageState(state).checklist.find((x) => x.rule === "R16").status;
  const before = GI.EXAMPLES.incomplete.state();
  Object.assign(before.family, { affected_relatives: "TWO_OR_MORE", pedigree: "NONE" });
  assert.equal(status(before), "MISSING");
  const after = GI.EXAMPLES.incomplete.state();
  const s = suggestion(PD.DEMO.ped_text, PD.DEMO.proband);
  assert.equal(s.pedigree, "STRUCTURED_AVAILABLE");
  assert.equal(s.affected_relatives, "TWO_OR_MORE");
  Object.assign(after.family, { affected_relatives: s.affected_relatives, pedigree: s.pedigree });
  assert.equal(status(after), "PRESENT");
});

test("a pedigree with a structural error is suggested as 'drawn only', not as structured", () => {
  const broken = suggestion(ped(["S1 0 0 1 2", "S2 S2 0 2 1", "S3 S1 S2 2 2"]), "S3");
  assert.equal(broken.pedigree, "DRAWN_ONLY");
});

// ------------------------------------------------------------------ the join with the producing package (VER17 lesson: load the package's own sample into the page)
const SAMPLE_DIR = path.join(root, "packages", "genoarch_intake", "tests", "fixtures", "s19_reference");
const EXPECTED_DIR = path.join(root, "tests", "fixtures", "intake", "s19");

test("the three sample inputs that the intake package ships are read by the page loader and give the verdict the package's own output file records", () => {
  for (const name of ["complete", "incomplete", "hold"]) {
    const text = fs.readFileSync(path.join(SAMPLE_DIR, "example_" + name + ".input.json"), "utf8");
    const loaded = GI.parseFile(text);
    assert.equal(loaded.ok, true, name);
    const expected = JSON.parse(fs.readFileSync(path.join(EXPECTED_DIR, "example_" + name + ".output.json"), "utf8"));
    assert.equal(GI.triageState(loaded.state).verdict, expected.verdict, name);
  }
});

test("the package's sample that breaks the contract is refused by the page loader with field paths only, and no value is echoed", () => {
  const text = fs.readFileSync(path.join(SAMPLE_DIR, "example_schema_violation.input.json"), "utf8");
  const loaded = GI.parseFile(text);
  assert.equal(loaded.ok, false);
  assert.equal(loaded.code, "SCHEMA");
  assert.ok(loaded.paths.length >= 1);
  const doc = JSON.parse(text);
  const shown = JSON.stringify(loaded);
  for (const value of [doc.case_intake && doc.case_intake.patient_name, doc.case_spec && doc.case_spec.patient_name].filter((v) => typeof v === "string" && v.length > 3)) assert.ok(!shown.includes(value));
});

// ------------------------------------------------------------------ the page itself (jsdom)
const prefix = [process.env.GENOARCH_JSDOM_PREFIX, path.join(root, "tests", "js")].find((p) => p && fs.existsSync(path.join(p, "node_modules", "jsdom", "package.json")));
const jsdomTest = prefix ? test : (name, fn) => test(name, { skip: "jsdom not found (set GENOARCH_JSDOM_PREFIX)" }, fn);
const JSDOM = prefix ? createRequire(path.join(prefix, "x.js"))("jsdom").JSDOM : null;
const read = (...parts) => fs.readFileSync(path.join(root, ...parts), "utf8");
const PAGE_HTML = prefix ? read("web", "intake.html") : "";
const SCRIPTS = ["engine.js", "intake_rules.js", "intake.js"].map((f) => (prefix ? read("web", "js", f) : ""));

/* The proposed change of docs/impl/IMP77/PATCH_NOTES.md, applied to a copy in memory. The file in the repository is not touched. */
const PROPOSED_DIFF = {
  from: '<select id="f-pedigree" data-key="pedigree" data-enum="pedigree"></select>',
  to: '<select id="f-pedigree" data-key="pedigree" data-enum="pedigree" aria-describedby="h-f-pedigree"></select>\n'
    + '            <p class="hint" id="h-f-pedigree">Whether a family tree exists, and in what form. <a href="pedigree.html">Build or check one in the pedigree form editor</a> (a preview that stores nothing).</p>',
};

async function bootPage(html) {
  const dom = new JSDOM(html.replace(/<script\b[^>]*><\/script>/g, ""), { url: "http://127.0.0.1:8123/intake.html", runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window;
  const log = { net: [], storage: [], opened: [] };
  w.fetch = (...a) => { log.net.push(String(a[0])); return Promise.reject(new Error("offline")); };
  w.XMLHttpRequest = function () { log.net.push("XMLHttpRequest"); throw new Error("offline"); };
  w.open = (...a) => { log.opened.push(a); return null; };
  const store = { getItem() { return null; }, setItem(k) { log.storage.push(k); }, removeItem() {}, clear() {}, key() { return null; }, length: 0 };
  Object.defineProperty(w, "sessionStorage", { value: store, configurable: true });
  Object.defineProperty(w, "localStorage", { value: store, configurable: true });
  for (const m of ["log", "info", "warn", "error", "debug"]) w.console[m] = () => {};
  if (w.document.readyState === "loading") await new Promise((r) => w.document.addEventListener("DOMContentLoaded", r));
  for (const code of SCRIPTS) w.eval(code);
  await new Promise((r) => setTimeout(r, 30));
  return { w, doc: w.document, log };
}
const optionValues = (select) => Array.from(select.options).map((o) => o.value);

/* The controls of the form sections that the person fills in, and whether each one points (aria-describedby) at a hint paragraph that exists. */
function controlsWithoutHint(doc) {
  const miss = [];
  for (const node of doc.querySelectorAll("section.form-section select, section.form-section input, section.form-section textarea, section.form-section fieldset.radio-group")) {
    if (node.tagName === "INPUT" && ["checkbox", "radio", "file"].includes(node.type)) continue;
    if (node.closest("fieldset.attest") && node.tagName === "INPUT") continue;
    const refs = (node.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean);
    const hinted = refs.some((id) => { const target = doc.getElementById(id); return target && target.classList.contains("hint"); });
    if (!hinted && node.id) miss.push(node.id);
  }
  return miss.sort();
}
// What the page lacks today (S19 task 16, field help) and what is left after the proposed change. A third state fails the test, so that a change on the page shows up here.
const GAPS_NOW = ["f-absent-paste", "f-affected-relative-dna", "f-affected-relatives", "f-parent-dna", "f-parental-consanguinity", "f-pedigree", "f-pheno-source", "f-present-paste",
  "f-proband-dna", "f-proband-rna-or-tissue", "f-resampling-possible", "f-sex"];
const GAPS_AFTER_PROPOSED_CHANGE = GAPS_NOW.filter((id) => id !== "f-pedigree");

jsdomTest("the family section: each list shows the contract values in order, starting at 'Not known', and every one starts there", async () => {
  const { doc } = await bootPage(PAGE_HTML);
  for (const [id, name] of [["f-parents-available", "parents_available"], ["f-affected-relatives", "affected_relatives"], ["f-pedigree", "pedigree"]]) {
    const select = doc.getElementById(id);
    assert.deepEqual(optionValues(select), GI.VALUES[name], id);
    assert.equal(select.options[0].textContent, "Not known", id);
    assert.equal(select.value, "UNKNOWN", id);
  }
  const radios = Array.from(doc.querySelectorAll("#f-parental-consanguinity input[type=radio]"));
  assert.deepEqual(radios.map((r) => r.value), GI.VALUES.tri);
  assert.deepEqual(radios.filter((r) => r.checked).map((r) => r.value), ["UNKNOWN"]);
});

jsdomTest("the earlier-test, earlier-variant and ancestry lists have their own 'none' and 'declined' values", async () => {
  const { doc } = await bootPage(PAGE_HTML);
  assert.deepEqual(optionValues(doc.getElementById("f-prior-tests-status")), GI.VALUES.prior_tests_status);
  assert.ok(optionValues(doc.getElementById("f-prior-tests-status")).includes("NONE_DONE"));
  assert.ok(optionValues(doc.getElementById("f-prior-variants-status")).includes("NONE_REPORTED"));
  assert.ok(optionValues(doc.getElementById("f-ancestry-status")).includes("DECLINED"));
});

jsdomTest("the only free-text boxes are the case code, the two years, the HPO and variant fields; nothing asks for a name, a date or a contact detail", async () => {
  const { doc } = await bootPage(PAGE_HTML);
  const boxes = Array.from(doc.querySelectorAll("input:not([type=checkbox]):not([type=radio]):not([type=file]), textarea")).map((n) => n.id).sort();
  assert.deepEqual(boxes, ["f-absent", "f-absent-paste", "f-case-ref", "f-intake-year", "f-present", "f-present-paste", "f-review-year", "f-variants"]);
  for (const node of doc.querySelectorAll("input")) assert.ok(!["date", "datetime-local", "email", "tel", "url", "password", "search"].includes(node.type), node.id + " has type " + node.type);
  assert.equal(doc.querySelectorAll("form").length, 0, "no <form>, so no submit");
  const boxed = Array.from(doc.querySelectorAll("input[type=checkbox][data-attest]"));
  assert.equal(boxed.length, 3);
  assert.ok(boxed.every((b) => b.checked === false), "the three confirmations start unticked");
});

jsdomTest("start-up asks for the HPO index only (same origin), uses no storage and opens nothing", async () => {
  const { log } = await bootPage(PAGE_HTML);
  assert.deepEqual(log.net, ["data/index.json.gz"]);
  assert.deepEqual(log.storage, []);
  assert.deepEqual(log.opened, []);
});

jsdomTest("S19 task 16 record: the controls without a hint paragraph are exactly the ones this audit names (today, and with the proposed change)", async () => {
  const applied = PAGE_HTML.includes('id="h-f-pedigree"');
  const changed = applied ? PAGE_HTML : PAGE_HTML.replace(PROPOSED_DIFF.from, PROPOSED_DIFF.to);
  if (!applied) assert.notEqual(changed, PAGE_HTML, "the line the proposed change replaces is in the page");
  const now = controlsWithoutHint((await bootPage(PAGE_HTML)).doc);
  const after = controlsWithoutHint((await bootPage(changed)).doc);
  assert.deepEqual(now, applied ? GAPS_AFTER_PROPOSED_CHANGE : GAPS_NOW);
  assert.deepEqual(after, GAPS_AFTER_PROPOSED_CHANGE, "with the proposed change the page lacks the hint for the eleven other controls only");
  console.log("# intake.html state: " + (applied ? "the proposed hint and link are applied" : "the proposed hint and link are NOT applied") + "; controls without a hint: " + now.join(", "));
});

jsdomTest("with the proposed change the pedigree hint links to pedigree.html and the page still boots, fills the lists and keeps every id unique", async () => {
  const changed = PAGE_HTML.includes('id="h-f-pedigree"') ? PAGE_HTML : PAGE_HTML.replace(PROPOSED_DIFF.from, PROPOSED_DIFF.to);
  const { doc } = await bootPage(changed);
  const link = doc.querySelector("#h-f-pedigree a");
  assert.equal(link.getAttribute("href"), "pedigree.html");
  assert.equal(doc.getElementById("f-pedigree").getAttribute("aria-describedby"), "h-f-pedigree");
  assert.deepEqual(optionValues(doc.getElementById("f-pedigree")), GI.VALUES.pedigree);
  const ids = Array.from(doc.querySelectorAll("[id]")).map((n) => n.id);
  assert.equal(new Set(ids).size, ids.length);
});
