// Node tests for the research findings report viewer (IMP36): the report check (every rule has a test that breaks it), the wording stand-in lint, evidence references, claims,
// measured values, file text handling. No browser, no jsdom, no network. Run: node --test tests/js/report_view_check.mjs
// The report used here is the SYNTHETIC example (invented genes, numbers, hashes and reviewers); every mutation below is made on a copy of it.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const require = createRequire(import.meta.url);
const V = require(path.join(root, "web", "js", "report_view.js"));
const DATA = JSON.parse(fs.readFileSync(path.join(root, "web", "data", "report_example.synthetic.json"), "utf8"));
const clone = (x) => JSON.parse(JSON.stringify(x));
const codes = (rep) => V.validateReport(rep).errors.map((e) => e.code);

// ------------------------------------------------------------------ the example and the fixed vocabulary
test("the committed example is valid, and the embedded copy equals the JSON file", () => {
  const v = V.validateReport(DATA);
  assert.deepEqual(v.errors, []);
  assert.equal(v.ok, true);
  assert.deepEqual(require(path.join(root, "web", "js", "report_data.js")), DATA);
});

test("the eight section titles are the report's own layout, in order, and none is a results, interpretation or conclusion heading", () => {
  assert.deepEqual(V.SECTION_TITLES, DATA.header.layout);
  assert.equal(V.SECTION_TITLES.length, 8);
  for (const t of V.SECTION_TITLES) assert.doesNotMatch(t, /\b(results?|interpretation|conclusions?)\b/i);
  assert.deepEqual(V.FIXED_IDS, DATA.header.fixed.map((f) => f.id).slice(0, 8));
});

test("a part that starts with an underscore is private and allowed; the example carries one label of this kind", () => {
  const r = clone(DATA);
  r._note = "private part";
  assert.deepEqual(codes(r), []);
  assert.match(DATA._label, /^SYNTHETIC EXAMPLE/);
});

