// Runner for the parity and golden tests of the pedigree form editor (IMP77); it is not a test by itself.
//   node tests/js/pedigree_parity_run.mjs parity <cases.json>   prints the structural findings and the CaseSpec members of each case, as the page computes them
//   node tests/js/pedigree_parity_run.mjs golden                prints the page's output for the synthetic example family (the golden file of docs/impl/IMP77)
//   node tests/js/pedigree_parity_run.mjs samples <file>...     prints how the page reads each PED file that a producing package ships (accepted, or refused with codes only), and the PED text the page writes back
// tests/core/test_pedigree_static.py runs the same cases through packages/genoarch_pedigree and compares. Every family is made up (SYNTHETIC, not a real person).
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const P = createRequire(import.meta.url)(path.join(here, "..", "..", "web", "js", "pedigree.js"));
const toFamily = (c) => ({
  familyId: c.family_id,
  persons: c.persons.map((p) => ({ id: p.id, father: p.father, mother: p.mother, sex: p.sex, status: p.status, mzTwinOf: p.mz })),
  proband: c.proband,
  declaredConsanguinity: c.declared,
});

const mode = process.argv[2];
if (mode === "parity") {
  const cases = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
  const out = cases.map((c) => {
    const fam = toFamily(c);
    const checks = P.validate(fam, { maxPersons: 12, requireProband: true, idPattern: P.PACKAGE_ID });
    const built = P.buildCaseSpecMembers(fam);
    return {
      name: c.name,
      checks: checks.map((k) => ({ code: k.code, severity: k.severity, ids: k.ids, message: k.message, hint: k.hint })),
      casespec: built.ok ? { ok: true, members: built.members, id_map: built.idMap, lost: built.lostFields } : { ok: false, code: built.code, detail: built.reason },
    };
  });
  process.stdout.write(JSON.stringify(out) + "\n");
} else if (mode === "golden") {
  const parsed = P.parsePed(P.DEMO.ped_text);
  const fam = parsed.family;
  fam.proband = P.DEMO.proband;
  const checks = P.validate(fam);
  const built = P.buildCaseSpecMembers(fam);
  const layout = P.drawingLayout(fam);
  const golden = {
    synthetic_notice: P.SYNTHETIC_NOTICE,
    note: "Output of web/js/pedigree.js for the synthetic family SYN-F1 (the S16 worked example). Research use only. Regenerate with: node tests/js/pedigree_parity_run.mjs golden",
    family_id: fam.familyId,
    proband: fam.proband,
    ped_text: P.toPed(fam, P.SYNTHETIC_NOTICE),
    pedigree: P.summarize(fam, checks),
    casespec_members: built.members,
    id_map: built.idMap,
    intake_suggestion: P.intakeSuggestion(fam, checks),
    drawing: layout.nodes.map((n) => ({ id: n.id, generation: n.generation, order: n.order, sex: n.sex, status: n.status, proband: n.proband })),
    couples: layout.couples,
  };
  process.stdout.write(JSON.stringify(golden, null, 1) + "\n");
} else if (mode === "samples") {
  const out = process.argv.slice(3).map((file) => {
    const text = fs.readFileSync(file, "utf8");
    const read = P.importPed(text);
    const row = { name: path.basename(file), ok: read.ok };
    if (read.ok) {
      row.persons = read.family.persons.length;
      row.checks = read.checks.map((k) => k.code);
      row.rows = read.family.persons.map((p) => [p.id, p.father, p.mother, p.sex, p.status]);
      row.written_ped = P.toPed(read.family, P.SYNTHETIC_NOTICE);
    } else row.codes = read.errors.map((e) => e.code);
    return row;
  });
  process.stdout.write(JSON.stringify(out) + "\n");
} else {
  process.stderr.write("usage: parity <cases.json> | golden | samples <file>...\n");
  process.exit(2);
}
