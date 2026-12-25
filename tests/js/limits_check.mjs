// Pure-function tests for the limits and unknowns view (IMP78, SX3 row 17f). Run: node --test tests/js/limits_check.mjs
// Everything here is SYNTHETIC. The stored examples are copies of the SX3 example folder (docs/impl/IMP78/examples); a join of the embedded input must equal them byte for byte.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const L = createRequire(import.meta.url)(path.join(root, "web", "js", "limits.js"));
const ex = (name) => JSON.parse(fs.readFileSync(path.join(root, "docs", "impl", "IMP78", "examples", name), "utf8"));
const clone = (x) => JSON.parse(JSON.stringify(x));
const strip = (o) => { const c = { ...o }; delete c._label; delete c.synthetic_notice; return c; };
const INPUT = L.EXAMPLE_INPUT;
const PINNED = L.pinnedOf(INPUT);
const answered = () => L.joinView(INPUT, INPUT.dossier);
const nocard = () => L.joinView(INPUT, INPUT.dossier_nocard);

/* A copy of an output with a change, its hashes recomputed, so that a test reaches the rule it means to reach and not the hash check. */
function rehash(out) {
  const o = clone(out);
  if (o.view) {
    o.view.text = o.view.lines.map((l) => l.text).join("\n");
    o.view.text_sha256 = L.shaText(o.view.text);
    o.view.words = o.view.text.split(/\s+/).filter(Boolean).length;
  }
  o.output_hash = L.outputHashOf(o);
  return o;
}
const codes = (res) => res.errors.map((e) => e.code);

// ------------------------------------------------------------------ hashes and canonical JSON
test("sha256Hex equals the platform's own SHA-256 on empty, short, block-edge, long and non-ASCII strings", () => {
  const samples = ["", "abc", "a".repeat(55), "a".repeat(56), "a".repeat(63), "a".repeat(64), "a".repeat(65), "a".repeat(1000), "caf\u00e9 \u2014 \u{1F600} ".repeat(40), "line\nbreak\r\n"];
  for (const s of samples) assert.equal(L.sha256Hex(s), crypto.createHash("sha256").update(s, "utf8").digest("hex"), JSON.stringify(s.slice(0, 12)));
});

test("canon sorts keys, escapes non-ASCII in lower-case hex and prints the named float fields as floats", () => {
  assert.equal(L.canon({ b: 1, a: ["\u00e9", 1.5], card_coverage: 1, families: 1, words: 3 }), '{"a":["\\u00e9",1.5],"b":1,"card_coverage":1.0,"families":1.0,"words":3}');
  assert.equal(L.canon("\u2014\u007f\n"), '"\\u2014\\u007f\\n"');
  assert.equal(L.canon({ x: null, y: [true, false] }), '{"x":null,"y":[true,false]}');
});

// ------------------------------------------------------------------ the join equals the stored examples
test("the embedded input is the example file (without the notice field), so the page and the example cannot drift", () => {
  assert.deepEqual(INPUT, ex("17f_input.synthetic.json"));
  assert.equal(INPUT.synthetic_notice, "SYNTHETIC, not a real person");
});

for (const [name, key, label] of [["17f_view.synthetic.json", "dossier", "complete"], ["17f_view_nocard.synthetic.json", "dossier_nocard", "one card missing"]]) {
  test("the join of the " + label + " example equals the stored output, hash included", () => {
    const got = L.joinView(INPUT, INPUT[key]);
    const want = strip(ex(name));
    assert.deepEqual(got, want);
    assert.equal(L.canon(got), L.canon(want));
    assert.equal(got.output_hash, want.output_hash);
    assert.equal(L.outputHashOf(want), want.output_hash, "the stored hash recomputes");
  });
}

test("a template sentence that fails the wording check gives the stored refusal: no view, one event naming the rule family only", () => {
  const poisoned = clone(INPUT);
  poisoned.strings.h2 = ["What was ruled", "out"].join(" ");
  const got = L.joinView(poisoned, poisoned.dossier);
  const want = strip(ex("17f_view_refused.synthetic.json"));
  assert.deepEqual(got, want);
  assert.equal(got.view, null);
  assert.deepEqual(got.refusal_events[0].ids, ["ruled_out"]);
  assert.equal(L.outputHashOf(want), want.output_hash);
});