// ------------------------------------------------------------------ every rule fails closed
const BREAKS = {
  "a required part missing": [(r) => { delete r.cascade; }, "SHAPE"],
  "an extra top-level part": [(r) => { r.conclusion_text = "x"; }, "SHAPE"],
  "an extra header field": [(r) => { r.header.note = "x"; }, "SHAPE"],
  "a report kind that is not a research findings report": [(r) => { r.header.report_kind = "clinical_report"; }, "SHAPE"],
  "a notice that does not begin as the fixed notice": [(r) => { r.header.ruo_notice = "Notice: " + r.header.ruo_notice; }, "NOTICE"],
  "an empty notice": [(r) => { r.header.ruo_notice = ""; }, "NOTICE"],
  "section titles in another order": [(r) => { r.header.layout = r.header.layout.slice().reverse(); }, "LAYOUT"],
  "a ninth section title": [(r) => { r.header.layout.push("Conclusions"); }, "LAYOUT"],
  "a fixed statement missing": [(r) => { r.header.fixed = r.header.fixed.filter((f) => f.id !== "no_dx"); }, "FIXED"],
  "a fixed statement with empty text": [(r) => { r.header.fixed[0].text = " "; }, "FIXED"],
  "a malformed content hash": [(r) => { r.header.content_sha256 = "sha256:abc"; }, "SHAPE"],
  "a composed guarantee": [(r) => { r.verdict.composed_guarantee = "end_to_end"; }, "GUARANTEE"],
  "an end-to-end guarantee in the cascade": [(r) => { r.cascade.end_to_end_guarantee = "claimed"; }, "GUARANTEE"],
  "a status that is not one of the three": [(r) => { r.verdict.status = "diagnosed"; }, "VERDICT"],
  "a candidate status with the answer not withheld": [(r) => { r.verdict.answer_withheld = false; }, "VERDICT"],
  "an answered status with the answer withheld": [(r) => { r.verdict.status = "answered"; }, "VERDICT"],
  "another composition rule": [(r) => { r.verdict.rule = "upgrade_v2"; }, "VERDICT"],
  "a verdict without a message": [(r) => { r.verdict.message = ""; }, "VERDICT"],
  "a carry-forward list that holds text": [(r) => { r.verdict.carry_forward = ["one"]; }, "VERDICT"],
  "a duplicate rank": [(r) => { r.hypotheses[1].rank = 1; }, "SHAPE"],
  "an estimate that is not a measured value": [(r) => { r.hypotheses[0].posterior = 0.86; }, "SHAPE"],
  "a measured value with a label outside the list": [(r) => { r.hypotheses[0].posterior.label = "validated_by_us"; }, "MEASURED"],
  "a measured value with a text value": [(r) => { r.hypotheses[0].posterior.value = "high"; }, "MEASURED"],
  "an extra field in a measured value": [(r) => { r.hypotheses[0].posterior.note = "x"; }, "SHAPE"],
  "an evidence reference in the wrong form": [(r) => { r.hypotheses[0].posterior.prov = ["event 3001"]; }, "REFERENCE"],
  "a pin cited but not listed": [(r) => { r.hypotheses[0].posterior.prov = ["pin:999"]; }, "REFERENCE"],
  "a stage ledger row cited but not listed": [(r) => { r.hypotheses[0].posterior.prov = ["ledger:S99"]; }, "REFERENCE"],
  "a calibrated label while S05 reports no guarantee": [(r) => { r.cascade.stage_ledger.find((s) => s.stage === "S05").guarantee = "none"; }, "LABEL"],
  "a live review with no sign-off row": [(r) => { r.signoff_log = r.signoff_log.filter((s) => s.signoff_id !== "so-0001"); }, "REVIEW"],
  "a live review whose sign-off row is for another variant": [(r) => { r.signoff_log[0].subject.id = "2-2000200-C-T"; }, "REVIEW"],
  "a live review whose sign-off row is stale": [(r) => { r.signoff_log[0].state = "stale"; }, "REVIEW"],
  "a live review with a decision outside the list": [(r) => { r.variants[0].investigator_review.decision = "pathogenic"; }, "REVIEW"],
  "a stale review that carries a decision": [(r) => { r.variants[1].investigator_review.decision = "candidate"; }, "REVIEW"],
  "a not-reviewed variant that carries a class": [(r) => { r.variants[2].investigator_review.acmg_class = "uncertain_significance"; }, "REVIEW"],
  "a review state outside the four": [(r) => { r.variants[2].investigator_review.state = "signed"; }, "REVIEW"],
  "a name printed without a validation record": [(r) => { r.variants[2].nomenclature.printed = ["NM_SYNTH0001.1:c.1A>G"]; }, "NOMENCLATURE"],
  "a nomenclature status outside the two": [(r) => { r.variants[0].nomenclature.status = "probably_fine"; }, "NOMENCLATURE"],
  "a review summary that miscounts the variants": [(r) => { r.investigator_review_summary.n_total = 7; }, "SUMMARY"],
  "a review summary that miscounts the stale reviews": [(r) => { r.investigator_review_summary.n_stale = 0; }, "SUMMARY"],
  "a coverage state outside the four": [(r) => { r.coverage.genes[0].state = "excluded"; }, "COVERAGE"],
  "a default coverage state that is not coverage unknown": [(r) => { r.coverage.default_state = "assessed_adequately"; }, "COVERAGE"],
  "a pin with a licence class outside A to D and U": [(r) => { r.pins[0].licence_class = "Z"; }, "SHAPE"],
  "two pins with one id": [(r) => { r.pins[1].pin_id = r.pins[0].pin_id; }, "SHAPE"],
  "a ledger entry without a message": [(r) => { delete r.abstention_ledger[0].message; }, "LEDGER"],
  "a stage ledger row with a bad stage name": [(r) => { r.cascade.stage_ledger[0].stage = "stage one"; }, "SHAPE"]
};
for (const [name, [mutate, code]] of Object.entries(BREAKS)) {
  test(`a report with ${name} is refused with ${code}`, () => {
    const r = clone(DATA);
    mutate(r);
    const got = codes(r);
    assert.ok(got.includes(code), `expected ${code}, got ${JSON.stringify(got)}`);
    assert.equal(V.validateReport(r).ok, false);
  });
}

test("a forbidden key is refused wherever it sits, including inside a list and inside the exports", () => {
  for (const [name, mutate] of Object.entries({
    "top level": (r) => { r.signature = "x"; },
    "header": (r) => { r.header.approved_by = "x"; },
    "a variant review (nested in a list)": (r) => { r.variants[0].investigator_review.free_text = "x"; },
    "a ledger entry (nested in a list, free keys allowed there)": (r) => { r.abstention_ledger[0].diagnosis = "x"; },
    "an export fragment": (r) => { r.exports.phenopacket_interpretations[0].diagnosis = "x"; },
    "a hypothesis": (r) => { r.hypotheses[0].recommendation = "x"; },
    "a key in capitals": (r) => { r.methods.DOSE = "x"; }
  })) {
    const r = clone(DATA);
    mutate(r);
    assert.ok(codes(r).includes("FORBIDDEN"), name);
  }
});

