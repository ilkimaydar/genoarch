// Pure tests of the pedigree form editor (IMP77), under Node, no DOM: PED reader and writer, the structural validator (one test per code), the form-import rules, the CaseSpec
// member pseudonyms, the intake suggestion, the drawing rows, settings that change the output, and a read of the script for what it must never contain.
// Run: node --test tests/js/pedigree_check.mjs        Every family here is made up (SYNTHETIC, not a real person); nothing leaves this process.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const require = createRequire(import.meta.url);
const P = require(path.join(root, "web", "js", "pedigree.js"));
const SOURCE = fs.readFileSync(path.join(root, "web", "js", "pedigree.js"), "utf8");

const person = (id, father = null, mother = null, sex = "U", status = "?", mzTwinOf = null) => ({ id, father, mother, sex, status, mzTwinOf });
const family = (persons, proband = null, declared = null) => ({ familyId: "FAM1", persons, proband, declaredConsanguinity: declared });
const demo = () => { const f = P.parsePed(P.DEMO.ped_text).family; f.proband = P.DEMO.proband; return f; };
const codes = (checks) => checks.map((c) => c.code);
const find = (checks, code) => checks.find((c) => c.code === code);
// a trio: S1 father, S2 mother, S3 child (the proband), all coded
const trio = () => family([person("S1", null, null, "M", "N"), person("S2", null, null, "F", "N"), person("S3", "S1", "S2", "F", "A")], "S3");

// ------------------------------------------------------------------ the example family and the vocabulary
test("the demo family is the S16 worked example: nine people, four affected, three generations, no finding", () => {
  const f = demo();
  assert.equal(f.persons.length, 9);
  assert.equal(f.persons.filter((p) => p.status === "A").length, 4);
  assert.equal(f.familyId, "SYN-F1");
  assert.deepEqual(P.validate(f), []);
  assert.equal(P.drawingLayout(f).generations, 3);
  assert.equal(P.DEMO.synthetic_notice, "SYNTHETIC, not a real person");
  assert.ok(P.DEMO.ped_text.split("\n")[0].startsWith("# SYNTHETIC, not a real person"));
});

test("the default settings are the owner decision defaults and are frozen, each with a label that names its decision id", () => {
  assert.deepEqual({ ...P.DEFAULT_SETTINGS }, { sizeCap: 12, attestationRequired: true });
  assert.ok(Object.isFrozen(P.DEFAULT_SETTINGS) && Object.isFrozen(P.DEFAULT_ASSUMED));
  for (const key of ["sizeCap", "attestationRequired", "editor", "export", "compute", "ids"]) assert.match(P.DEFAULT_ASSUMED[key], /\b(?:D-S16-[678]|TH03)\b/, key);
  assert.equal(P.CASESPEC_CAP, 12);
});

test("every check row has a severity, a message and a hint slot, and the codes carry their severity in the first letter", () => {
  for (const [code, [severity, message, hint]] of Object.entries(P.CHECK_TABLE)) {
    assert.ok(["error", "warn", "info"].includes(severity), code);
    assert.equal(code[0], { error: "E", warn: "W", info: "I" }[severity], code);
    assert.ok(message.length > 10 && typeof hint === "string", code);
  }
  assert.equal(Object.keys(P.CHECK_TABLE).length, 19);
});

// ------------------------------------------------------------------ identifier screen
test("the identifier screen finds the five shapes of identifier and passes ordinary ids", () => {
  const at = String.fromCharCode(64);
  assert.equal(P.identifierShape("a" + at + "example" + ".org"), "email");
  assert.equal(P.identifierShape("123-45-6789"), "government_id");
  assert.equal(P.identifierShape("nhs 1234567890"), "government_id");
  assert.equal(P.identifierShape("MRN: 12345678"), "record_number");
  assert.equal(P.identifierShape("+1 555 010 0199"), "phone");
  assert.equal(P.identifierShape("1234567890123"), "phone", "13 digits fit the phone shape first, as in the package");
  assert.equal(P.identifierShape("12345678901234567"), "government_id");
  for (const ok of ["S1", "P", "F", "M", "S99", "Smith"]) assert.equal(P.identifierShape(ok), null, ok);
});

// ------------------------------------------------------------------ PED reader and writer
test("parsePed reads the six columns, 0 as an absent parent, 1 and 2 as sex and phenotype, and folds anything else to unknown with a count", () => {
  const r = P.parsePed("# comment\nFAM1 S1 0 0 1 2\nFAM1 S2 0 0 2 1\nFAM1 S3 S1 S2 0 -9\nFAM1 S4 S1 S2 7 5\n");
  assert.equal(r.ok, true);
  assert.deepEqual(r.family.persons.map((p) => [p.id, p.father, p.mother, p.sex, p.status]), [
    ["S1", null, null, "M", "A"], ["S2", null, null, "F", "N"], ["S3", "S1", "S2", "U", "?"], ["S4", "S1", "S2", "U", "?"]]);
  assert.deepEqual(r.folded, { AFFECTED_FOLDED_TO_UNKNOWN: 1, SEX_FOLDED_TO_UNKNOWN: 1 });
});