test("numbers of the complete example: 6 kinds, all shown, 510 words, grade 4.3, card coverage 1, not a draft", () => {
  const v = answered().view;
  assert.deepEqual([v.groups_total, v.groups_shown, v.more_kinds, v.words, v.fk_grade, v.card_coverage], [6, 6, 0, 510, 4.3, 1]);
  assert.deepEqual([v.draft, v.release_blocked, v.defect_logged], [false, false, false]);
  assert.equal(L.fkGrade(v.text).toFixed(1), "4.3");
});

test("a kind without a card gives the fixed no-card line, a draft, a blocked release, a logged defect and one event with no free text (SX3-D7 default (a))", () => {
  const out = nocard();
  assert.equal(out.status, "ABSTAINED");
  assert.equal(out.abstention.reason, "card_missing");
  assert.equal(out.view.draft && out.view.release_blocked && out.view.defect_logged, true);
  assert.match(out.view.text, /Step S10: no evidence was found\. This limit has no plain-language text yet\./);
  assert.deepEqual(out.refusal_events, [{ action: "refusal", stage: "S17", rule_id: "S17F-NOCARD", ids: ["S10/no_structure"] }]);
  assert.equal(L.UNMAPPED_CODE_POLICY, "fixed_line");
});

test("DEFAULT_ASSUMED SX3-D7: the other value that the page can build, refuse_page, changes the output; a value it cannot build is refused", () => {
  const dflt = L.joinView(INPUT, INPUT.dossier_nocard, { unmappedCode: "fixed_line" });
  const refuse = L.joinView(INPUT, INPUT.dossier_nocard, { unmappedCode: "refuse_page" });
  assert.notDeepEqual(dflt, refuse);
  assert.notEqual(dflt.view, null);
  assert.equal(refuse.view, null);
  assert.equal(refuse.abstention.reason, "card_missing");
  assert.ok(L.validateOutput(refuse, PINNED).ok, "the refusal is a valid output");
  assert.deepEqual(L.joinView(INPUT, INPUT.dossier, { unmappedCode: "refuse_page" }), answered(), "nothing changes when no card is missing");
  assert.throws(() => L.joinView(INPUT, INPUT.dossier_nocard, { unmappedCode: "raw_message" }));
  assert.deepEqual(L.UNMAPPED_CODE_POLICIES, ["fixed_line", "refuse_page"]);
});

test("more than twelve kinds are grouped under one fixed line and nothing is dropped silently (F10)", () => {
  const inp = clone(INPUT);
  const ledger = Array.from({ length: 15 }, (_, i) => ({ stage: "S" + String(i + 1).padStart(2, "0"), code: "SYN_CODE_" + String(i).padStart(2, "0"), a10_reason: "no_evidence_found", count: 1 }));
  inp.cards = ledger.map((e) => ({ key: { stage: e.stage, code: e.code }, a10_reason: "no_evidence_found", plain: clone(INPUT.cards[0].plain) }));
  const dossier = { ...clone(INPUT.dossier), ledger };
  assert.ok(L.validateInput(inp, dossier).ok);
  const out = L.joinView(inp, dossier);
  assert.deepEqual([out.view.groups_total, out.view.groups_shown, out.view.more_kinds], [15, 12, 3]);
  assert.ok(out.view.text.includes("3 more kinds of limit are listed in the full report."));
  const groups = L.groupsOf(inp, dossier);
  assert.equal(groups.length, 15);
  assert.deepEqual(groups.map((g) => g.listed), Array.from({ length: 15 }, (_, i) => i < 12));
  assert.ok(L.validateOutput(out, L.pinnedOf(inp)).ok);
});

test("groups are ordered by stage number then code, and each says whether it has a card", () => {
  const g = L.groupsOf(INPUT, INPUT.dossier_nocard);
  assert.deepEqual(g.map((x) => x.stage + "/" + x.code), ["S01/SET_TOO_LARGE", "S06/TISSUE_NOT_COVERED", "S07/S07-ABSTAIN-POWER", "S09/MECHANISM_UNKNOWN", "S10/no_structure", "S12/TARGET_DATA_SPARSE", "S14/GAP_ROW"]);
  assert.deepEqual(g.filter((x) => !x.hasCard).map((x) => x.code), ["no_structure"]);
});

