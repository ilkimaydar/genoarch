// Checks of the pure helpers in web/js/firstuse.js under Node: no DOM, no network, no clock, no random numbers.
// Usage: node tests/js/firstuse_check.mjs <scenario> <spec.json>      (prints one JSON object on stdout)
//
// The scenarios read the page's own modules (web/js/engine.js, web/js/firstuse.js) and, where a scenario says so, the committed index and calibration
// (spec.indexPath, spec.calibrationPath). The inputs are HPO ids of the page's example sets or made-up records labelled SYNTHETIC; no patient data.
// The pytest wrappers are tests/js/test_first_use.py and the tests that follow it for later findings of the same file.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const ROOT = join(here, "..", "..");
const require = createRequire(import.meta.url);
const GE = require(join(ROOT, "web", "js", "engine.js"));
const FU = require(join(ROOT, "web", "js", "firstuse.js"));

async function load(spec) {
  const doc = await GE.decodeIndexBytes(readFileSync(spec.indexPath));
  const calibration = spec.calibrationPath ? JSON.parse(readFileSync(spec.calibrationPath, "utf8")) : {};
  return { doc, calibration, engine: new GE.Engine(doc, calibration) };
}

const SCENARIOS = {};

// F05: marks on ranked diseases. SYNTHETIC records: three sources, a name that differs only in case and punctuation, and two entries of one source with one name.
SCENARIOS.flags_synthetic = () => {
  const kb = {
    diseaseIds: ["OMIM:900001", "ORPHA:900001", "DECIPHER:900001", "OMIM:900002", "OMIM:900003", "OMIM:900004", "ORPHA:900005"],
    diseaseNames: ["Example syndrome X", "example syndrome  X.", "EXAMPLE SYNDROME X", "Example syndrome Y", "Example syndrome Z", "Example syndrome Z", "Example syndrome Q"],
  };
  const ranked = [
    { id: "OMIM:900001", name: "Example syndrome X", genes: ["GENEA"] },
    { id: "ORPHA:900001", name: "example syndrome  X.", genes: [] },
    { id: "OMIM:900002", name: "Example syndrome Y", genes: [] },
    { id: "OMIM:900003", name: "Example syndrome Z", genes: ["GENEB", "GENEC"] },
    { id: "ORPHA:900005", name: "Example syndrome Q", genes: ["GENED"] },
  ];
  const sources = (u) => GE.UNIVERSES[u];
  return {
    universes: GE.UNIVERSES,
    all: FU.diseaseFlags(kb, ranked, sources("all")),
    omim: FU.diseaseFlags(kb, ranked, sources("omim")),
    no_universe: FU.diseaseFlags(kb, ranked, null),
    no_kb: FU.diseaseFlags(null, ranked, sources("all")),
    keys: ["Marfan syndrome", "MARFAN  SYNDROME.", "Marfan-syndrome", "", null].map((n) => FU.nameKey(n)),
    ids: [FU.idList(["A:1"]), FU.idList(["A:1", "A:2", "A:3"]), FU.idList(["A:1", "A:2", "A:3", "A:4", "A:5"])],
  };
};

// F05: the three example sets of the page on the committed index: what the marks say about the ranked diseases, and whether the probabilities of the genes
// add up to what the page says they add up to (1 minus the share without a linked gene), in both disease-source settings.
const EXAMPLES = {
  marfan: ["HP:0001166", "HP:0001083", "HP:0002616", "HP:0001519", "HP:0000545"],
  seizures: ["HP:0002373", "HP:0002123", "HP:0001251", "HP:0001263"],
  nonspecific: ["HP:0001263", "HP:0001249"],
};
SCENARIOS.real_examples = async (spec) => {
  const { engine } = await load(spec), out = {};
  for (const [key, ids] of Object.entries(EXAMPLES)) {
    out[key] = {};
    for (const universe of ["all", "omim"]) {
      const full = engine.analyze(ids, [], { null_samples: 0, top_k: 100000, universe });
      const shown = engine.analyze(ids, [], { null_samples: 0, top_k: 20, universe });
      const flags = FU.diseaseFlags(engine.kb, shown.diseases.slice(0, 15), GE.UNIVERSES[universe]);
      out[key][universe] = {
        gene_sum: full.genes.reduce((a, g) => a + g.posterior, 0), disease_sum: full.diseases.reduce((a, d) => a + d.posterior, 0),
        no_known_gene_mass: full.uncertainty.no_known_gene_mass, n_genes: full.genes.length, n_diseases: full.diseases.length,
        top15: shown.diseases.slice(0, 15).map((d, k) => ({ rank: d.rank, id: d.id, name: d.name, n_genes: d.genes.length, posterior: d.posterior, no_gene: flags[k].no_gene, same_name: flags[k].same_name })),
      };
    }
  }
  return out;
};

// F04: the four sentences, with every figure present, with parts missing, and with values that are not numbers. SYNTHETIC figures, chosen so that each differs from the others.
SCENARIOS.howto = () => {
  const ev = { n_cases: 100, default_config: { n_cases: 100, ece_15: 0.12345, gene_ece_15: 0.2, disease_top1: 0.5, gene_top1: 0.6 } };
  const strict = { ece_15: "0.101 (0.050-0.150)", disease_top1: "0.251 (0.200-0.300)", gene_top1: "0.302", mean_confidence: "0.333" };
  const res = { uncertainty: { no_known_gene_mass: 0.4 }, settings: { T: 0.5, beta: 0 } };
  return {
    full: FU.howToSentences({ evaluation: ev, strict, result: res }),
    no_eval: FU.howToSentences({ strict, result: res }),
    no_strict: FU.howToSentences({ evaluation: ev, result: res }),
    no_result: FU.howToSentences({ evaluation: ev, strict }),
    empty: FU.howToSentences({}),
    nothing: FU.howToSentences(),
    bad_values: FU.howToSentences({ evaluation: { default_config: { ece_15: "x", gene_ece_15: NaN, disease_top1: null, gene_top1: Infinity } }, strict: { ece_15: "n/a", gene_top1: "" }, result: res }),
    n_from_evaluation: FU.howToSentences({ evaluation: { n_cases: 6726 } })[0].slice(0, 80),
  };
};