test("parsePed skips a header row and blank lines, drops extra columns with a count, and joins a Windows line ending", () => {
  const r = P.parsePed("FID IID PAT MAT SEX PHENO\r\n\r\nFAM1 S1 0 0 1 2 extra\r\n");
  assert.equal(r.ok, true);
  assert.equal(r.family.persons.length, 1);
  assert.deepEqual(r.folded, { header_rows: 1, rows_with_extra_columns_dropped: 1 });
});

test("parsePed refuses with a code and a place, and never with a value", () => {
  const secret = "ZZ_SECRET_TOKEN_77";
  const short = P.parsePed("FAM1 S1 0 0 1 2\nFAM1 " + secret + " 0 0 1\n");
  assert.equal(short.ok, false);
  assert.deepEqual(short.errors.map((e) => [e.code, e.where]), [["E_PED_COLUMNS", "line 2"]]);
  assert.ok(!JSON.stringify(short).includes(secret));
  assert.equal(P.parsePed("# nothing\n\n").errors[0].code, "E_PED_EMPTY");
  assert.equal(P.parsePed("FAM1 S1 0 0 1 2\nFAM2 S2 0 0 2 2\n").errors[0].code, "E_PED_MULTIPLE_FAMILIES");
  assert.equal(P.parsePed(42).errors[0].code, "E_PED_INPUT_TYPE");
});

test("toPed writes what parsePed reads: the demo survives a round trip, with the header as a comment", () => {
  const f = demo();
  const text = P.toPed(f, P.SYNTHETIC_NOTICE);
  assert.ok(text.startsWith("# SYNTHETIC, not a real person\n"));
  const back = P.parsePed(text).family;
  assert.deepEqual(back.persons, f.persons);
  assert.equal(P.toPed(back), P.toPed(f));
  assert.equal(P.toPed(family([person("S1", null, null, "U", "?")])), "FAM1 S1 0 0 0 -9\n");
});

// ------------------------------------------------------------------ the structural validator: one planted fault per code
test("a clean trio has no finding", () => assert.deepEqual(P.validate(trio()), []));

const planted = [
  ["E_DUPLICATE_ID", () => family([person("S1", null, null, "M", "A"), person("S1", null, null, "F", "N")], "S1"), ["S1"]],
  ["E_SELF_PARENT", () => { const f = trio(); f.persons[2].father = "S3"; return f; }, ["S3"]],
  ["E_MISSING_PARENT", () => { const f = trio(); f.persons[2].father = "S7"; return f; }, ["S3", "S7"]],
  ["E_SAME_FATHER_MOTHER", () => { const f = trio(); f.persons[2].mother = "S1"; return f; }, ["S3"]],
  ["E_FATHER_CODED_FEMALE", () => { const f = trio(); f.persons[0].sex = "F"; return f; }, ["S1", "S3"]],
  ["E_MOTHER_CODED_MALE", () => { const f = trio(); f.persons[1].sex = "M"; return f; }, ["S2", "S3"]],
  ["E_CYCLE", () => family([person("S1", "S2", null, "M", "A"), person("S2", "S1", null, "F", "A")], "S1"), ["S1"]],
  ["E_PROBAND_MISSING", () => { const f = trio(); f.proband = "S9"; return f; }, ["S9"]],
  ["E_ID_SHAPE", () => { const f = trio(); f.persons[0].id = "Smith"; f.persons[2].father = "Smith"; return f; }, ["row 1"]],
  ["E_CAP_PEDIGREE", () => family(Array.from({ length: 13 }, (_, i) => person("S" + (i + 1), null, null, "U", i ? "N" : "A")), "S1"), []],
  ["E_MZ_TWIN", () => { const f = trio(); f.persons.push(person("S4", "S1", "S2", "M", "N", "S3")); return f; }, ["S4"]],
  ["W_PARENT_SEX_UNKNOWN", () => { const f = trio(); f.persons[1].sex = "U"; return f; }, ["S2"]],
  ["W_SINGLE_PARENT", () => { const f = trio(); f.persons[2].mother = null; return f; }, ["S3"]],
  ["W_DISCONNECTED", () => { const f = trio(); f.persons.push(person("S4", null, null, "M", "N")); return f; }, []],
  ["W_NO_AFFECTED", () => { const f = trio(); f.persons[2].status = "N"; f.proband = null; return f; }, []],
  ["W_PROBAND_NOT_AFFECTED", () => { const f = trio(); f.persons[2].status = "N"; f.persons[0].status = "A"; return f; }, ["S3"]],
];
for (const [code, build, ids] of planted) {
  test("validate plants " + code + " and reports it with its ids", () => {
    const checks = P.validate(build());
    const hit = find(checks, code);
    assert.ok(hit, code + " in " + codes(checks).join(","));
    assert.deepEqual(hit.ids, ids);
    assert.equal(hit.severity, P.CHECK_TABLE[code][0]);
    assert.equal(hit.message, P.CHECK_TABLE[code][1]);
    assert.equal(hit.hint, P.CHECK_TABLE[code][2]);
  });
}

