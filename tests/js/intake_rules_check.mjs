// Run the pure helpers of web/js/intake_rules.js under Node and print what they return as JSON.
// Usage: node tests/js/intake_rules_check.mjs <task.json>
// task: {"kind": "corpus", "corpus": path, "s19": folder}   triage of every corpus case, compacted like tests/fixtures/intake/make_s19_reference_corpus.py
//       {"kind": "examples", "s19": folder, "opts": {...}}  triage of the S19 example inputs and the files the page writes for the three examples
//       {"kind": "files", "corpus": path, "s19": folder}     the file the page writes for every valid corpus case, and the loader verdict for every case
//       {"kind": "engine", "inputs": [text, ...]}              the id normaliser and the research-use-only sentence next to those of engine.js
//       {"kind": "call", "calls": [{"fn": name, "args": [...]}, {"get": name}]}
// In "call" arguments {"$resolve": table}, {"$genes": [symbols]} and {"$rand": [numbers]} become the functions and maps the module expects.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const here = dirname(fileURLToPath(import.meta.url));
const GI = require(join(here, "..", "..", "web", "js", "intake_rules.js"));
const task = JSON.parse(readFileSync(process.argv[2], "utf8"));
const read = (p) => JSON.parse(readFileSync(p, "utf8"));

const STATUS = { PRESENT: "P", MISSING: "M", NOT_APPLICABLE: "N", ATTESTED_UNVERIFIED: "A" };
const py = (v) => (v === null ? "None" : v === true ? "True" : v === false ? "False" : String(v));
const canon = (v) => (Array.isArray(v) ? v.map(canon) : v !== null && typeof v === "object" ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, canon(v[k])])) : v);
const same = (a, b) => JSON.stringify(canon(a)) === JSON.stringify(canon(b)); // key order does not matter: the corpus stores sorted keys

// the same compact text form as compact() in make_s19_reference_corpus.py
function compact(out, rules) {
  const items = out.checklist.map((i) => {
    const [code, severity, consumers] = rules[i.rule];
    if (!same(i.consumers, consumers)) throw new Error("consumers differ for " + i.rule);
    let tok = i.rule + (i.subject ? "." + i.subject : "") + STATUS[i.status];
    if (i.code !== code) tok += "!c=" + i.code;
    if (i.severity !== severity) tok += "!s=" + i.severity;
    return tok;
  });
  const requests = out.requests.map((r) => {
    if (r.kind !== "intake_item" || r.source !== "S19" || r.gain !== null || r.effect !== rules[r.rule][4]) throw new Error("request differs for " + r.rule);
    return [r.item_code, r.rule, r.priority].join("|");
  });
  const ledger = out.ledger.map((r) => [r.test_id, r.method, r.analysis_scope, r.result, py(r.report_year), py(r.years_elapsed), r.elapsed_class,
    py(r.strong_negative), r.basis, r.rerun.map((x) => x.reason + "@" + x.restart_stage).join(",")].join("|"));
  const variants = out.prior_variants.map((p) => [p.variant_id, p.test_id, p.gene || "-", p.reported_class, p.priority, p.flags.join(",")].join("|"));
  return { verdict: out.verdict, case_ref: out.case_ref, abstention: out.abstention === null ? null : { code: out.abstention.code, fields: out.abstention.fields },
    checklist: items.join(" "), ledger, prior_variants: variants, requests };
}

// the "set" paths of the corpus: "intake.family.pedigree", "spec.present_phenotypes", "intake.prior_tests.0.method"; {"$delete": true} removes a key
function applySets(spec, intake, sets) {
  const roots = { spec: JSON.parse(JSON.stringify(spec)), intake: JSON.parse(JSON.stringify(intake)) };
  for (const [path, value] of Object.entries(sets)) {
    const parts = path.split(".");
    if (parts.length === 1) { roots[parts[0]] = value; continue; }
    let node = roots[parts[0]];
    for (const key of parts.slice(1, -1)) node = node[key];
    const last = parts[parts.length - 1];
    if (value !== null && typeof value === "object" && !Array.isArray(value) && same(Object.keys(value), ["$delete"])) delete node[last]; else node[last] = value;
  }
  return [roots.spec, roots.intake];
}
function caseInputs(corpus, s19, c) {
  const base = read(join(s19, "example_" + c.base + ".input.json"));
  return applySets(base.case_spec, base.case_intake, c.set);
}