// ------------------------------------------------------------------ the wording lint (stand-in) and the reading grade
test("lint finds every constructed positive, including zero-width and full-width evasions, and none of the neutral sentences", () => {
  const positives = ["The test was negative, so the change is ruled out.", "This person is healthy.", "We recommend starting treatment now.", "The patient is eligible for the trial.",
    "A diagnosis of the named disease is likely.", "No pathogenic variants were found.", "The result is reportable.", "This gene was excluded.", "It is urgent to act right away.",
    "The drug will help this person.", "You should see a doctor.", "The scan was normal.", "The change was ruled\u200b out.", "The result was \uff2e\uff25\uff27\uff21\uff34\uff29\uff36\uff25."];
  for (const s of positives) assert.ok(L.lintText(s).length > 0, s);
  const neutral = ["The platform looked at 3 genes and the data had gaps.", "This page is for research staff and advocates.", "Absence here is not evidence of absence in the person.",
    "Abstained means the platform declined to answer at its stated error target.", "No diagnosis is asserted by this document.", "Research use only; not a treatment recommendation.",
    "A person can add more features to the case.", "The data source was last updated before the as-of date.", "This limit does not mean that anything is wrong.", "The match was unclear."];
  for (const s of neutral) assert.deepEqual(L.lintText(s), [], s);
  assert.deepEqual(L.lintText("What was ruled out"), ["ruled_out"]);
  assert.deepEqual(L.lintText("A quoted title with a dose of text", true), ["dosing"], "a quoted source field skips every family except dosing");
});

test("a negator exempts a guarded word only inside its sentence and within sixty characters", () => {
  assert.deepEqual(L.lintText("This is not a treatment."), []);
  assert.deepEqual(L.lintText("This is not a plan. It is a treatment."), ["treatment"]);
  assert.deepEqual(L.lintText("No. " + "x".repeat(80) + " treatment"), ["treatment"]);
});

// VER24-IMP78-005: the stand-in lint had no family for the word safe, and the page-check line did not say that a negator lets a flagged word through. The negator rule is kept (the
// platform's own sentences deny safety in words); the two things the lint cannot do are named on the page.
test("the stand-in lint flags the word safe unless a negator stands near it, and the check line says what the stand-in does not do (VER24-IMP78-005)", () => {
  assert.deepEqual(L.lintText("It is safe to stop the medicine."), ["safety_claim"]);
  assert.deepEqual(L.lintText("The compound can safely be used."), ["safety_claim"]);
  assert.deepEqual(L.lintText("This does not mean that it is safe."), []);
  assert.deepEqual(L.lintText("One safety source was not checked."), [], "the word safety is not the word safe");
  const line = L.pageChecks(answered(), null).find((c) => c.id === "wording");
  assert.equal(line.state, "pass");
  assert.match(line.text, /^Stand-in wording check: no line was flagged\. /);
  assert.match(line.text, /negator such as not or no stands within 60 characters/);
  assert.match(line.text, /no check for instructions to stop a medicine/);
  assert.match(line.text, /The production check is the shared lint of F2b, not this page\.$/);
});

test("every fixed sentence of the example input passes the lint, and so does every card", () => {
  const texts = [];
  for (const k of Object.keys(INPUT.strings)) if (typeof INPUT.strings[k] === "string") texts.push(INPUT.strings[k]);
  texts.push(...Object.values(INPUT.strings.a10_plain), ...Object.values(INPUT.s17_fixed));
  for (const c of INPUT.cards) texts.push(...CARD_TEXT(c));
  for (const t of texts) assert.deepEqual(L.lintText(t), [], t);
  assert.ok(texts.length >= 40);
});
function CARD_TEXT(c) { return ["headline", "what_happened", "not_meaning", "what_would_change_it"].map((f) => c.plain[f]); }

test("the reading grade of the view and of each card is at most nine (F6)", () => {
  assert.ok(L.fkGrade(answered().view.text) <= L.MAX_GRADE);
  for (const c of INPUT.cards) assert.ok(L.fkGrade(CARD_TEXT(c).join(" ")) <= L.MAX_GRADE, c.key.code);
  assert.ok(L.fkGrade("Antidisestablishmentarianism characterizes institutionalization considerably, notwithstanding methodological heterogeneity.") > 9);
  assert.deepEqual(["a", "the", "table", "make", "tree", "rhythm"].map(L.syllables), [1, 1, 2, 1, 1, 1], "the vowel-group counter of the example script: a silent final e is dropped, a final le is kept");
});