// a first-cousin marriage: S1 and S2 (founders) have S3 and S4; S3 and S4 each have a child (S5, S6) who then have the proband S7
const cousins = () => family([
  person("S1", null, null, "M", "N"), person("S2", null, null, "F", "N"), person("S3", "S1", "S2", "M", "N"), person("S4", "S1", "S2", "F", "N"),
  person("S8", null, null, "F", "N"), person("S9", null, null, "M", "N"), person("S5", "S3", "S8", "M", "N"), person("S6", "S9", "S4", "F", "N"),
  person("S7", "S5", "S6", "F", "A")], "S7");

test("a first-cousin mating gives the loop note and the consanguineous-mating note, and the declared flag is compared with it", () => {
  const checks = P.validate(cousins());
  assert.ok(find(checks, "I_PEDIGREE_LOOP") && find(checks, "I_CONSANGUINEOUS_MATING"));
  assert.deepEqual(find(checks, "I_CONSANGUINEOUS_MATING").ids, ["S5", "S6", "S7"]);
  assert.equal(find(checks, "I_CONSANGUINITY_DECLARED_MISMATCH"), undefined, "nothing declared, nothing compared");
  assert.deepEqual(find(P.validate(cousins(), { declaredConsanguinity: false }), "I_CONSANGUINITY_DECLARED_MISMATCH").ids, ["S7"]);
  assert.equal(find(P.validate(cousins(), { declaredConsanguinity: true }), "I_CONSANGUINITY_DECLARED_MISMATCH"), undefined);
  const flagged = cousins(); flagged.declaredConsanguinity = false;
  assert.ok(find(P.validate(flagged), "I_CONSANGUINITY_DECLARED_MISMATCH"));
  const summary = P.summarize(cousins(), P.validate(cousins()));
  assert.equal(summary.has_loop, true);
  assert.equal(summary.consanguineous, true);
});

test("an ordinary sibship is not a loop and a valid identical twin pair is not an error", () => {
  const f = trio();
  f.persons.push(person("S4", "S1", "S2", "F", "N", "S3"));
  f.persons[2].mzTwinOf = "S4";
  const checks = P.validate(f);
  assert.equal(find(checks, "I_PEDIGREE_LOOP"), undefined);
  assert.equal(find(checks, "E_MZ_TWIN"), undefined);
});

test("four ways to break an identical-twin link are each an error: no such person, themselves, other parents, different sex", () => {
  const base = () => { const f = trio(); f.persons.push(person("S4", "S1", "S2", "F", "N")); return f; };
  const a = base(); a.persons[2].mzTwinOf = "S9";
  const b = base(); b.persons[2].mzTwinOf = "S3";
  const c = base(); c.persons[2].mzTwinOf = "S1";
  const d = base(); d.persons[3].sex = "M"; d.persons[2].mzTwinOf = "S4";
  for (const f of [a, b, c, d]) assert.ok(find(P.validate(f), "E_MZ_TWIN"));
});

test("a missing proband is an error whether none is chosen or the chosen one is not in the family, and an option turns the first off", () => {
  const f = trio(); f.proband = null;
  assert.deepEqual(find(P.validate(f), "E_PROBAND_MISSING").ids, []);
  assert.equal(find(P.validate(f, { requireProband: false }), "E_PROBAND_MISSING"), undefined);
});

test("findings keep one fixed order, are listed once each, and list their ids sorted", () => {
  const f = trio();
  f.persons[0].sex = "F"; f.persons[1].sex = "M";
  const a = codes(P.validate(f)), b = codes(P.validate(f));
  assert.deepEqual(a, b);
  assert.equal(new Set(a.map((c, i) => c + P.validate(f)[i].ids.join())).size, a.length);
  for (const c of P.validate(f)) assert.deepEqual(c.ids, c.ids.slice().sort());
});