function revive(v) {
  if (Array.isArray(v)) return v.map(revive);
  if (v !== null && typeof v === "object") {
    const keys = Object.keys(v);
    if (keys.length === 1 && keys[0] === "$resolve") { const t = v.$resolve; return (id) => t[id] || { status: "unknown", id: null, name: null }; }
    if (keys.length === 1 && keys[0] === "$genes") return new Map(v.$genes.map((s) => [s.toUpperCase(), s]));
    if (keys.length === 1 && keys[0] === "$rand") { let k = 0; return () => v.$rand[k++ % v.$rand.length]; }
    return Object.fromEntries(keys.map((k) => [k, revive(v[k])]));
  }
  return v;
}

let out;
if (task.kind === "corpus") {
  const corpus = read(task.corpus);
  out = { tables: { rules: GI.RULES, messages: GI.MESSAGES, config: GI.CONFIG, ruleset_version: GI.RULESET_VERSION },
    cases: corpus.cases.map((c) => { const [spec, intake] = caseInputs(corpus, task.s19, c); return { name: c.name, got: compact(GI.triage(spec, intake), corpus.rules) }; }) };
} else if (task.kind === "examples") {
  out = {};
  for (const name of ["complete", "incomplete", "hold", "schema_violation"]) {
    const inp = read(join(task.s19, `example_${name}.input.json`));
    out[name] = { triage: GI.triage(inp.case_spec, inp.case_intake) };
    if (GI.EXAMPLES[name]) {
      const file = GI.buildFile(GI.EXAMPLES[name].state(), task.opts || {});
      out[name].file = file;
      out[name].text = GI.serializeFile(file);
      out[name].page_triage = GI.triageState(GI.EXAMPLES[name].state());
    }
  }
} else if (task.kind === "files") {
  const corpus = read(task.corpus);
  out = corpus.cases.map((c) => {
    const [spec, intake] = caseInputs(corpus, task.s19, c);
    const envelope = { file_type: GI.FILE_TYPE, file_version: GI.FILE_VERSION, research_use_only: GI.RESEARCH_USE_ONLY, provenance: { tool: GI.TOOL }, case_spec: spec, case_intake: intake };
    const loaded = GI.parseFile(JSON.stringify(envelope));
    const row = { name: c.name, envelope, problems: GI.fileProblems(envelope), loader_ok: loaded.ok, loader_code: loaded.code || null };
    if (loaded.ok) {
      row.rebuilt = GI.buildFile(loaded.state, task.opts || {});
      row.same_spec = same(row.rebuilt.case_spec, spec);
      row.same_intake = same(row.rebuilt.case_intake, intake);
    }
    return row;
  });
} else if (task.kind === "engine") {
  // the same id rule and the same research-use-only sentence as the Step 1 engine
  const GE = require(join(here, "..", "..", "web", "js", "engine.js"));
  out = { normalized: task.inputs.map((s) => [GI.normalizeHpo(s), GE.normalizeHpoId(s)]), ruo: [GI.RESEARCH_USE_ONLY, GE.RESEARCH_USE_ONLY] };
} else if (task.kind === "call") {
  out = task.calls.map((c) => {
    if (c.get) return GI[c.get];
    try { return { value: GI[c.fn](...revive(c.args || [])) }; } catch (e) { return { error: String(e && e.message ? e.message : e) }; }
  });
} else throw new Error("unknown task kind");
process.stdout.write(JSON.stringify(out));