// ------------------------------------------------------------------ validation of an output: the three stored examples pass; every mutation is refused
test("the three stored examples pass validation", () => {
  for (const n of ["17f_view.synthetic.json", "17f_view_nocard.synthetic.json", "17f_view_refused.synthetic.json"]) {
    const res = L.validateOutput(ex(n), PINNED);
    assert.deepEqual(res.errors, [], n);
    assert.equal(res.ok, true);
  }
});

const MUTATIONS = [
  ["an extra top-level part", (o) => { o.surprise = 1; }, "SHAPE"],
  ["a forbidden key nested in a pin", (o) => { o.pins[0].diagnosis = "x"; }, "FORBIDDEN"],
  ["a forbidden key nested in a line", (o) => { o.view.lines[3].recommendation = "x"; }, "FORBIDDEN"],
  ["a missing required part", (o) => { delete o.refusal_events; }, "SHAPE"],
  ["a wrong profile", (o) => { o.profile = "report"; }, "SHAPE"],
  ["a wrong status word", (o) => { o.status = "answered"; }, "SHAPE"],
  ["a wrong audience", (o) => { o.view.audience = "family"; }, "AUDIENCE"],
  ["an unknown section id", (o) => { o.view.lines[4].sec = "s9_other"; }, "SECTION"],
  ["sections out of order", (o) => { const a = o.view.lines.shift(); o.view.lines.push(a); }, "SECTION"],
  ["a changed text with the old hash", (o) => { o.view.text += " x"; }, "TEXT"],
  ["a changed footer", (o) => { o.view.footer.text += " x"; }, "NOTICE"],
  ["a changed footer hash", (o) => { o.view.footer.ruo_notice_sha256 = "sha256:" + "0".repeat(64); }, "HASH"],
  ["an answered output with an abstention", (o) => { o.abstention = { reason: "card_missing" }; }, "STATUS"],
  ["an answered output with a refusal event", (o) => { o.refusal_events = [{ action: "refusal", stage: "S17", rule_id: "S17F-LINT", ids: ["x"] }]; }, "STATUS"],
  ["a draft flag on an answered view", (o) => { o.view.draft = true; }, "STATUS"],
  ["a group count that does not add up", (o) => { o.view.more_kinds = 2; }, "COUNT"],
  ["a card coverage above one", (o) => { o.view.card_coverage = 1.5; }, "COUNT"],
  ["a line that is empty", (o) => { o.view.lines[2].text = "  "; }, "SHAPE"],
  ["a changed output hash", (o) => { o.output_hash = "sha256:" + "f".repeat(64); }, "HASH"],
  ["a malformed pin hash", (o) => { o.pins[0].sha256 = "sha256:abc"; }, "SHAPE"],
  ["a bad date", (o) => { o.knowledge_asof = "yesterday"; }, "SHAPE"]
];
for (const [label, mutate, code] of MUTATIONS) {
  test("validation refuses " + label + " with code " + code, () => {
    const o = clone(answered());
    mutate(o);
    const res = L.validateOutput(code === "HASH" && label.startsWith("a changed output") ? o : rehashIf(o, code), PINNED);
    assert.equal(res.ok, false, label);
    assert.ok(codes(res).includes(code), codes(res).join(",") + " for " + label);
  });
}
// A mutation is rehashed first unless the hash is the thing under test, so that the test reaches its own rule.
function rehashIf(o, code) { return code === "HASH" || code === "TEXT" || code === "NOTICE" ? withOutputHash(o) : rehash(o); }
function withOutputHash(o) { o.output_hash = L.outputHashOf(o); return o; }

test("VER24: the text hash is checked on its own; a changed line with a stale text_sha256 and a recomputed output_hash is refused at /view/text_sha256", () => {
  // No other rule can catch this file: the lines and the text agree, the output hash is right, only text_sha256 still belongs to the old wording.
  const o = clone(answered());
  o.view.lines[2].text += " x";
  o.view.text = o.view.lines.map((l) => l.text).join("\n");
  o.view.words = o.view.text.split(/\s+/).filter(Boolean).length;
  o.output_hash = L.outputHashOf(o);
  const res = L.validateOutput(o, PINNED);
  assert.equal(res.ok, false);
  assert.ok(res.errors.some((e) => e.code === "HASH" && e.pointer === "/view/text_sha256"), codes(res).join(","));
});