test("a person row never mentions the id shapes of a date, an email or a number string: each is E_ID_SHAPE, and the package pattern accepts a short surname that the page refuses", () => {
  const at = String.fromCharCode(64);
  for (const bad of ["2020-01-02", "a" + at + "b.org", "12345678901", "S100", "s1", "Anna"]) {
    const f = family([person(bad, null, null, "M", "A")], bad);
    assert.ok(find(P.validate(f), "E_ID_SHAPE"), bad);
  }
  const f = family([person("Anna", null, null, "M", "A")], "Anna");
  assert.equal(find(P.validate(f, { idPattern: P.PACKAGE_ID }), "E_ID_SHAPE"), undefined, "the package rule is wider");
  assert.ok(find(P.validate(f), "E_ID_SHAPE"), "the page rule is the coded member ids");
});

test("E_ID_SHAPE names the row of an unusable id, and no other check prints an id of unusable shape (the package rule since INT09)", () => {
  const bad = "2020-01-02";
  const f = trio();
  f.persons[1].id = bad;
  f.persons[2].mother = bad;
  const checks = P.validate(f);
  assert.deepEqual(find(checks, "E_ID_SHAPE").ids, ["row 2"]);
  assert.ok(!JSON.stringify(checks).includes(bad), "the id of unusable shape is not in any finding");
  const g = trio();
  g.persons[1].id = bad;
  g.persons[2].mother = "S9";
  assert.ok(find(P.validate(g), "E_MISSING_PARENT").ids.every((i) => i === "S3" || i === "S9" || i === "(id of unusable shape)"));
});

test("the size cap is a setting: a cap of 5 turns a clean family of nine into an error, and no cap does not", () => {
  assert.equal(find(P.validate(demo()), "E_CAP_PEDIGREE"), undefined);
  assert.ok(find(P.validate(demo(), { maxPersons: 5 }), "E_CAP_PEDIGREE"));
  assert.equal(find(P.validate(demo(), { maxPersons: null }), "E_CAP_PEDIGREE"), undefined);
});

test("two unconnected groups are one warning, and the loop test does not count a lone person as a loop", () => {
  const f = family([person("S1", null, null, "M", "A"), person("S2", null, null, "F", "N")], "S1");
  const checks = P.validate(f);
  assert.ok(find(checks, "W_DISCONNECTED"));
  assert.equal(find(checks, "I_PEDIGREE_LOOP"), undefined);
  assert.deepEqual(P.hasLoop(f), [false, 2]);
});

// ------------------------------------------------------------------ import under the form's rules
test("importPed loads the demo text, and passes the checks it ran back", () => {
  const r = P.importPed(P.DEMO.ped_text);
  assert.equal(r.ok, true);
  assert.equal(r.family.persons.length, 9);
  assert.deepEqual(r.checks.filter((c) => c.severity === "error" && c.code !== "E_PROBAND_MISSING"), []);
});

test("importPed refuses what the form cannot hold, by code and row number, and never echoes an id", () => {
  const secret = "Zeta";
  const r = P.importPed("FAM1 S1 0 0 1 2\nFAM1 " + secret + " S1 0 2 1\nFAM1 S1 0 0 1 2\nFAM1 S4 S9 S4 2 2\n");
  assert.equal(r.ok, false);
  const got = Object.fromEntries(r.errors.map((e) => [e.code, e.where]));
  assert.deepEqual(got, { E_ID_SHAPE: "rows 2", E_DUPLICATE_ID: "rows 1, 3", E_MISSING_PARENT: "rows 4", E_SELF_PARENT: "rows 4" });
  assert.ok(!JSON.stringify(r).includes(secret), "no id in the refusal");
  assert.ok(!JSON.stringify(r).split(P.ID_FORM_HINT).join("").includes("S9"), "no missing-parent id in the refusal (the fixed hint sentence, which names S1 to S99, is set aside)");
});

test("importPed refuses a family above the cap, and a different cap changes the answer", () => {
  const rows = Array.from({ length: 6 }, (_, i) => "FAM1 S" + (i + 1) + " 0 0 1 2").join("\n");
  assert.equal(P.importPed(rows, { sizeCap: 12 }).ok, true);
  const r = P.importPed(rows, { sizeCap: 5 });
  assert.equal(r.ok, false);
  assert.deepEqual(r.errors.map((e) => e.code), ["E_CAP_PEDIGREE"]);
});