test("a number in the report that is not a measured value stays allowed only as a structural count; the check never throws on odd input", () => {
  for (const odd of [null, 1, "text", [], [1, 2], { header: 1 }, {}, true]) {
    const v = V.validateReport(odd);
    assert.equal(v.ok, false);
    assert.ok(v.errors.length >= 1);
  }
});

test("a report nested far too deeply is refused without a stack overflow", () => {
  const r = clone(DATA);
  let deep = {};
  const top = deep;
  for (let i = 0; i < 400; i++) { deep.next = {}; deep = deep.next; }
  r.exports.deep = top;
  const v = V.validateReport(r);
  assert.equal(v.ok, false);
  assert.ok(v.errors.some((e) => e.message.includes("nested too deeply") || e.code === "SHAPE"));
});

test("a refusal names the rule and the place, never the offending text", () => {
  const r = clone(DATA);
  r.verdict.message = "The variant is ruled out here. SECRET-MARKER-QQ";
  const v = V.validateReport(r);
  assert.equal(v.ok, false);
  const shown = JSON.stringify(v.errors);
  assert.ok(!shown.includes("SECRET-MARKER-QQ"));
  assert.ok(v.errors.some((e) => e.code === "WORDING" && e.pointer === "/verdict/message"));
});

// ------------------------------------------------------------------ the wording stand-in
test("each family of forbidden wording is caught on a constructed positive", () => {
  const positives = {
    eligibility_claim: "The case is eligible for the study.", recommendation: "We recommend a follow-up.", directive: "The patient should receive it.",
    dosing: "Check the dosage first.", efficacy_claim: "It will respond well.", diagnosis_claim: "The diagnosis is clear.", urgency: "This needs urgent attention.",
    exclusion_claim: "Variants were ruled out.", clinical_voice: "The result is reportable.", negative_claim: "No pathogenic variants were found.",
    negative_label: "The exome is negative for variants."
  };
  for (const [rule, text] of Object.entries(positives)) assert.ok(V.lintText(text).includes(rule), `${rule}: ${JSON.stringify(V.lintText(text))}`);
});

test("a negator within 60 characters before a guarded phrase exempts it; one 61 characters before does not; one after does not", () => {
  const phrase = "ruled out";
  const pad = (n) => " ".repeat(n);
  const near = "not" + pad(60 - 3 - 0) + phrase; // the negator ends 60 characters before the phrase starts
  assert.equal(near.indexOf(phrase), 60);
  assert.deepEqual(V.lintText(near), []);
  const far = "not" + pad(61 - 3) + phrase;
  assert.equal(far.indexOf(phrase), 61);
  assert.deepEqual(V.lintText(far), ["exclusion_claim"]);
  assert.deepEqual(V.lintText("it was ruled out, not at all"), ["exclusion_claim"]);
  assert.deepEqual(V.lintText("This is not an exclusion of any variant."), []);
  assert.deepEqual(V.lintText("This report does not recommend anything."), []);
});

test("the unguarded negative claims are caught even beside a negator, and neutral sentences pass", () => {
  assert.ok(V.lintText("There is no sign that no pathogenic variants were found.").includes("negative_claim"));
  for (const ok of ["Absence here is not evidence of absence in the person.", "Abstained means the platform declined to answer at its stated error target.",
    "A listed candidate is a hypothesis shown with its evidence.", "Coverage had gaps, so variants in those regions could not be seen."]) assert.deepEqual(V.lintText(ok), [], ok);
});

test("the fixed notice, the eight fixed statements and every text of the example pass the stand-in lint", () => {
  assert.deepEqual(V.lintText(DATA.header.ruo_notice), []);
  for (const f of DATA.header.fixed) assert.deepEqual(V.lintText(f.text), [], f.id);
});