test("an abstained output must carry the fixed text of its reason, and the event must name the rule of that reason", () => {
  const base = nocard();
  const bad = (mutate) => { const o = clone(base); mutate(o); return L.validateOutput(rehash(o), PINNED); };
  assert.ok(L.validateOutput(base, PINNED).ok);
  assert.ok(codes(bad((o) => { o.abstention.detail = "Gene X has a problem."; })).includes("ABSTENTION"));
  assert.ok(codes(bad((o) => { o.abstention.next_action = "Do something else."; })).includes("ABSTENTION"));
  assert.ok(codes(bad((o) => { o.abstention.resolves_with = "anything"; })).includes("ABSTENTION"));
  assert.ok(codes(bad((o) => { o.abstention.reason = "other"; })).includes("ABSTENTION"));
  assert.ok(codes(bad((o) => { o.refusal_events[0].rule_id = "S17F-LINT"; })).includes("ABSTENTION"));
  assert.ok(codes(bad((o) => { o.refusal_events[0].ids = ["a free text id"]; })).includes("SHAPE"));
  assert.ok(codes(bad((o) => { o.refusal_events[0].extra = 1; })).includes("SHAPE"));
  assert.ok(codes(bad((o) => { o.view.release_blocked = false; })).includes("STATUS"));
  const refused = ex("17f_view_refused.synthetic.json");
  const o = clone(refused);
  o.view = nocard().view;
  assert.ok(codes(L.validateOutput(rehash(o), PINNED)).includes("STATUS"), "a page that failed the wording check carries no view");
});

test("a fixed statement missing from the last section is refused, and so is a line that fails the stand-in wording check", () => {
  const o = clone(answered());
  o.view.lines = o.view.lines.filter((l) => l.text !== INPUT.s17_fixed.no_dx);
  assert.ok(codes(L.validateOutput(rehash(o), PINNED)).includes("FIXED"));
  const p = clone(answered());
  p.view.lines[1].text = "This page says the finding is ruled out.";
  const res = L.validateOutput(rehash(p), PINNED);
  assert.ok(codes(res).includes("LINT"));
  assert.ok(!JSON.stringify(res.errors).includes("finding is ruled"), "the error names the rule family and the place, never the refused text");
});

test("error messages never repeat the text of the file: a marker in a refused value does not come back", () => {
  const marker = "ZZ-MARKER-ZZ";
  const o = clone(answered());
  o.view.lines[2].text = "Fine words " + marker + " and the finding is excluded here.";
  o.view.audience = marker;
  o.pins[0][marker] = marker;
  const res = L.validateOutput(rehash(o), PINNED);
  assert.equal(res.ok, false);
  const flat = JSON.stringify(res.errors);
  assert.ok(flat.includes("/pins/0/" + marker), "a key name may appear in a pointer (it is drawn as text)");
  assert.ok(!flat.replace(/\/pins\/0\/ZZ-MARKER-ZZ/g, "").includes(marker), "a value never appears");
});

test("validation of a non-object, a list and null fails closed", () => {
  for (const v of [null, [], 5, "x", undefined]) assert.equal(L.validateOutput(v, PINNED).ok, false);
});