// VER24-IMP77-001: the help text says that text which looks like a name, a date or an identifier is refused, so the family column gets the screen the package applies
// to its own family id (the id pattern, the date shape and the identifier shape); the refusal names the column, never the value.
test("importPed refuses a family id that looks like an address, a date, an identifier or a very long token, by code and place, and never echoes it", () => {
  const at = String.fromCharCode(64);
  const bad = { address: "jane.doe" + at + "example.org", date: "1960-01-31", identifier: "NHS-1234567890", long: "X".repeat(5000), over_the_id_length: "A".repeat(33) };
  for (const [kind, fid] of Object.entries(bad)) {
    const r = P.importPed([fid + " S6 F M 1 2", fid + " F 0 0 1 1", fid + " M 0 0 2 1"].join("\n"));
    assert.equal(r.ok, false, kind);
    assert.deepEqual(r.errors.map((e) => [e.code, e.where]), [["E_ID_SHAPE", "family column"]], kind);
    assert.ok(!JSON.stringify(r).includes(fid.slice(0, 12)), kind + ": no part of the value comes back");
  }
});

test("importPed still reads a family id that is a short pseudonymous token, and writes it back unchanged", () => {
  for (const fid of ["FAM1", "SYN-F1", "fam_a.2", "A".repeat(32)]) {
    const r = P.importPed([fid + " S6 F M 1 2", fid + " F 0 0 1 1", fid + " M 0 0 2 1"].join("\n"));
    assert.equal(r.ok, true, fid);
    assert.equal(r.family.familyId, fid);
    assert.ok(P.toPed(r.family).startsWith(fid + " S6 F M 1 2"), fid);
  }
});

test("a bad family id and a bad person id are one refusal that names the column and the rows, and the package parser is unchanged", () => {
  const r = P.importPed("1960-01-31 S1 0 0 1 2\n1960-01-31 Zeta S1 0 2 1\n");
  assert.deepEqual(r.errors.map((e) => [e.code, e.where]), [["E_ID_SHAPE", "family column, rows 2"]]);
  assert.equal(P.parsePed("1960-01-31 S1 0 0 1 2\n").family.familyId, "1960-01-31");
});

test("importPed passes a parse refusal through with its place", () => {
  const r = P.importPed("FAM1 S1 0 0\n");
  assert.deepEqual(r.errors.map((e) => [e.code, e.where]), [["E_PED_COLUMNS", "line 1"]]);
});

// VER24-IMP77-004: a page that says that nothing is sent must not ask anyone to send. The package text (genoarch_interop PED_CODES) still says "send"; PATCH_NOTES proposes the same change there.
test("the refusal for two families asks for one family per case in words that suggest nothing is sent (VER24-IMP77-004)", () => {
  const r = P.parsePed("FAM1 S1 0 0 1 2\nFAM2 S2 0 0 2 2\n");
  assert.equal(r.errors[0].message, "the rows name more than one family; give one family per case");
  for (const text of Object.values(P.PED_CODES)) assert.ok(!/\bsend/i.test(text), text);
});

// VER24-IMP77-002: the id refusal names the allowed form. The form holds coded member ids only (IFC04 TH03 option a), so an id such as SYN-P is refused; the hint is a fixed sentence and never repeats an id.
test("an import refused for the shape of its ids names the allowed form in words, without any id, and only on that refusal (VER24-IMP77-002)", () => {
  const r = P.importPed("FAM1 SYN-P SYN-F SYN-M 2 2\nFAM1 SYN-F 0 0 1 1\nFAM1 SYN-M 0 0 2 1\n");
  assert.equal(r.ok, false);
  const e = r.errors.find((x) => x.code === "E_ID_SHAPE");
  assert.equal(e.importHint, P.ID_FORM_HINT);
  assert.equal(P.ID_FORM_HINT, "Rename each person to P, F, M or S1 to S99, and the family to a short code such as FAM1.");
  assert.ok(!JSON.stringify(r).includes("SYN-P"), "no id comes back");
  assert.deepEqual(P.importPed("FAM1 S1 0 0 1 2\nFAM1 S1 0 0 1 2\n").errors.map((x) => [x.code, x.importHint]), [["E_DUPLICATE_ID", undefined]]);
});

// VER24-IMP77-003: the reader folds what it does not recognise to unknown (as the package does); the page says how many values it folded, with counts only, and refuses a text above a stated size.
test("importPed says how many values it read as unknown and how many extra columns it ignored, with counts and never with values (VER24-IMP77-003)", () => {
  const r = P.importPed("FAM1 S1 0 0 1 <img-src-x>\nFAM1 S2 S1 0 7 2 extra1 extra2\nFAM1 S3 S1 0 2 -9\n");
  assert.equal(r.ok, true);
  assert.deepEqual(r.notes, [
    "1 sex value was not recognised and is read as not stated.",
    "1 phenotype value was not recognised and is read as status unknown.",
    "1 row had more than six columns; the extra columns were ignored.",
  ]);
  assert.ok(!JSON.stringify(r.notes).includes("img") && !JSON.stringify(r.notes).includes("extra1"));
  assert.deepEqual(P.importPed("FAM1 S1 0 0 9 9\nFAM1 S2 S1 0 8 8\n").notes, ["2 sex values were not recognised and are read as not stated.", "2 phenotype values were not recognised and are read as status unknown."]);
  assert.deepEqual(P.importPed(P.DEMO.ped_text).notes, []);
});