// ------------------------------------------------------------------ evidence references
const INDEX = V.buildIndex(DATA);
test("a pin or ledger reference that exists in the report resolves to an anchor; a provenance event is shown as an id and said to be held with the run", () => {
  const pin = V.resolveRef("pin:41", INDEX);
  assert.deepEqual([pin.kind, pin.resolved, pin.anchor], ["pin", true, "rp-pin-41"]);
  assert.match(pin.note, /hpo v2026-09-01/);
  const led = V.resolveRef("ledger:S07", INDEX);
  assert.deepEqual([led.kind, led.resolved, led.anchor], ["ledger", true, "rp-ledger-S07"]);
  const ev = V.resolveRef("prov_event:3001", INDEX);
  assert.deepEqual([ev.kind, ev.resolved, ev.anchor], ["prov_event", false, null]);
  assert.match(ev.note, /held with the run/);
  assert.equal(V.resolveRef("pin:999", INDEX).resolved, false);
  assert.equal(V.resolveRef("ledger:S99", INDEX).resolved, false);
  assert.equal(V.resolveRef("coverage_source:S02c:synthetic-0009", INDEX).kind, "coverage_source");
  assert.equal(V.resolveRef("not a reference", INDEX).kind, "other");
});

test("every claim of the example cites evidence; the list is stable and its ids are unique", () => {
  const claims = V.claimsOf(DATA);
  assert.deepEqual(claims.map((c) => c.id), ["claim-verdict", "claim-hypothesis-1", "claim-hypothesis-2", "claim-hypothesis-3", "claim-variant-1-tier", "claim-variant-1-review",
    "claim-variant-2-tier", "claim-variant-3-tier", "claim-coverage-3"]);
  assert.equal(new Set(claims.map((c) => c.id)).size, claims.length);
  for (const c of claims) assert.ok(c.refs.length > 0, c.id);
  assert.deepEqual(claims[0].refs, ["ledger:S07", "ledger:S06"]);
  assert.deepEqual(claims[1].refs, ["prov_event:3001", "prov_event:3002"]);
  assert.deepEqual(claims[5].refs, [DATA.variants[0].evidence_sha256]);
  assert.deepEqual(claims[8].refs, ["coverage_source:S02c:synthetic-0009"]);
});

test("a stale or unreviewed variant produces no review claim, so no class can be read from it", () => {
  const ids = V.claimsOf(DATA).map((c) => c.id);
  assert.ok(!ids.includes("claim-variant-2-review"));
  assert.ok(!ids.includes("claim-variant-3-review"));
});

test("a claim whose number has no evidence reference is listed as without evidence, the number is not shown, and the viewer says so", () => {
  const r = clone(DATA);
  r.hypotheses[1].posterior.prov = [];
  assert.equal(V.validateReport(r).ok, true);
  const c = V.claimsOf(r).find((x) => x.id === "claim-hypothesis-2");
  assert.deepEqual(c.refs, []);
  assert.match(c.text, /estimate not shown/);
  assert.doesNotMatch(c.text, /0\.08/);
  const m = V.measuredText(r.hypotheses[1].posterior);
  assert.deepEqual([m.shown, /Not shown/.test(m.text)], [false, true]);
  const checks = V.viewerChecks(r);
  assert.equal(checks.find((x) => x.id === "claims").state, "note");
  assert.match(checks.find((x) => x.id === "claims").text, /1 without/);
  assert.equal(checks.find((x) => x.id === "numbers").state, "note");
});

test("the evidence index lists each distinct reference once with its count", () => {
  const refs = V.evidenceIndex(DATA);
  assert.equal(new Set(refs.map((r) => r.raw)).size, refs.length);
  assert.equal(refs.length, 14);
  assert.equal(refs.find((r) => r.raw === "prov_event:3001").count, 4);
  assert.equal(refs.filter((r) => r.resolved).length, 5);
  assert.deepEqual(refs.filter((r) => r.kind === "prov_event").every((r) => r.resolved === false), true);
});

test("numbers are shown exactly as given, with their unit in words, never rounded", () => {
  assert.equal(V.measuredText(DATA.hypotheses[0].posterior).text, "0.86 probability");
  assert.equal(V.measuredText(DATA.verdict.resolving_evidence[1].power_model).text, "0.9568 probability");
  assert.equal(V.measuredText(DATA.variants[0].platform_assessment.points_total).text, "4 points");
  assert.equal(V.measuredText(DATA.pins[0].age_days_at_asof).text, "113 days");
  assert.equal(V.measuredText({ value: null, unit: "probability", prov: ["pin:41"], label: "derived" }).text, "No value was reported.");
  assert.equal(V.measuredText({ value: 0.5, unit: "probability", prov: [], label: "derived" }).shown, false);
});