// VER24-IMP78-002: the no-extra-fields rule exempted every key that starts with an underscore, and a key named __proto__ never reached the hash body (assigning it to a plain object
// changes the prototype and adds no key), so such a file passed while the page listed the rule as passed. Only the two label keys are exempt now, by name.
test("an extra top-level key is refused when it starts with an underscore, __proto__ included; the two label keys stay allowed (VER24-IMP78-002)", () => {
  const stored = ex("17f_view.synthetic.json");
  assert.ok(L.validateOutput(stored, PINNED).ok, "the stored example carries _label and synthetic_notice and is valid");
  const proto = JSON.parse(JSON.stringify(stored).replace(/^\{/, '{"__proto__":{"x":1},'));
  assert.ok(Object.prototype.hasOwnProperty.call(proto, "__proto__"), "JSON.parse keeps __proto__ as an own key");
  const res = L.validateOutput(proto, PINNED);
  assert.equal(res.ok, false);
  assert.ok(res.errors.some((e) => e.code === "SHAPE" && e.pointer === "/__proto__"), JSON.stringify(res.errors.slice(0, 3)));
  assert.notEqual(L.outputHashOf(proto), L.outputHashOf(stored), "the hash body holds a __proto__ key as a key");
  const extra = L.validateOutput(rehash({ ...stored, _extra: 1 }), PINNED);
  assert.equal(extra.ok, false);
  assert.ok(extra.errors.some((e) => e.pointer === "/_extra"), JSON.stringify(extra.errors.slice(0, 3)));
});

// ------------------------------------------------------------------ validation of the join input
test("the join input is checked: allow-listed keys only, every fixed sentence, cards with five fields, reasons with plain wording", () => {
  assert.ok(L.validateInput(INPUT, INPUT.dossier).ok);
  assert.ok(L.validateInput(INPUT, INPUT.dossier_nocard).ok);
  const bad = (mutate) => { const i = clone(INPUT); const d = clone(INPUT.dossier); mutate(i, d); return L.validateInput(i, d); };
  assert.equal(bad((i, d) => { d.ledger[0].gene = "X"; }).ok, false, "a gene field cannot enter the ledger");
  assert.equal(bad((i, d) => { d.extra = 1; }).ok, false);
  assert.equal(bad((i, d) => { d.ledger[0].count = 0; }).ok, false);
  assert.equal(bad((i, d) => { d.ledger[0].a10_reason = "invented_reason"; }).ok, false);
  assert.equal(bad((i, d) => { d.ledger[0].stage = "gene"; }).ok, false);
  assert.equal(bad((i, d) => { d.ledger[0].code = "a code with spaces"; }).ok, false);
  assert.equal(bad((i, d) => { delete i.cards[0].plain.not_meaning; }).ok, false);
  assert.equal(bad((i, d) => { i.cards[0].plain.extra = "x"; }).ok, false);
  assert.equal(bad((i, d) => { delete i.strings.no_rec; }).ok, false);
  assert.equal(bad((i, d) => { d.modalities_not_assessed.push("unknown_kind"); }).ok, false);
  assert.equal(bad((i, d) => { i.diagnosis = "x"; }).ok, false);
  assert.equal(L.validateInput(null, null).ok, false);
  assert.equal(L.validateInput(INPUT, INPUT.dossier_nocard).errors.length, 0);
});

test("no ledger key, line or event of any output can hold a gene, a case id or a feature id (F8)", () => {
  for (const out of [answered(), nocard()]) {
    const text = JSON.stringify(out);
    assert.ok(!/HP:\d/.test(text) && !/SYN/.test(text.replace(/SYN-CARDS-0\.0\.1|synthetic_card_catalogue/g, "")) && !/[A-Z]{2,}[0-9]*_[A-Z]/.test(out.view.text));
  }
});

// ------------------------------------------------------------------ files that are opened
test("a file that is too large or is not JSON is refused with a code, and a valid file is parsed", () => {
  assert.equal(L.parseOutputText("x".repeat(L.MAX_FILE_BYTES + 1)).errors[0].code, "SIZE");
  assert.equal(L.parseOutputText("{not json").errors[0].code, "JSON");
  assert.equal(L.parseOutputText("{\"a\":1}").ok, true);
  assert.equal(L.MAX_FILE_BYTES, 2000000);
});

test("the page checks list says what was checked and what was not; the reading-grade line fails above the limit", () => {
  const ok = L.pageChecks(answered(), null);
  assert.ok(ok.every((c) => c.state !== "fail"));
  assert.ok(ok.some((c) => c.id === "not_checked"));
  const long = clone(answered());
  long.view.fk_grade = 12;
  assert.equal(L.pageChecks(long, null).find((c) => c.id === "grade").state, "fail");
  assert.equal(L.pageChecks(nocard(), null).find((c) => c.id === "cards").state, "note");
  assert.equal(L.pageChecks(ex("17f_view_refused.synthetic.json"), null).find((c) => c.id === "no_view").state, "note");
});

test("the templates of the two 17f reasons equal the stored abstentions", () => {
  assert.equal(L.TEMPLATES.lint_refused.detail, ex("17f_view_refused.synthetic.json").abstention.detail);
  assert.equal(L.TEMPLATES.card_missing.detail.replace("{n}", "2"), ex("17f_view_nocard.synthetic.json").abstention.detail);
  assert.equal(L.TEMPLATES.card_missing.next_action, ex("17f_view_nocard.synthetic.json").abstention.next_action);
  assert.deepEqual(L.SECTION_IDS, ["s0_title", "s1_looked_at", "s2_not_looked_at", "s3_not_answered", "s4_could_change", "s5_please_read"]);
  assert.deepEqual(L.FORBIDDEN_KEYS, ["diagnosis", "dose", "route", "eligibility", "recommendation", "name", "contact"]);
});

// ------------------------------------------------------------------ the producing package's own sample (the casebook package writes the 17f view)
// A page that cannot open what its producer writes is not joined to it: these tests load the package's input and its golden outputs into the page.
const CASEBOOK = path.join(root, "packages", "genoarch_casebook", "examples");
const haveCasebook = fs.existsSync(path.join(CASEBOOK, "17f_input.synthetic.json"));
const pkg = (...parts) => JSON.parse(fs.readFileSync(path.join(CASEBOOK, ...parts), "utf8"));
const bare = (o) => { const c = clone(o); delete c._label; delete c.synthetic_notice; return c; };

test("the casebook package's own input passes the page's input checks, and its lint block is ignored", { skip: !haveCasebook }, () => {
  const inp = pkg("17f_input.synthetic.json");
  assert.ok("lint" in inp);
  assert.deepEqual(L.validateInput(inp, inp.dossier), { ok: true, errors: [] });
  assert.deepEqual(L.validateInput(inp, inp.dossier_nocard), { ok: true, errors: [] });
});

test("the page's join under the platform hash form equals the casebook package's golden views, hash included", { skip: !haveCasebook }, () => {
  const inp = pkg("17f_input.synthetic.json");
  for (const [dossier, golden] of [["dossier", "17f_view.json"], ["dossier_nocard", "17f_view_nocard.json"]]) {
    const out = L.joinView(inp, inp[dossier], { hashScheme: "platform" });
    assert.equal(L.canon(bare(out)), L.canon(bare(pkg("golden", golden))), golden);
    assert.equal(out.output_hash, pkg("golden", golden).output_hash, golden);
  }
});

test("the page opens the casebook package's golden outputs: the hash is accepted in its platform form, and a changed word is still refused", { skip: !haveCasebook }, () => {
  const inp = pkg("17f_input.synthetic.json");
  for (const golden of ["17f_view.json", "17f_view_nocard.json", "17f_view_refused.json"]) {
    const out = pkg("golden", golden);
    const res = L.validateOutput(out, L.pinnedOf(inp));
    assert.deepEqual(res, { ok: true, errors: [] }, golden);
    assert.equal(L.hashSchemeOf(out), "platform", golden);
  }
  const bad = pkg("golden", "17f_view.json");
  bad.view.lines[3].text = bad.view.lines[3].text + " extra";
  assert.ok(codes(L.validateOutput(bad, L.pinnedOf(inp))).includes("HASH"));
});

test("the stored SX3 examples carry the other written form of the hash; the page accepts it too, and writes it by default", () => {
  assert.deepEqual(L.HASH_SCHEMES, ["sx3_example", "platform"]);
  assert.equal(L.OUTPUT_HASH_SCHEME, "sx3_example");
  const stored = ex("17f_view.synthetic.json");
  assert.equal(L.hashSchemeOf(stored), "sx3_example");
  const a = L.joinView(INPUT, INPUT.dossier);
  const b = L.joinView(INPUT, INPUT.dossier, { hashScheme: "platform" });
  assert.equal(L.hashSchemeOf(a), "sx3_example");
  assert.equal(L.hashSchemeOf(b), "platform");
  assert.notEqual(a.output_hash, b.output_hash);
  assert.deepEqual({ ...bare(a), output_hash: null }, { ...bare(b), output_hash: null }, "only the written form of the hash differs, never the content");
  assert.throws(() => L.joinView(INPUT, INPUT.dossier, { hashScheme: "other" }));
  assert.equal(L.validateOutput(b, PINNED).ok, true);
});

test("the platform canonical form prints an integral float as an integer and writes text as raw characters", () => {
  assert.equal(L.canonPlatform({ b: 1.0, a: "caf\u00e9", c: [1e21, 0.5, -0] }), '{"a":"caf\u00e9","b":1,"c":[1e+21,0.5,0]}');
  assert.equal(L.canon({ fk_grade: 1.0, a: "caf\u00e9" }), '{"a":"caf\\u00e9","fk_grade":1.0}');
});