test("importPed refuses a text above the reading limit by code and limit, reads one exactly at the limit, and never echoes it (VER24-IMP77-003)", () => {
  assert.equal(P.PED_TEXT_LIMIT, 20000);
  const row = "FAM1 S1 0 0 1 2\n";
  const text = "#" + "x".repeat(P.PED_TEXT_LIMIT - row.length - 2) + "\n" + row;
  assert.equal(text.length, P.PED_TEXT_LIMIT);
  assert.equal(P.importPed(text).ok, true);
  const r = P.importPed(text + "\n");
  assert.equal(r.ok, false);
  assert.deepEqual(r.errors.map((e) => [e.code, e.message, e.where]), [["E_PED_TOO_LONG", "the text is longer than this page reads (at most 20000 characters)", ""]]);
  assert.ok(!JSON.stringify(r).includes("xxxx"));
  assert.equal(P.importPed("FAM1 S1 0 0 1 2 " + "y".repeat(200000) + "\n").ok, false, "a 200 KB line is refused");
});

test("PED text that looks like markup is only ever text: it is refused as an id shape and nothing of it comes back", () => {
  const evil = "<img-src-x-onerror-run>";
  const r = P.importPed("FAM1 " + evil + " 0 0 1 2\n");
  assert.equal(r.ok, false);
  assert.ok(!JSON.stringify(r).includes("img"));
});

// ------------------------------------------------------------------ form operations
test("new people get the next free id S1 to S99, a removed id is reused, and the 100th person has no id", () => {
  const f = P.newFamily();
  assert.equal(P.addPerson(f), "S1");
  assert.equal(P.addPerson(f), "S2");
  P.removePerson(f, "S1");
  assert.equal(P.nextId(f), "S1");
  const g = P.newFamily();
  for (let i = 0; i < 99; i++) P.addPerson(g);
  assert.equal(g.persons.length, 99);
  assert.equal(P.addPerson(g), null);
});

test("removing a person clears them from every parent, twin and proband slot and says how many rows pointed at them", () => {
  const f = trio();
  f.persons.push(person("S4", "S1", "S2", "M", "N"));
  f.persons[2].mzTwinOf = "S4";
  assert.equal(P.removePerson(f, "S1"), 2);
  assert.deepEqual(f.persons.map((p) => p.id), ["S2", "S3", "S4"]);
  assert.ok(f.persons.every((p) => p.father === null));
  assert.equal(P.removePerson(f, "S4"), 1);
  assert.equal(f.persons.find((p) => p.id === "S3").mzTwinOf, null);
  assert.equal(P.removePerson(f, "S3"), 0);
  assert.equal(f.proband, null);
});

// ------------------------------------------------------------------ CaseSpec members
test("buildCaseSpecMembers gives the proband P, its parents F and M, the others S1.. in sorted id order, and keeps the map", () => {
  const r = P.buildCaseSpecMembers(demo());
  assert.equal(r.ok, true);
  assert.deepEqual(r.idMap, { S6: "P", S5: "F", S3: "M", S1: "S1", S2: "S2", S4: "S3", S7: "S4", S8: "S5", S9: "S6" });
  assert.deepEqual(r.members.map((m) => m.id), ["F", "M", "P", "S1", "S2", "S3", "S4", "S5", "S6"]);
  const p = r.members.find((m) => m.id === "P");
  assert.deepEqual(p, { id: "P", father: "F", mother: "M", sex: "F", affected: "affected" });
  assert.deepEqual(r.lostFields, []);
  for (const m of r.members) assert.deepEqual(Object.keys(m), ["id", "father", "mother", "sex", "affected"]);
});

test("buildCaseSpecMembers names what the member has no slot for, and refuses with a code and a fixed reason", () => {
  const f = trio();
  f.persons.push(person("S4", "S1", "S2", "F", "N", "S3"));
  f.declaredConsanguinity = false;
  assert.deepEqual(P.buildCaseSpecMembers(f).lostFields, ["mz_twin_of", "declared_consanguinity"]);
  const noProband = trio(); noProband.proband = null;
  assert.deepEqual([P.buildCaseSpecMembers(noProband).code, P.buildCaseSpecMembers(noProband).reason], ["E_PROBAND_MISSING", "proband"]);
  const absent = trio(); absent.proband = "S9";
  assert.deepEqual([P.buildCaseSpecMembers(absent).code, P.buildCaseSpecMembers(absent).reason], ["E_PEDIGREE", "proband_missing"]);
  const loop = family([person("S1", "S2", null, "M", "A"), person("S2", "S1", null, "F", "A")], "S1");
  assert.equal(P.buildCaseSpecMembers(loop).reason, "parent_loop");
  const big = family(Array.from({ length: 13 }, (_, i) => person("S" + (i + 1), null, null, "U", "A")), "S1");
  assert.deepEqual([P.buildCaseSpecMembers(big).code, P.buildCaseSpecMembers(big).reason], ["E_CAP_PEDIGREE", "too_many_people"]);
});