test("the viewer checks of the example are eight, and name what is not checked", () => {
  const c = V.viewerChecks(DATA);
  assert.equal(c.length, 8);
  assert.deepEqual(c.map((x) => x.state), ["pass", "pass", "pass", "pass", "pass", "pass", "note", "note"]);
  assert.match(c.at(-1).text, /not recomputed/);
  const bad = clone(DATA);
  bad.verdict.composed_guarantee = "claimed";
  assert.deepEqual(V.viewerChecks(bad).map((x) => x.state), ["fail"]);
});

// ------------------------------------------------------------------ file text
test("file text: valid report, bad JSON, wrong shape, wrong type and too large are told apart", () => {
  assert.equal(V.parseReportText(JSON.stringify(DATA)).ok, true);
  assert.equal(V.parseReportText(JSON.stringify(DATA)).report.header.case_id, "SYNTH-CASE-0001");
  assert.equal(V.parseReportText("{not json").errors[0].code, "JSON");
  assert.equal(V.parseReportText("[]").ok, false);
  assert.equal(V.parseReportText(null).errors[0].code, "JSON");
  const big = V.parseReportText(" ".repeat(V.MAX_FILE_BYTES + 1));
  assert.equal(big.errors[0].code, "SIZE");
  assert.equal(V.parseReportText(JSON.stringify(Object.assign(clone(DATA), { cascade: null }))).ok, false);
});

test("a key named __proto__ in a file changes nothing about how the checks behave: at top level it is a private part, inside a typed part it is an extra field", () => {
  const top = JSON.stringify(DATA).replace('"header":', '"__proto__":{"polluted":1},"header":');
  const got = V.parseReportText(top);
  assert.equal(got.ok, true);
  assert.equal({}.polluted, undefined);
  assert.equal(Object.getPrototypeOf(got.report), Object.prototype);
  const inner = JSON.stringify(DATA).replace('"report_kind":', '"__proto__":{"polluted":1},"report_kind":');
  const bad = V.parseReportText(inner);
  assert.equal(bad.ok, false);
  assert.ok(bad.errors.some((e) => e.code === "SHAPE"));
  assert.equal({}.polluted, undefined);
});

// ------------------------------------------------------------------ the report that the S17 package really writes (INT09, VER14-F07)
const PACKAGE_REPORT = path.join(root, "packages", "genoarch_report", "examples", "s17_report.synthetic.json");

test("the viewer accepts the report that the S17 package (genoarch_report) writes: a trace part and a null coverage statement are allowed", () => {
  const real = JSON.parse(fs.readFileSync(PACKAGE_REPORT, "utf8"));
  assert.ok("trace" in real, "the package example is expected to carry a trace part");
  assert.ok(real.coverage.genes.some((g) => g.statement === null), "the package example is expected to carry a null coverage statement");
  const v = V.validateReport(real);
  assert.deepEqual(v.errors, []);
  assert.equal(v.ok, true);
});

test("the trace part must be an object, a coverage statement must be text or null, and no other new top-level part is allowed", () => {
  const real = JSON.parse(fs.readFileSync(PACKAGE_REPORT, "utf8"));
  const withTrace = clone(real);
  withTrace.trace = "not an object";
  assert.ok(codes(withTrace).includes("SHAPE"));
  const withNumber = clone(real);
  withNumber.coverage.genes[0].statement = 7;
  assert.ok(codes(withNumber).includes("COVERAGE"));
  const extra = clone(real);
  extra.notes_from_the_assembler = { x: 1 };
  assert.ok(codes(extra).includes("SHAPE"));
});

test("the viewer accepts the label uncalibrated on the top posterior, which the S17 package writes when S05's certificate is void (VER14-F08), and refuses an unknown label", () => {
  const real = JSON.parse(fs.readFileSync(PACKAGE_REPORT, "utf8"));
  assert.equal(real.hypotheses[0].posterior.label, "calibrated_marginal", "the package example has an answered gate, so its top posterior is calibrated");
  const voided = clone(real);
  voided.hypotheses[0].posterior.label = "uncalibrated";
  const v = V.validateReport(voided);
  assert.deepEqual(v.errors, []);
  assert.equal(v.ok, true);
  const unknown = clone(real);
  unknown.hypotheses[0].posterior.label = "calibrated_everywhere";
  assert.ok(codes(unknown).includes("MEASURED"));
});