// F22: the opt-in rule for server detection, on small stand-ins for the document and the location.
SCENARIOS.server_rule = () => {
  const doc = (content, embedded) => ({
    querySelector: (sel) => (sel === 'meta[name="genoarch-server"]' && content !== undefined ? { getAttribute: () => content } : null),
    getElementById: (id) => (id === "ga-index" && embedded ? {} : null),
  });
  return {
    detect: FU.serverDetectionOn(doc("detect"), { protocol: "https:" }),
    detect_upper_and_spaces: FU.serverDetectionOn(doc("  Detect "), { protocol: "http:" }),
    off: FU.serverDetectionOn(doc("off"), { protocol: "https:" }),
    empty: FU.serverDetectionOn(doc(""), { protocol: "https:" }),
    no_tag: FU.serverDetectionOn(doc(undefined), { protocol: "https:" }),
    from_disk: FU.serverDetectionOn(doc("detect"), { protocol: "file:" }),
    embedded_index: FU.serverDetectionOn(doc("detect", true), { protocol: "https:" }),
    no_document: FU.serverDetectionOn(null, { protocol: "https:" }),
    no_location: FU.serverDetectionOn(doc("detect"), null),
  };
};

// F16: the knowledge date from metadata of several shapes (SYNTHETIC dates), the CSV line, and the manifest of the committed index.
SCENARIOS.knowledge = () => {
  const meta = (o, a) => ({ ontology_version: o, annotation_header: a === undefined ? undefined : { version: a } });
  const csv = ["# Genoarch results", "# engine: x", "# columns: a", "table,rank", "query,1", ""].join("\r\n");
  const state = { engine: { kb: { meta: meta("2030-01-05", "2030-01-09") } } };
  return {
    both: FU.knowledgeAsOf(meta("2030-01-05", "2030-01-09")), reversed: FU.knowledgeAsOf(meta("2030-02-01", "2030-01-09")),
    only_ontology: FU.knowledgeAsOf(meta("2030-01-05")), only_annotation: FU.knowledgeAsOf({ annotation_header: { version: "2030-03-04" } }),
    with_prefix: FU.knowledgeAsOf(meta("v2030-01-05", "2030-01-06T10:00:00Z")), none: FU.knowledgeAsOf({}), nothing: FU.knowledgeAsOf(null), not_dates: FU.knowledgeAsOf(meta("latest", "n/a")),
    sentence: FU.knowledgeSentence(meta("2030-01-05", "2030-01-09")), sentence_unknown: FU.knowledgeSentence({}),
    line: FU.knowledgeLine(meta("2030-01-05", "2030-01-09")), line_unknown: FU.knowledgeLine({}),
    for_page: FU.knowledgeSentenceFor(state),
    for_server: FU.knowledgeSentenceFor({ useServer: true, serverHealth: { ontology_version: "2031-05-06", annotation_version: "2031-05-07" }, engine: state.engine }),
    for_server_without_reply: FU.knowledgeSentenceFor({ useServer: true, serverHealth: null, engine: state.engine }),
    csv: FU.csvWithKnowledge(csv, state), csv_without_columns: FU.csvWithKnowledge("# a\r\ntable,rank\r\n", state),
  };
};
SCENARIOS.manifest = async (spec) => {
  const { engine } = await load(spec);
  return FU.buildManifest(GE.provenanceBlock({ engine }));
};
SCENARIOS.manifest_missing = () => FU.buildManifest({});

SCENARIOS.references = () => FU.REFERENCES;

// F05: the fixed sentences, for a given share.
SCENARIOS.sentences = () => ({
  no_gene: FU.noGeneHtml("49%"),
  legend_both: FU.flagLegend([{ no_gene: true, same_name: [] }, { no_gene: false, same_name: ["ORPHA:1"] }]),
  legend_gene_only: FU.flagLegend([{ no_gene: true, same_name: [] }]),
  legend_dup_only: FU.flagLegend([{ no_gene: false, same_name: ["ORPHA:1"] }]),
  legend_none: FU.flagLegend([{ no_gene: false, same_name: [] }]),
  example_one: FU.exampleMessage({ label: "Test set", present: ["HP:1"], absent: [] }),
  example_many: FU.exampleMessage({ label: "Test set", present: ["HP:1", "HP:2"], absent: ["HP:3"] }),
  example_note: FU.exampleNoteText({ label: "Test set" }),
});

async function main() {
  const [name, specPath] = process.argv.slice(2);
  const spec = specPath ? JSON.parse(readFileSync(specPath, "utf8")) : {};
  if (!SCENARIOS[name]) throw new Error("unknown scenario " + name);
  const out = await SCENARIOS[name](spec);
  process.stdout.write(JSON.stringify(out), () => process.exit(0));
}
main().catch((e) => { process.stderr.write(String((e && e.stack) || e) + "\n"); process.exit(1); });