// VER24-IMP77-005: the package builder (genoarch_interop) let through a loop that runs only through mothers whose father slot is empty; the page must keep refusing it
test("a loop that runs only through mothers, every father slot empty, is an E_CYCLE and no CaseSpec members are built", () => {
  const f = family([person("S3", null, "S1", "F", "A"), person("S1", null, "S2", "F", "N"), person("S2", null, "S1", "F", "N")], "S3");
  const looped = P.validate(f).filter((c) => c.code === "E_CYCLE").map((c) => c.ids[0]).sort();
  assert.deepEqual(looped, ["S1", "S2"]);
  const r = P.buildCaseSpecMembers(f);
  assert.deepEqual([r.ok, r.code, r.reason], [false, "E_PEDIGREE", "parent_loop"]);
  assert.equal(r.members, undefined);
});

// ------------------------------------------------------------------ intake suggestion
test("the intake suggestion counts affected relatives other than the proband and never guesses availability of parents", () => {
  const s = P.intakeSuggestion(demo(), P.validate(demo()));
  assert.deepEqual(s, { pedigree: "STRUCTURED_AVAILABLE", parents_available: null, affected_relatives: "TWO_OR_MORE", parental_consanguinity: "UNKNOWN" });
  const one = trio(); one.persons[0].status = "A";
  assert.equal(P.intakeSuggestion(one, P.validate(one)).affected_relatives, "ONE");
  const none = trio();
  assert.equal(P.intakeSuggestion(none, P.validate(none)).affected_relatives, "NONE");
  none.persons[0].status = "?";
  assert.equal(P.intakeSuggestion(none, P.validate(none)).affected_relatives, "UNKNOWN");
  const noProband = trio(); noProband.proband = null;
  assert.equal(P.intakeSuggestion(noProband, P.validate(noProband)).affected_relatives, null);
});

// VER24-IMP77-007: the flag is about relatives. A married-in partner (someone who is neither an ancestor, a descendant nor a person who shares an ancestor with the
// proband) is not one, so that person is not counted as affected and not counted as unknown either.
test("the affected-relatives suggestion counts blood relatives of the proband only: a married-in partner is not counted, affected or unknown", () => {
  const suggest = (f) => P.intakeSuggestion(f, P.validate(f)).affected_relatives;
  // the reviewer's row: the proband and an affected partner who is not linked to any relative of the proband
  assert.equal(suggest(family([person("S1", null, null, "F", "A"), person("S2", null, null, "M", "A")], "S1")), "UNKNOWN");
  // the proband, an affected married-in partner and their unaffected child: the child is the only relative, and is unaffected
  const withChild = () => family([person("S1", null, null, "F", "A"), person("S2", null, null, "M", "A"), person("S3", "S2", "S1", "M", "N")], "S1");
  assert.equal(suggest(withChild()), "NONE");
  const unknownPartner = withChild(); unknownPartner.persons[1].status = "?";
  assert.equal(suggest(unknownPartner), "NONE");
  // one affected sibling and an affected married-in partner: one affected relative, not two
  const sibling = family([
    person("S4", null, null, "M", "N"), person("S5", null, null, "F", "N"), person("S1", "S4", "S5", "F", "A"), person("S6", "S4", "S5", "M", "A"),
    person("S2", null, null, "M", "A"), person("S3", "S2", "S1", "M", "N")], "S1");
  assert.equal(suggest(sibling), "ONE");
  // the partner of a relative is not a relative either (an uncle by marriage), while a first cousin, the other parent of the proband's child, is
  const kin = (id, status) => { const f = cousins(); f.proband = "S5"; f.persons.forEach((x) => { x.status = x.id === id ? status : "N"; }); return f; };
  assert.equal(suggest(kin("S9", "A")), "NONE");
  assert.equal(suggest(kin("S6", "A")), "ONE");
});

test("the affected-relatives suggestion still counts an affected parent, half sibling, child and first cousin, and the demo family is unchanged", () => {
  const suggest = (f) => P.intakeSuggestion(f, P.validate(f)).affected_relatives;
  const half = family([person("S1", null, null, "M", "N"), person("S2", null, null, "F", "N"), person("S9", null, null, "F", "N"), person("S3", "S1", "S2", "M", "N"),
    person("S4", "S1", "S9", "F", "A")], "S3");
  assert.equal(suggest(half), "ONE");
  const child = family([person("S1", null, null, "F", "N"), person("S2", null, null, "M", "N"), person("S3", "S2", "S1", "M", "A")], "S1");
  assert.equal(suggest(child), "ONE");
  const parent = trio(); parent.persons[1].status = "A";
  assert.equal(suggest(parent), "ONE");
  assert.equal(suggest(demo()), "TWO_OR_MORE");
});

test("the intake suggestion reads the pedigree flag from the structure and the consanguinity flag from the declared answer first, then the pedigree", () => {
  assert.equal(P.intakeSuggestion(P.newFamily(), P.validate(P.newFamily())).pedigree, "NONE");
  const bad = trio(); bad.persons[0].sex = "F";
  assert.equal(P.intakeSuggestion(bad, P.validate(bad)).pedigree, "DRAWN_ONLY");
  const c = cousins();
  assert.equal(P.intakeSuggestion(c, P.validate(c)).parental_consanguinity, "YES");
  c.declaredConsanguinity = false;
  assert.equal(P.intakeSuggestion(c, P.validate(c)).parental_consanguinity, "NO");
  const t = trio(); t.declaredConsanguinity = true;
  assert.equal(P.intakeSuggestion(t, P.validate(t)).parental_consanguinity, "YES");
});

// ------------------------------------------------------------------ drawing rows
test("the drawing puts parents above children, partners in the same row and side by side, and flags a consanguineous couple", () => {
  const d = P.drawingLayout(demo());
  const g = Object.fromEntries(d.nodes.map((n) => [n.id, n.generation]));
  assert.deepEqual(g, { S1: 0, S2: 0, S3: 1, S4: 1, S9: 1, S5: 1, S6: 2, S7: 2, S8: 2 });
  const o = Object.fromEntries(d.nodes.map((n) => [n.id, n.order]));
  assert.equal(Math.abs(o.S5 - o.S3), 1, "the partners S5 and S3 stand together");
  assert.equal(Math.abs(o.S1 - o.S2), 1);
  assert.equal(d.settled, true);
  assert.equal(d.couples.length, 2);
  assert.ok(d.couples.every((c) => c.consanguineous === false));
  assert.ok(P.drawingLayout(cousins()).couples.some((c) => c.consanguineous));
  assert.equal(d.nodes.filter((n) => n.proband).length, 1);
});

test("the drawing says it did not settle when a person is their own ancestor", () => {
  const loop = family([person("S1", "S2", null, "M", "A"), person("S2", "S1", null, "F", "A")], "S1");
  assert.equal(P.drawingLayout(loop).settled, false);
});

// ------------------------------------------------------------------ the script itself
test("the script has no network call, no storage, no console, no markup building, no timer and no export of any kind", () => {
  const banned = [/\bfetch\s*\(/, /\bXMLHttpRequest\b/, /\bWebSocket\b/, /\bEventSource\b/, /\.setItem\s*\(/, /\.getItem\s*\(/, /\blocalStorage\b/, /\bsessionStorage\b/, /\bindexedDB\b/,
    /document\s*\.\s*cookie/, /\bhistory\s*\./, /\bconsole\s*\./, /\bpostMessage\s*\(/, /\binnerHTML\b/, /\bouterHTML\b/, /\binsertAdjacentHTML\b/, /document\s*\.\s*write/, /\beval\s*\(/,
    /new\s+Function\b/, /\.style\b/, /location\s*\.\s*(?:hash|search|href|assign|replace)\b/, /\bwindow\.open\b/, /\.submit\s*\(\s*\)/, /\bsendBeacon\b/, /\bnew\s+Image\b/,
    /\bnew\s+Worker\b/, /\bserviceWorker\b/, /\bimportScripts\b/, /\.readText\s*\(/, /\.writeText\s*\(/, /\bclipboard\b/, /\bFormData\b/, /\bBlob\b/, /\bFileReader\b/,
    /\bURL\.createObjectURL\b/, /\.download\b/, /setAttribute\(\s*["']download/, /\bsetTimeout\s*\(/, /\bsetInterval\s*\(/, /\brequestAnimationFrame\b/, /\bexecCommand\b/];
  assert.deepEqual(banned.filter((rx) => rx.test(SOURCE)).map(String), []);
});

test("the script holds no email address, no web address, and no path of a working machine", () => {
  assert.ok(!/[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}/.test(SOURCE));
  assert.ok(!/https?:\/\//.test(SOURCE.replace("http://www.w3.org/2000/svg", "")));
  assert.ok(!/\/home\/|\/Users\/|\/root\//.test(SOURCE));
});
