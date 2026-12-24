/* Genoarch case intake rules: pure helpers for the browser intake page (web/intake.html, page code in intake.js).
 * No DOM, no network, no clock and no random numbers (a random function is passed in where one is needed), so Node can test them.
 * Field names, enumerations and the 20 completeness rules follow stage S19 (CaseIntake 1.0, rule set S19-rules-0.1) and the A10 CaseSpec
 * fields that S19 reads. The JSON Schema for the downloaded file is web/data/case_intake.schema.json. Keep both in step with
 * packages/genoarch_schema by hand: that package is written by another work package and is not read from here.
 * Everything in this file is research-use-only tooling. The identifier check is a best-effort guard, not a guarantee. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchIntake = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const SCHEMA_VERSION = "1.0";
  const RULESET_VERSION = "S19-rules-0.1";
  // Thresholds are S19 configuration defaults, not evidence-based values (S19 owner decision D-S19-6).
  const CONFIG = Object.freeze({ min_present_terms: 3, pre_acmg_year: 2015, review_stale_after_years: 1 });
  const FILE_TYPE = "genoarch.case_intake";
  const FILE_VERSION = "1.0";
  const TOOL = "genoarch-intake-page 0.1.0";
  const RESEARCH_USE_ONLY = "Research use only. Genoarch is not a medical device and must not be used for diagnosis, treatment or any clinical decision.";
  const LIMITS = Object.freeze({ present: 60, absent: 60, variants: 25, tests: 30, prior_variants: 25, data_kinds: 7, file_chars: 262144, paste_chars: 20000 });
  const YEARS = Object.freeze({ min: 1990, max: 2100, intake_min: 2000 });

  // ---- enumerations: [value, label]. Values are the S19 codes; labels are plain-language page copy ----------
  const TRI = [["YES", "Yes"], ["NO", "No"], ["UNKNOWN", "Not known"]];
  const ENUMS = {
    f1_gate: [["UNKNOWN", "Not known"], ["OPEN", "Open"], ["CLOSED", "Closed"]],
    pheno_source: [["UNKNOWN", "Not known"], ["CLINICIAN_CODED", "Coded by a clinician"], ["PATIENT_REPORTED", "Reported by the patient or family"],
      ["TEXT_EXTRACTED_REVIEWED", "Extracted from text and checked by a person"], ["TEXT_EXTRACTED_UNREVIEWED", "Extracted from text, not checked"]],
    prior_tests_status: [["LISTED", "Listed below"], ["NONE_DONE", "No genetic tests were done"], ["UNKNOWN", "Not known"]],
    prior_variants_status: [["LISTED", "Listed below"], ["NONE_REPORTED", "No variants were reported"], ["UNKNOWN", "Not known"]],
    method: [["UNKNOWN", "Not known"], ["KARYOTYPE", "Karyotype"], ["FISH", "FISH (targeted chromosome probe)"], ["CMA", "Chromosomal microarray (CMA)"],
      ["MLPA_OR_TARGETED_CNV", "MLPA or other targeted copy-number test"], ["SANGER_SINGLE_GENE", "Sanger sequencing of one gene"],
      ["TARGETED_PANEL", "Gene panel"], ["EXOME", "Exome sequencing"], ["GENOME_SHORT_READ", "Genome sequencing, short reads"],
      ["GENOME_LONG_READ", "Genome sequencing, long reads"], ["RNA_SEQ", "RNA sequencing"], ["MITOCHONDRIAL", "Mitochondrial DNA test"],
      ["REPEAT_EXPANSION", "Repeat-expansion test"], ["METHYLATION", "Methylation test"], ["BIOCHEMICAL", "Biochemical or enzyme test"], ["OTHER", "Other test"]],
    analysis_scope: [["UNKNOWN", "Not known"], ["EXOME_OR_GENOME_WIDE", "All genes read (exome-wide or genome-wide)"], ["GENE_PANEL", "A gene panel"],
      ["SINGLE_GENE", "One gene"], ["TARGETED_VARIANT", "One targeted variant"], ["NOT_APPLICABLE", "Not applicable to this test"]],
    gene_count: [["UNKNOWN", "Not known"], ["LT_10", "Fewer than 10 genes"], ["10_TO_99", "10 to 99 genes"], ["100_TO_999", "100 to 999 genes"],
      ["GE_1000", "1,000 or more genes"], ["NOT_APPLICABLE", "Not applicable"]],
    setting: [["UNKNOWN", "Not known"], ["CLINICAL", "Clinical laboratory"], ["RESEARCH", "Research study"], ["DIRECT_TO_CONSUMER", "Direct-to-consumer"]],
    result: [["UNKNOWN", "Not known"], ["NEGATIVE", "Negative (nothing reported)"], ["VUS_ONLY", "Only variants of uncertain significance"],
      ["PARTIAL_FINDING", "Partial finding (for example one variant in a recessive gene)"], ["INCONCLUSIVE_QC", "Inconclusive (quality problem)"]],
    genome_build: [["UNKNOWN", "Not known"], ["GRCh37", "GRCh37"], ["GRCh38", "GRCh38"], ["T2T_CHM13", "T2T-CHM13"], ["NOT_APPLICABLE", "Not applicable"]],
    design: [["UNKNOWN", "Not known"], ["PROBAND_ONLY", "Affected person only"], ["TRIO", "Trio (affected person and both parents)"], ["OTHER_FAMILY", "Other family members"]],
    reanalysis: [["UNKNOWN", "Not known"], ["NONE_SINCE_REPORT", "None since the report"], ["LAB_REANALYSIS", "Laboratory reanalysis"], ["RESEARCH_REANALYSIS", "Research reanalysis"]],
    data_available: [["REPORT_ON_FILE", "Report"], ["VCF", "VCF file"], ["GVCF", "gVCF file"], ["CRAM_OR_BAM", "CRAM or BAM file"], ["FASTQ", "FASTQ files"],
      ["TARGET_BED", "Target regions (BED)"], ["COVERAGE_TABLE", "Coverage table"]],
    coverage: [["UNKNOWN", "Not known"], ["PER_GENE_TABLE", "Per-gene coverage table"], ["REGION_FILE", "Region file"], ["REPORT_STATEMENT", "Statement in the report"],
      ["NONE", "None available"]],
    reported_class: [["NOT_PROVIDED", "Not provided"], ["PATHOGENIC", "Pathogenic"], ["LIKELY_PATHOGENIC", "Likely pathogenic"],
      ["UNCERTAIN_SIGNIFICANCE", "Uncertain significance"], ["LIKELY_BENIGN", "Likely benign"], ["BENIGN", "Benign"]],
    zygosity: [["UNKNOWN", "Not known"], ["HET", "Heterozygous"], ["HOM", "Homozygous"], ["HEMI", "Hemizygous"]],
    origin: [["UNKNOWN", "Not known"], ["DE_NOVO", "De novo (in neither parent)"], ["MATERNAL", "Inherited from the mother"], ["PATERNAL", "Inherited from the father"],
      ["INHERITED_UNKNOWN_PARENT", "Inherited, parent not known"], ["PARENTS_NOT_TESTED", "Parents not tested"]],
    pv_assembly: [["UNKNOWN", "Not known"], ["GRCh37", "GRCh37"], ["GRCh38", "GRCh38"]],
    moi: [["UNKNOWN", "Not known"], ["AD", "Autosomal dominant"], ["AR", "Autosomal recessive"], ["XLD", "X-linked dominant"], ["XLR", "X-linked recessive"],
      ["MT", "Mitochondrial"]],
    lab_fit: [["NOT_STATED", "Not stated"], ["FIT", "Fits"], ["PARTIAL_FIT", "Partly fits"], ["MISFIT", "Does not fit"]],
    parents_available: [["UNKNOWN", "Not known"], ["BOTH", "Both parents"], ["MOTHER_ONLY", "Mother only"], ["FATHER_ONLY", "Father only"], ["NONE", "Neither parent"]],
    affected_relatives: [["UNKNOWN", "Not known"], ["NONE", "None"], ["ONE", "One"], ["TWO_OR_MORE", "Two or more"]],
    tri: TRI,
    pedigree: [["UNKNOWN", "Not known"], ["NONE", "No pedigree"], ["DRAWN_ONLY", "Drawn only, not structured"], ["STRUCTURED_AVAILABLE", "Structured pedigree available"]],
    ancestry_status: [["NOT_DECLARED", "Not declared"], ["DECLARED_SELF", "Declared by the person or family"], ["DECLARED_FROM_LAB", "Declared in a laboratory report"],
      ["DECLINED", "The person declined to say"]],
    assembly: [[null, "Not stated"], ["GRCh38", "GRCh38"], ["GRCh37", "GRCh37"]],
    inheritance: [["unknown", "Not known"], ["AD", "Autosomal dominant"], ["AR", "Autosomal recessive"], ["XLD", "X-linked dominant"], ["XLR", "X-linked recessive"],
      ["MT", "Mitochondrial"]],
    sex: [["unknown", "Not known"], ["F", "Female"], ["M", "Male"]],
  };
  const VALUES = {};
  for (const [name, list] of Object.entries(ENUMS)) VALUES[name] = list.map((x) => x[0]);
  function enumLabel(name, value) {
    const hit = (ENUMS[name] || []).find((x) => x[0] === value);
    return hit ? hit[1] : null;
  }

  // Onset classes: the 22 descendants of "Clinical modifier > Onset" (HP:0003674) in HPO release 2026-09-01, in life-course order.
  // tests/core/test_web_intake.py checks every id and name against the shipped index. The page offers these so that no free text is needed.
  const ONSET_CLASSES = Object.freeze([
    ["HP:0030674", "Antenatal onset"], ["HP:0011460", "Embryonal onset"], ["HP:0034199", "Late first trimester onset"], ["HP:0034198", "Second trimester onset"],
    ["HP:0034197", "Third trimester onset"], ["HP:0011461", "Fetal onset"], ["HP:0003577", "Congenital onset"], ["HP:0003623", "Neonatal onset"],
    ["HP:0003593", "Infantile onset"], ["HP:0011463", "Childhood onset"], ["HP:0003621", "Juvenile onset"], ["HP:0410280", "Pediatric onset"],
    ["HP:0011462", "Young adult onset"], ["HP:0025708", "Early young adult onset"], ["HP:0025709", "Intermediate young adult onset"],
    ["HP:0025710", "Late young adult onset"], ["HP:0003596", "Middle age onset"], ["HP:0003584", "Late onset"], ["HP:0003581", "Adult onset"],
    ["HP:4000040", "Puerpural onset"], ["HP:6000314", "Perimenopausal onset"], ["HP:6000315", "Postmenopausal onset"],
  ]);
  const ROOT_PHENOTYPE = "HP:0000118";

  // ---- patterns (identical to the S19 contract; A10 CaseSpec for hgvs_g) ---------------------------------------
  const POS = "(?:[-*]?\\d+(?:[+-]\\d+)?)";
  const EDIT = "(?:[ACGT]>[ACGT]|del[ACGT]*|dup[ACGT]*|ins[ACGT]+|delins[ACGT]+|inv|=)";
  const PATTERNS = {
    hpo: "^HP:\\d{7}$",
    hgvs_g: "^(chr)?[\\dXYM]+:g\\.\\d+[ACGT]+>[ACGT]+$",
    hgvs_c: "^(?:NM_\\d{6,9}\\.\\d{1,3}:c|NR_\\d{6,9}\\.\\d{1,3}:n|NC_\\d{6}\\.\\d{1,3}:m)\\." + POS + "(?:_" + POS + ")?" + EDIT + "$",
    gene: "^[A-Za-z][A-Za-z0-9-]{0,14}$",
    case_ref: "^[A-Za-z0-9_-]{8,64}$",
    test_id: "^T\\d{2}$",
    variant_id: "^V\\d{2}$",
  };
  const RE = {};
  for (const [k, v] of Object.entries(PATTERNS)) RE[k] = new RegExp(v);

  // ---- S19 reference tables ----------------------------------------------------------------------------------
  const SEQ = new Set(["TARGETED_PANEL", "EXOME", "GENOME_SHORT_READ", "GENOME_LONG_READ"]);
  const ESGS = new Set(["EXOME", "GENOME_SHORT_READ", "GENOME_LONG_READ"]);
  const NEEDS_BUILD = new Set([...SEQ, "CMA", "RNA_SEQ"]);
  const RAW = new Set(["VCF", "GVCF", "CRAM_OR_BAM", "FASTQ"]);
  // rule -> [code, severity, consumers, ask key, effect]. The effect text is S19's wording, kept for the coded request.
  const RULES = {
    R01: ["F1_GATE_NOT_OPEN", "BLOCKING", ["ALL"], "ASK_F1_GATE", "no stage runs"],
    R02: ["NOTHING_TO_ANALYSE", "BLOCKING", ["ALL"], "ASK_PHENOTYPE_OR_VARIANT", "no stage runs"],
    R03: ["NO_PHENOTYPE_TERMS", "LIMITING", ["S01", "S05"], "ASK_PHENOTYPE", "S01 and S05 cannot rank by phenotype"],
    R04: ["FEW_PHENOTYPE_TERMS", "LIMITING", ["S01", "S05"], "ASK_PHENOTYPE_MORE", "phenotype ranking is weakly constrained"],
    R05: ["ONSET_UNKNOWN", "LIMITING", ["S01", "S03"], "ASK_ONSET", "onset-based filters and priors are skipped"],
    R06: ["PHENOTYPE_REVIEW_UNKNOWN_OR_OLD", "ADVISORY", ["S01", "S08"], "ASK_PHENOTYPE_REVIEW", "re-phenotyping is not triggered"],
    R07: ["PRIOR_TESTS_STATUS_UNKNOWN", "LIMITING", ["S02", "S05", "S08"], "ASK_PRIOR_TESTS", "negatives cannot be read; assays may be duplicated"],
    R08: ["TEST_YEAR_UNKNOWN", "LIMITING", ["S08"], "ASK_TEST_YEAR", "elapsed-time rerun trigger cannot be computed"],
    R09: ["TEST_BUILD_UNKNOWN", "LIMITING", ["S02"], "ASK_TEST_BUILD", "coordinates of reported findings are ambiguous"],
    R10: ["COVERAGE_STATEMENT_MISSING", "LIMITING", ["2b", "S02", "S05"], "ASK_COVERAGE", "S02 abstains on candidate-gene coverage; negatives not exclusions"],
    R11: ["RAW_DATA_NOT_HELD", "ADVISORY", ["S08", "2a"], "ASK_RAW_DATA", "only report-level reanalysis is possible"],
    R12: ["PRIOR_VARIANTS_NOT_LISTED", "LIMITING", ["S03", "S04", "S08"], "ASK_PRIOR_VARIANTS", "reported VUS cannot be re-interpreted"],
    R13: ["PRIOR_VARIANT_DETAIL_GAP", "ADVISORY", ["S03", "S04"], "ASK_VARIANT_DETAIL", "origin or zygosity not used in inheritance filtering"],
    R14: ["PARENTS_AVAILABILITY_UNKNOWN", "LIMITING", ["S03"], "ASK_PARENTS", "de novo and segregation logic is skipped"],
    R15: ["FAMILY_HISTORY_UNKNOWN", "LIMITING", ["S03"], "ASK_FAMILY_HISTORY", "inheritance prior stays uninformative"],
    R16: ["PEDIGREE_NOT_STRUCTURED", "ADVISORY", ["16", "S03"], "ASK_PEDIGREE", "segregation analysis is not available"],
    R17: ["SAMPLE_AVAILABILITY_UNKNOWN", "ADVISORY", ["S05"], "ASK_SAMPLES", "L4 cannot tell which assays are feasible"],
    R18: ["ANCESTRY_NOT_DECLARED", "ADVISORY", ["S03"], "ASK_ANCESTRY_STATUS", "S03 uses its undeclared-ancestry path"],
    R19: ["SPEC_ASSEMBLY_MISSING", "LIMITING", ["S02"], "ASK_ASSEMBLY", "variants cannot be placed on a build"],
    R20: ["PRIOR_RESULT_SELF_REPORTED", "ADVISORY", ["S05", "S08"], "ASK_REPORT_COPY", "result is attested, not verified"],
  };
  // The three abstention messages are the exact S19 / SI1 register texts (SI1-M095, M096, M097).
  const MESSAGES = {
    HOLD_F1_GATE: "Analysis is paused because this case's data-use record (step F1) is not marked open. Nothing was run. " +
      "Complete or open the record in F1, then submit the intake again.",
    HOLD_NOTHING_TO_ANALYSE: "There is nothing to analyse yet: the case has no phenotype terms and no variants. " +
      "Add at least one coded phenotype term or one variant, then submit again.",
    HOLD_SCHEMA: "The intake was rejected because some fields are not allowed or not coded. " +
      "Only the field paths are listed, not their values. Replace them with coded choices and submit again.",
  };

  // ---- small helpers -------------------------------------------------------------------------------------------
  const hasOwn = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
  const isInt = (v) => typeof v === "number" && Number.isInteger(v);
  const inYears = (v, lo, hi) => isInt(v) && v >= (lo === undefined ? YEARS.min : lo) && v <= (hi === undefined ? YEARS.max : hi);
  const clone = (v) => JSON.parse(JSON.stringify(v));
  const pad2 = (n) => String(n).padStart(2, "0");
  const str = (v) => (v === null || v === undefined ? "" : String(v));

  // ---- schema check: a port of the S19 pydantic models, reporting field paths only -------------------------------
  const lit = (vals) => ({ k: "lit", vals });
  const pat = (re) => ({ k: "pat", re });
  const int = (lo, hi) => ({ k: "int", lo, hi });
  const opt = (t) => ({ k: "opt", t });
  const arr = (t, max) => ({ k: "arr", t, max });
  const model = (fields, req, after) => ({ k: "obj", fields, req, after });
  const YEAR = int(YEARS.min, YEARS.max);

  const TRI_T = lit(VALUES.tri);
  const SPEC_T = model({
    schema_version: lit([SCHEMA_VERSION]), present_phenotypes: arr(pat(RE.hpo), LIMITS.present), absent_phenotypes: arr(pat(RE.hpo), LIMITS.absent),
    variants: arr(pat(RE.hgvs_g), LIMITS.variants), assembly: opt(lit(["GRCh38", "GRCh37"])), inheritance: lit(VALUES.inheritance), sex: lit(VALUES.sex),
    onset_hpo: opt(pat(RE.hpo)),
  }, []);
  const TEST_T = model({
    test_id: pat(RE.test_id), method: lit(VALUES.method), analysis_scope: lit(VALUES.analysis_scope), gene_count: lit(VALUES.gene_count),
    setting: lit(VALUES.setting), report_year: opt(YEAR), result: lit(VALUES.result), genome_build: lit(VALUES.genome_build), design: lit(VALUES.design),
    reanalysis: lit(VALUES.reanalysis), data_available: arr(lit(VALUES.data_available), LIMITS.data_kinds), coverage: lit(VALUES.coverage),
  }, ["test_id", "method", "analysis_scope", "gene_count", "setting", "report_year", "result", "genome_build", "design", "reanalysis", "data_available", "coverage"],
  (t) => new Set(t.data_available).size === t.data_available.length);
  const VARIANT_T = model({
    variant_id: pat(RE.variant_id), test_id: pat(RE.test_id), gene: opt(pat(RE.gene)), hgvs_g: opt(pat(RE.hgvs_g)), hgvs_c: opt(pat(RE.hgvs_c)),
    assembly: lit(VALUES.pv_assembly), reported_class: lit(VALUES.reported_class), zygosity: lit(["HET", "HOM", "HEMI", "UNKNOWN"]),
    origin: lit(VALUES.origin), reported_gene_moi: lit(VALUES.moi), lab_phenotype_fit: lit(VALUES.lab_fit),
  }, ["variant_id", "test_id", "gene", "hgvs_g", "hgvs_c", "assembly", "reported_class", "zygosity", "origin", "reported_gene_moi", "lab_phenotype_fit"],
  (v) => !(v.gene === null && v.hgvs_g === null && v.hgvs_c === null));
  const FAMILY_T = model({
    parents_available: lit(VALUES.parents_available), affected_relatives: lit(VALUES.affected_relatives), parental_consanguinity: TRI_T, pedigree: lit(VALUES.pedigree),
  }, ["parents_available", "affected_relatives", "parental_consanguinity", "pedigree"]);
  const SAMPLES_T = model({
    proband_dna: TRI_T, proband_rna_or_tissue: TRI_T, parent_dna: TRI_T, affected_relative_dna: TRI_T, resampling_possible: TRI_T,
  }, ["proband_dna", "proband_rna_or_tissue", "parent_dna", "affected_relative_dna", "resampling_possible"]);
  const INTAKE_T = model({
    schema_version: lit([SCHEMA_VERSION]), f1_case_ref: pat(RE.case_ref), f1_gate: lit(["OPEN", "CLOSED", "UNKNOWN"]), intake_year: int(YEARS.intake_min, YEARS.max),
    phenotyping: model({ source: lit(VALUES.pheno_source), last_review_year: opt(YEAR) }, ["source", "last_review_year"]),
    prior_tests_status: lit(VALUES.prior_tests_status), prior_tests: arr(TEST_T, LIMITS.tests),
    prior_variants_status: lit(VALUES.prior_variants_status), prior_variants: arr(VARIANT_T, LIMITS.prior_variants),
    family: FAMILY_T, samples: SAMPLES_T, ancestry_status: lit(VALUES.ancestry_status),
  }, ["f1_case_ref", "f1_gate", "intake_year", "phenotyping", "prior_tests_status", "prior_variants_status", "family", "samples", "ancestry_status"],
  (i) => {
    const tests = i.prior_tests || [], variants = i.prior_variants || [];
    const ids = tests.map((t) => t.test_id);
    if (new Set(ids).size !== ids.length) return false;
    if ((i.prior_tests_status === "LISTED") !== (tests.length > 0)) return false;
    if ((i.prior_variants_status === "LISTED") !== (variants.length > 0)) return false;
    const vids = variants.map((v) => v.variant_id);
    if (new Set(vids).size !== vids.length) return false;
    return variants.every((v) => ids.includes(v.test_id));
  });

  const joinPath = (base, key) => (base === "" ? String(key) : base + "." + key);
  // Returns true when v is valid for type t; pushes the path of every failing field onto errs. A model-level check (the "after"
  // function) runs only when every field of that model is valid, as pydantic does, and reports at the model's own path.
  function check(t, v, path, errs) {
    switch (t.k) {
      case "lit": if (typeof v === "string" && t.vals.includes(v)) return true; break;
      case "pat": if (typeof v === "string" && t.re.test(v)) return true; break;
      case "int": if (isInt(v) && v >= t.lo && v <= t.hi) return true; break;
      case "opt": return v === null ? true : check(t.t, v, path, errs);
      case "arr": {
        if (!Array.isArray(v)) break;
        let ok = true;
        v.forEach((x, i) => { if (!check(t.t, x, joinPath(path, i), errs)) ok = false; });
        if (v.length > t.max) ok = false;
        if (!ok) { if (v.length > t.max) errs.push(path); return false; }
        return true;
      }
      case "obj": {
        if (!isObj(v)) break;
        let ok = true;
        for (const key of Object.keys(v)) if (!hasOwn(t.fields, key)) { errs.push(joinPath(path, key)); ok = false; }
        for (const name of Object.keys(t.fields)) {
          if (!hasOwn(v, name)) { if (t.req.includes(name)) { errs.push(joinPath(path, name)); ok = false; } continue; }
          if (!check(t.fields[name], v[name], joinPath(path, name), errs)) ok = false;
        }
        if (ok && t.after && !t.after(v)) { errs.push(path); ok = false; }
        return ok;
      }
      default: break;
    }
    errs.push(path);
    return false;
  }
  // S19 _safe_path: dotted field path, "<model>" for the model itself, "<invalid_key>" for an odd key. Values are never shown.
  function safePath(p) {
    if (p === "") return "<model>";
    return p.length <= 60 && /^[A-Za-z0-9._-]+$/.test(p) ? p : "<invalid_key>";
  }
  /** Sorted, de-duplicated field paths (at most 20) at which rawSpec or rawIntake break the S19 schema. Empty means valid.
   * As in S19, the intake is read only when the spec is valid; opts.all lists the paths of both. */
  function schemaPaths(rawSpec, rawIntake, opts) {
    const errs = [];
    check(SPEC_T, rawSpec, "", errs);
    if (!errs.length || (opts && opts.all)) check(INTAKE_T, rawIntake, "", errs);
    return Array.from(new Set(errs.map(safePath))).sort().slice(0, 20);
  }

  // ---- identifier check for the case reference ------------------------------------------------------------------
  const MSG = {
    ref: {
      REQUIRED: "Enter a reference for this case, or use the button to make a random one.",
      EMAIL_OR_WEB: "This looks like an email address or a web address. Use a random reference instead.",
      PHONE: "This looks like a telephone number or another personal number. Use a random reference instead.",
      RECORD_ID: "This looks like a record number or a government identifier. Use a random reference instead.",
      DATE: "This looks like a date, such as a date of birth. Use a random reference instead.",
      NAME: "This looks like a name. Use a random reference instead.",
      CHARS: "Use only letters, digits, hyphen and underscore, with no spaces.",
      LENGTH: "Use 8 to 64 characters.",
      DIGITS: "Include at least two digits, so that the reference cannot be only a name.",
    },
    gene: {
      FORMAT: "Use a gene symbol made of letters, digits and hyphens, up to 15 characters, such as AMT.",
      NOT_SYMBOL: "This is not in the gene list of this index and is not written like a gene symbol. Gene symbols are usually capital letters and digits.",
      NOT_IN_INDEX: "This is not in the gene list of this index. Check the spelling.",
      UNCHECKED: "The gene list is not loaded, so the symbol was checked for format only.",
    },
    hgvs_g: "Use a single genomic change such as chr1:g.100000001A>G (chromosome, position, reference base, new base).",
    hgvs_c: "Use a coding change with its transcript, such as NM_000481.4:c.1234A>T.",
    year: (lo, hi) => "Enter a four-digit year from " + lo + " to " + hi + ", or leave it empty if not known.",
    year_required: (lo, hi) => "Enter a four-digit year from " + lo + " to " + hi + ".",
  };
  // Words that are fine in a reference: all-capital words are treated as codes anyway; these also pass in title case.
  const GENERIC_WORDS = new Set(("case sample patient proband family synth test demo base hold incomplete complete example ref person pseudo anon subject study cohort " +
    "trio quad solo control").split(" "));
  // A small list of common given names and surnames from several regions. It is illustrative and far from complete: the check
  // is a guard against careless entry, and the real protection is that people attest they enter no identifying information.
  const NAMES = new Set(("james john robert michael william david richard joseph thomas charles christopher daniel matthew anthony donald steven paul andrew joshua kenneth " +
    "kevin brian george edward ronald timothy jason jeffrey ryan jacob gary nicholas eric jonathan stephen larry justin scott brandon benjamin samuel gregory alexander patrick " +
    "frank raymond jack dennis jerry tyler aaron jose adam nathan henry douglas zachary peter kyle walter ethan jeremy harold keith christian roger noah gerald carl terry sean " +
    "austin arthur lawrence jesse dylan bryan joe jordan billy bruce albert willie gabriel logan alan juan wayne roy ralph randy eugene vincent russell elijah louis bobby " +
    "philip johnny mary patricia jennifer linda elizabeth barbara susan jessica sarah karen lisa nancy betty margaret sandra ashley kimberly emily donna michelle carol amanda " +
    "dorothy melissa deborah stephanie rebecca sharon laura cynthia kathleen amy angela shirley anna brenda pamela nicole samantha katherine emma ruth christine catherine debra " +
    "rachel carolyn janet virginia maria heather diane julie joyce victoria kelly christina lauren joan evelyn olivia judith megan cheryl andrea hannah martha jacqueline " +
    "frances gloria teresa kathryn sara janice jean alice madison doris abigail julia judy sophia denise marilyn beverly amber danielle theresa sophie marie diana brittany " +
    "natalie isabella charlotte alexis kayla " +
    "mohammed muhammad mohamed ahmed ahmad ali omar hassan hussein ibrahim yusuf mustafa khalid fatima aisha zainab maryam layla amina " +
    "wang zhang liu chen yang huang zhao zhou sun zhu guo lin gao luo kim park choi jung kang yoon jang nguyen tran pham " +
    "sato suzuki takahashi tanaka watanabe ito yamamoto nakamura kobayashi singh kumar sharma patel gupta khan reddy nair iyer mehta joshi " +
    "garcia rodriguez martinez hernandez lopez gonzalez perez sanchez ramirez torres flores rivera gomez diaz cruz morales reyes ortiz gutierrez chavez ramos silva santos " +
    "oliveira souza costa pereira rodrigues almeida muller schmidt schneider fischer weber meyer wagner becker schulz hoffmann koch richter klein neumann " +
    "rossi russo ferrari esposito bianchi romano colombo ricci marino greco " +
    "smith johnson williams jones davis miller wilson moore taylor anderson jackson thompson harris clark lewis robinson walker allen wright nelson carter mitchell roberts " +
    "turner phillips campbell parker evans edwards collins stewart morris murphy rogers morgan cooper peterson reed bailey howard ward richardson watson brooks bennett " +
    "hughes sanders myers foster powell jenkins perry sullivan fisher henderson coleman simmons patterson reynolds hamilton graham wallace griffin hayes gibson bryant ellis " +
    "stevens murray marshall owens mcdonald harrison kennedy wells alvarez mendoza castillo olson webb washington tucker freeman burns vasquez snyder simpson crawford jimenez " +
    "porter hunter romero hicks dixon palmer robertson holmes moreno ferguson nichols herrera medina fernandez weaver daniels gardner payne kelley dunn pierce arnold spencer " +
    "peters hawkins hansen castro hoffman elliott cunningham").split(" "));
  const LABELLED_ID = /(?:^|[^A-Za-z])(?:MRN|SSN|NHS|NIN|DOB|PASSPORT|PPS|TFN|CURP|DNI|NIE|NRIC|AADHAAR|AADHAR|HKID|CPR|BSN|PESEL|SIN)(?![A-Za-z])/i;
  const DATE_RES = [
    /(?:^|\D)(?:19|20)\d{2}[-_./](?:0?[1-9]|1[0-2])[-_./](?:0?[1-9]|[12]\d|3[01])(?!\d)/,
    /(?:^|\D)(?:0?[1-9]|[12]\d|3[01])[-_./](?:0?[1-9]|1[0-2])[-_./](?:19|20)\d{2}(?!\d)/,
    /(?:^|\D)(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?!\d)/,
    /(?:^|\D)(?:0[1-9]|[12]\d|3[01])(?:0[1-9]|1[0-2])(?:19|20)\d{2}(?!\d)/,
  ];
  const PHONE_RES = [/\(\d{3}\)\s?\d{3}[\s.-]?\d{4}/, /\d{3}[\s.-]\d{3}[\s.-]\d{4}/, /\+\d[\d\s().-]{6,}/];
  // Number shapes of common national and record identifiers: long digit runs, 3-2-4 and 3-3-3 groups, letter-digit forms of passports and insurance numbers.
  const RECORD_RES = [/\d{9,}/, /\b\d{3}-\d{2}-\d{4}\b/, /\b\d{3}[ -]\d{3}[ -]\d{3}\b/, LABELLED_ID, /(?:^|[^A-Za-z])[A-Za-z]{2}\d{6}[A-Da-d](?![A-Za-z0-9])/,
    /(?:^|[^A-Za-z0-9])[A-Za-z]\d{8}(?!\d)/, /(?:^|\D)\d{8}[A-Za-z](?![A-Za-z0-9])/];

  // True when a run of lower-case letters is made only of two or more listed names, such as "johnsmith".
  function segmentsIntoNames(word) {
    const n = word.length, parts = new Array(n + 1).fill(-1);
    parts[0] = 0;
    for (let i = 3; i <= n; i++) {
      for (let j = 0; j <= i - 3; j++) if (parts[j] >= 0 && NAMES.has(word.slice(j, i))) parts[i] = Math.max(parts[i], parts[j] + 1);
    }
    return parts[n] >= 2;
  }
  function looksLikeName(ref) {
    const spaced = ref.replace(/([a-z])([A-Z])/g, "$1 $2");
    const runs = spaced.match(/[A-Za-z]+/g) || [];
    let titleCase = 0;
    for (const r of runs) {
      const low = r.toLowerCase();
      if (r.length >= 3 && NAMES.has(low) && !GENERIC_WORDS.has(low)) return true;
      if (r.length >= 6 && segmentsIntoNames(low)) return true;
      if (/^[A-Z][a-z]{2,}$/.test(r) && !GENERIC_WORDS.has(low)) titleCase += 1;
    }
    return titleCase >= 2;
  }
  /** Check a case reference. Never returns or echoes the value: only a code and a fixed message. */
  function checkCaseRef(ref) {
    const bad = (code) => ({ ok: false, code, message: MSG.ref[code] });
    if (typeof ref !== "string" || ref === "") return bad("REQUIRED");
    if (ref.includes("@") || /[A-Za-z0-9-]+\.[A-Za-z]{2,}/.test(ref)) return bad("EMAIL_OR_WEB");
    const digits = (ref.match(/\d/g) || []).length;
    if (PHONE_RES.some((re) => re.test(ref)) || (digits >= 9 && /^[\d\s().+-]+$/.test(ref))) return bad("PHONE");
    if (RECORD_RES.some((re) => re.test(ref))) return bad("RECORD_ID");
    if (DATE_RES.some((re) => re.test(ref))) return bad("DATE");
    if (looksLikeName(ref)) return bad("NAME");
    if (!/^[A-Za-z0-9_-]+$/.test(ref)) return bad("CHARS");
    if (ref.length < 8 || ref.length > 64) return bad("LENGTH");
    if (digits < 2) return bad("DIGITS");
    return { ok: true, code: null, message: null };
  }
  const REF_ALPHABET = "BCDFGHJKLMNPQRSTVWXZ23456789"; // no vowels, so a made reference cannot spell a name
  /** Make a random reference such as CASE-K7P2-X9M4. rand must return a number in [0, 1); the page passes a crypto-backed function. */
  function makeCaseRef(rand) {
    const pick = () => {
      const r = Number(rand());
      return REF_ALPHABET[Number.isFinite(r) ? Math.max(0, Math.min(REF_ALPHABET.length - 1, Math.floor(r * REF_ALPHABET.length))) : 0];
    };
    for (let n = 0; n < 100; n++) {
      let a = "", b = "";
      for (let i = 0; i < 4; i++) { a += pick(); b += pick(); }
      const ref = "CASE-" + a + "-" + b;
      if (checkCaseRef(ref).ok) return ref;
    }
    throw new Error("could not make a case reference");
  }

  /** Gene symbol check. ctx.geneMap is a Map of upper-case symbol to canonical symbol (null when the index is not loaded). */
  function checkGene(sym, geneMap) {
    if (!RE.gene.test(sym)) return { severity: "error", code: "FORMAT", message: MSG.gene.FORMAT };
    if (!geneMap) return { severity: "warning", code: "UNCHECKED", message: MSG.gene.UNCHECKED };
    if (geneMap.has(sym.toUpperCase())) return null;
    if (/^[A-Z][A-Z0-9-]*$/.test(sym) || /^C\d+orf\d+$/i.test(sym)) return { severity: "warning", code: "NOT_IN_INDEX", message: MSG.gene.NOT_IN_INDEX };
    return { severity: "error", code: "NOT_SYMBOL", message: MSG.gene.NOT_SYMBOL };
  }

  // ---- HPO ids ------------------------------------------------------------------------------------------------------
  /** HP:0001250 from HP:1250, hp_0001250 and similar; null when the text is not an HPO id. Same rule as GenoarchEngine.normalizeHpoId. */
  function normalizeHpo(raw) {
    const m = /^HP[:_]?(\d{1,7})$/i.exec(str(raw).trim());
    return m ? "HP:" + m[1].padStart(7, "0") : null;
  }
  /** Resolve each id against the loaded index. resolve(id) returns {status, id, name} with status ok, alt, not_phenotype, unknown or invalid. */
  function reconcileTerms(ids, resolve) {
    const out = [], replaced = [], unknown = [], notPhenotype = [];
    for (const id of ids) {
      if (typeof id !== "string" || !RE.hpo.test(id)) { out.push(id); continue; }
      const r = resolve(id);
      if (r.status === "ok") out.push(r.id);
      else if (r.status === "alt") { replaced.push([id, r.id]); out.push(r.id); } else if (r.status === "not_phenotype") { notPhenotype.push(id); out.push(id); } else { unknown.push(id); out.push(id); }
    }
    const seen = new Set();
    return { list: out.filter((x) => (typeof x === "string" && seen.has(x) ? false : (seen.add(x), true))), replaced, unknown, notPhenotype };
  }
  /** Read pasted text for HPO ids. Free text is counted and never echoed back; ids and id-shaped tokens are named. */
  function parseHpoPaste(text, resolve, existing, other, max) {
    const res = { refused: null, added: [], replaced: [], alreadyListed: [], inOtherList: [], notPhenotype: [], unknown: [], malformed: [], ignored: 0, overCap: 0 };
    const raw = str(text);
    if (raw.length > LIMITS.paste_chars) { res.refused = "TOO_LONG"; return res; }
    if (/^\s*[[{]/.test(raw)) { res.refused = "JSON"; return res; }
    const tokens = raw.split(/[\s,;|]+/).filter(Boolean);
    if (!tokens.length) { res.refused = "EMPTY"; return res; }
    const have = new Set(existing), otherSet = new Set(other), seen = new Set();
    for (const piece of tokens) {
      const tok = piece.replace(/^[([{"']+|[)\]}"'.]+$/g, "");
      const id = normalizeHpo(tok);
      if (id === null) {
        if (/^HP[:_]?\d+$/i.test(tok) && tok.length <= 24) res.malformed.push(tok); else res.ignored += 1;
        continue;
      }
      const r = resolve(id);
      if (r.status === "not_phenotype") { if (!res.notPhenotype.includes(id)) res.notPhenotype.push(id); continue; }
      if (r.status !== "ok" && r.status !== "alt") { if (!res.unknown.includes(id)) res.unknown.push(id); continue; }
      if (have.has(r.id) || seen.has(r.id)) { if (!res.alreadyListed.includes(r.id)) res.alreadyListed.push(r.id); continue; }
      if (otherSet.has(r.id)) { if (!res.inOtherList.includes(r.id)) res.inOtherList.push(r.id); continue; }
      if (have.size + res.added.length >= max) { res.overCap += 1; continue; }
      seen.add(r.id);
      res.added.push(r.id);
      if (r.status === "alt") res.replaced.push([id, r.id]);
    }
    return res;
  }

  // ---- form state ------------------------------------------------------------------------------------------------
  function newState(opts) {
    const o = opts || {};
    return {
      case_ref: "", f1_gate: "UNKNOWN", intake_year: o.intake_year === undefined ? null : o.intake_year, label: null,
      present_phenotypes: [], absent_phenotypes: [], onset_hpo: null, assembly: null, inheritance: "unknown", sex: "unknown", variants: [],
      phenotyping: { source: "UNKNOWN", last_review_year: null },
      prior_tests_status: "UNKNOWN", prior_tests: [], prior_variants_status: "UNKNOWN", prior_variants: [],
      family: { parents_available: "UNKNOWN", affected_relatives: "UNKNOWN", parental_consanguinity: "UNKNOWN", pedigree: "UNKNOWN" },
      samples: { proband_dna: "UNKNOWN", proband_rna_or_tissue: "UNKNOWN", parent_dna: "UNKNOWN", affected_relative_dna: "UNKNOWN", resampling_possible: "UNKNOWN" },
      ancestry_status: "NOT_DECLARED",
    };
  }
  function nextId(prefix, used) {
    for (let n = 1; n <= 99; n++) { const id = prefix + pad2(n); if (!used.includes(id)) return id; }
    return null;
  }
  function newTest(id) {
    return { test_id: id, method: "UNKNOWN", analysis_scope: "UNKNOWN", gene_count: "UNKNOWN", setting: "UNKNOWN", report_year: null, result: "UNKNOWN",
      genome_build: "UNKNOWN", design: "UNKNOWN", reanalysis: "UNKNOWN", data_available: [], coverage: "UNKNOWN" };
  }
  function newPriorVariant(id, testId) {
    return { variant_id: id, test_id: testId, gene: null, hgvs_g: null, hgvs_c: null, assembly: "UNKNOWN", reported_class: "NOT_PROVIDED", zygosity: "UNKNOWN",
      origin: "UNKNOWN", reported_gene_moi: "UNKNOWN", lab_phenotype_fit: "NOT_STATED" };
  }
  /** Test ids that prior variants point to: a test in this list cannot be removed until those variants are removed or moved. */
  function variantsUsingTest(state, testId) {
    return state.prior_variants.filter((v) => v.test_id === testId).map((v) => v.variant_id);
  }
  /** Set the two list statuses from the lists: LISTED exactly when the list has rows, otherwise the person's own answer. */
  function normalizeState(state) {
    const s = clone(state);
    if (s.prior_tests.length) s.prior_tests_status = "LISTED"; else if (s.prior_tests_status === "LISTED") s.prior_tests_status = "UNKNOWN";
    if (s.prior_variants.length) s.prior_variants_status = "LISTED"; else if (s.prior_variants_status === "LISTED") s.prior_variants_status = "UNKNOWN";
    return s;
  }
  /** The two coded objects S19 reads, in the key order of the S19 example inputs. */
  function splitState(state) {
    const s = normalizeState(state);
    const spec = { schema_version: SCHEMA_VERSION, present_phenotypes: s.present_phenotypes, absent_phenotypes: s.absent_phenotypes, variants: s.variants,
      assembly: s.assembly, inheritance: s.inheritance, sex: s.sex, onset_hpo: s.onset_hpo };
    const intake = { schema_version: SCHEMA_VERSION, f1_case_ref: s.case_ref, f1_gate: s.f1_gate, intake_year: s.intake_year,
      phenotyping: { source: s.phenotyping.source, last_review_year: s.phenotyping.last_review_year },
      prior_tests_status: s.prior_tests_status, prior_tests: s.prior_tests.map(orderTest),
      prior_variants_status: s.prior_variants_status, prior_variants: s.prior_variants.map(orderVariant),
      family: { parents_available: s.family.parents_available, affected_relatives: s.family.affected_relatives,
        parental_consanguinity: s.family.parental_consanguinity, pedigree: s.family.pedigree },
      samples: { proband_dna: s.samples.proband_dna, proband_rna_or_tissue: s.samples.proband_rna_or_tissue, parent_dna: s.samples.parent_dna,
        affected_relative_dna: s.samples.affected_relative_dna, resampling_possible: s.samples.resampling_possible },
      ancestry_status: s.ancestry_status };
    return { spec, intake, label: s.label };
  }
  function orderTest(t) {
    return { test_id: t.test_id, method: t.method, analysis_scope: t.analysis_scope, gene_count: t.gene_count, setting: t.setting, report_year: t.report_year,
      result: t.result, genome_build: t.genome_build, design: t.design, reanalysis: t.reanalysis, data_available: t.data_available.slice(), coverage: t.coverage };
  }
  function orderVariant(v) {
    return { variant_id: v.variant_id, test_id: v.test_id, gene: v.gene, hgvs_g: v.hgvs_g, hgvs_c: v.hgvs_c, assembly: v.assembly, reported_class: v.reported_class,
      zygosity: v.zygosity, origin: v.origin, reported_gene_moi: v.reported_gene_moi, lab_phenotype_fit: v.lab_phenotype_fit };
  }

  // ---- live validation of the form ---------------------------------------------------------------------------------
  /** Id of the form control for a field key. The page uses the same function, so error links and controls always agree. */
  function fieldId(key) { return "f-" + String(key).replace(/[^A-Za-z0-9]+/g, "-").replace(/-+$/, ""); }

  /** Validate the form. ctx: {resolve(id) -> {status,id,name} or null when no index is loaded, geneMap: Map or null}. Returns issues in form order. */
  function validateForm(state, ctx) {
    const c = ctx || {};
    const issues = [];
    const add = (severity, key, code, message) => issues.push({ severity, key, code, message });
    const err = (key, code, message) => add("error", key, code, message);
    const warn = (key, code, message) => add("warning", key, code, message);

    const ref = checkCaseRef(state.case_ref);
    if (!ref.ok) err("case_ref", ref.code, ref.message);
    const iy = state.intake_year;
    if (!inYears(iy, YEARS.intake_min)) err("intake_year", "YEAR", MSG.year_required(YEARS.intake_min, YEARS.max));

    // phenotype lists
    const listChecks = [["present", state.present_phenotypes, LIMITS.present, "present"], ["absent", state.absent_phenotypes, LIMITS.absent, "absent"]];
    for (const [key, list, max, word] of listChecks) {
      if (list.length > max) err(key, "TOO_MANY", "At most " + max + " " + word + " terms. Remove " + (list.length - max) + ".");
      const seen = new Set();
      let malformed = 0, unknown = [], notPheno = [], alt = [];
      for (const id of list) {
        if (typeof id !== "string" || !RE.hpo.test(id)) { malformed += 1; continue; }
        if (seen.has(id)) { err(key, "DUPLICATE", id + " is listed twice."); continue; }
        seen.add(id);
        if (c.resolve) {
          const r = c.resolve(id);
          if (r.status === "unknown" || r.status === "invalid") unknown.push(id);
          else if (r.status === "not_phenotype") notPheno.push(id);
          else if (r.status === "alt") alt.push(id);
        }
        if (id === ROOT_PHENOTYPE) warn(key, "ROOT_TERM", "HP:0000118 is the top of the phenotype tree and says almost nothing. Add a more specific term.");
      }
      if (malformed) err(key, "FORMAT", malformed + " term(s) are not HPO ids of the form HP:0001250.");
      if (unknown.length) err(key, "UNKNOWN_TERM", unknown.join(", ") + (unknown.length === 1 ? " is" : " are") + " not in this HPO release.");
      if (notPheno.length) err(key, "NOT_PHENOTYPE", notPheno.join(", ") + (notPheno.length === 1 ? " is" : " are") + " not a phenotype term (for example an onset, inheritance or modifier term).");
      if (alt.length) {
        warn(key, "ALT_ID", alt.join(", ") + (alt.length === 1 ? " is an alternative id. The page replaces it" : " are alternative ids. The page replaces them") + " with the current id when it can.");
      }
    }
    const absentSet = new Set(state.absent_phenotypes);
    const both = Array.from(new Set(state.present_phenotypes.filter((id) => absentSet.has(id))));
    if (both.length) err("absent", "BOTH_LISTS", both.join(", ") + (both.length === 1 ? " is" : " are") + " in both the present and the absent list.");
    if (!c.resolve && (state.present_phenotypes.length || state.absent_phenotypes.length)) {
      warn("present", "UNCHECKED_TERMS", "The HPO index is not loaded, so terms were checked for format only.");
    }
    // onset
    if (state.onset_hpo !== null) {
      if (typeof state.onset_hpo !== "string" || !RE.hpo.test(state.onset_hpo)) err("onset_hpo", "FORMAT", "The onset term is not an HPO id.");
      else if (!ONSET_CLASSES.some((x) => x[0] === state.onset_hpo)) warn("onset_hpo", "ONSET_NOT_LISTED", "This onset term is not one of the onset classes this page offers. It is kept as loaded.");
    }
    // case variants
    if (state.variants.length > LIMITS.variants) err("variants", "TOO_MANY", "At most " + LIMITS.variants + " variants. Remove " + (state.variants.length - LIMITS.variants) + ".");
    const vseen = new Set();
    for (const v of state.variants) {
      if (typeof v !== "string" || !RE.hgvs_g.test(v)) err("variants", "FORMAT", "One variant is not a genomic change such as chr1:g.100000001A>G.");
      else if (vseen.has(v)) err("variants", "DUPLICATE", "A variant is listed twice.");
      else vseen.add(v);
    }
    // phenotyping source and review year
    const ry = state.phenotyping.last_review_year;
    if (ry !== null && !inYears(ry)) err("review_year", "YEAR", MSG.year(YEARS.min, YEARS.max));
    else if (ry !== null && inYears(iy, YEARS.intake_min) && ry > iy) warn("review_year", "FUTURE", "This year is after the intake year.");

    // earlier tests
    if (state.prior_tests.length > LIMITS.tests) err("tests", "TOO_MANY", "At most " + LIMITS.tests + " earlier tests.");
    const ids = [];
    for (const t of state.prior_tests) {
      const tid = RE.test_id.test(t.test_id) ? t.test_id : "T??";
      if (ids.includes(t.test_id)) err("tests", "DUPLICATE_ID", "Two tests have the same id.");
      ids.push(t.test_id);
      if (t.report_year !== null && !inYears(t.report_year)) err("t:" + tid + ":report_year", "YEAR", MSG.year(YEARS.min, YEARS.max));
      else if (t.report_year !== null && inYears(iy, YEARS.intake_min) && t.report_year > iy) warn("t:" + tid + ":report_year", "FUTURE", "This year is after the intake year.");
      if (new Set(t.data_available).size !== t.data_available.length) err("t:" + tid + ":data_available", "DUPLICATE", "A kind of data is listed twice.");
      if (t.data_available.length > LIMITS.data_kinds) err("t:" + tid + ":data_available", "TOO_MANY", "At most " + LIMITS.data_kinds + " kinds of data.");
    }
    // earlier variants
    if (state.prior_variants.length > LIMITS.prior_variants) err("prior_variants", "TOO_MANY", "At most " + LIMITS.prior_variants + " earlier variants.");
    const vids = [];
    for (const v of state.prior_variants) {
      const vid = RE.variant_id.test(v.variant_id) ? v.variant_id : "V??";
      const k = (f) => "pv:" + vid + ":" + f;
      if (vids.includes(v.variant_id)) err("prior_variants", "DUPLICATE_ID", "Two variants have the same id.");
      vids.push(v.variant_id);
      if (!ids.includes(v.test_id)) err(k("test_id"), "TEST_MISSING", "Choose the test that reported this variant.");
      if (v.gene === null && v.hgvs_g === null && v.hgvs_c === null) err(k("gene"), "NEEDS_ONE", "Enter at least one of gene, genomic change or coding change.");
      if (v.gene !== null) {
        const g = checkGene(v.gene, c.geneMap || null);
        if (g) add(g.severity, k("gene"), "GENE_" + g.code, g.message);
      }
      if (v.hgvs_g !== null && !RE.hgvs_g.test(v.hgvs_g)) err(k("hgvs_g"), "FORMAT", MSG.hgvs_g);
      if (v.hgvs_c !== null && !RE.hgvs_c.test(v.hgvs_c)) err(k("hgvs_c"), "FORMAT", MSG.hgvs_c);
    }
    return { errors: issues.filter((i) => i.severity === "error"), warnings: issues.filter((i) => i.severity === "warning"), issues };
  }

  // ---- triage: the S19 rule set -----------------------------------------------------------------------------------
  function withDefaults(rawSpec, rawIntake) {
    const spec = isObj(rawSpec) ? Object.assign({ schema_version: SCHEMA_VERSION, present_phenotypes: [], absent_phenotypes: [], variants: [], assembly: null,
      inheritance: "unknown", sex: "unknown", onset_hpo: null }, rawSpec) : rawSpec;
    const intake = isObj(rawIntake) ? Object.assign({ schema_version: SCHEMA_VERSION, prior_tests: [], prior_variants: [] }, rawIntake) : rawIntake;
    return [spec, intake];
  }
  function evaluate(spec, intake) {
    const items = [];
    const tests = new Map(intake.prior_tests.map((t) => [t.test_id, t]));
    const add = (rule, status, subject, code, sev) => {
      const r = RULES[rule];
      items.push({ rule, code: code || r[0], status, severity: sev || r[1], subject: subject === undefined ? null : subject, consumers: r[2].slice() });
    };
    const nPresent = spec.present_phenotypes.length, hasVariants = spec.variants.length > 0;
    add("R01", intake.f1_gate === "OPEN" ? "PRESENT" : "MISSING");
    add("R02", nPresent === 0 && !hasVariants ? "MISSING" : "PRESENT");
    add("R03", nPresent === 0 && hasVariants ? "MISSING" : "PRESENT");
    add("R04", nPresent > 0 && nPresent < CONFIG.min_present_terms ? "MISSING" : "PRESENT");
    add("R05", spec.onset_hpo === null ? "MISSING" : "PRESENT");
    const ry = intake.phenotyping.last_review_year;
    const reviewAge = ry === null ? null : intake.intake_year - ry;
    if (ry === null) add("R06", "MISSING", null, "PHENOTYPE_REVIEW_YEAR_UNKNOWN");
    else if (reviewAge >= CONFIG.review_stale_after_years) add("R06", "MISSING", null, "PHENOTYPE_REVIEW_OLD");
    else add("R06", "PRESENT");
    add("R07", intake.prior_tests_status === "UNKNOWN" ? "MISSING" : "PRESENT");
    const ledger = [];
    for (const t of intake.prior_tests) {
      add("R08", t.report_year === null ? "MISSING" : "PRESENT", t.test_id);
      add("R09", NEEDS_BUILD.has(t.method) ? (t.genome_build === "UNKNOWN" ? "MISSING" : "PRESENT") : "NOT_APPLICABLE", t.test_id);
      if (SEQ.has(t.method) && ["NEGATIVE", "VUS_ONLY", "PARTIAL_FINDING"].includes(t.result)) add("R10", ["NONE", "UNKNOWN"].includes(t.coverage) ? "MISSING" : "PRESENT", t.test_id);
      else add("R10", "NOT_APPLICABLE", t.test_id);
      const hasRaw = t.data_available.some((d) => RAW.has(d));
      add("R11", ESGS.has(t.method) ? (hasRaw ? "PRESENT" : "MISSING") : "NOT_APPLICABLE", t.test_id);
      const held = hasRaw || t.data_available.includes("REPORT_ON_FILE");
      add("R20", held ? "PRESENT" : "ATTESTED_UNVERIFIED", t.test_id);
      const diff = t.report_year === null ? null : intake.intake_year - t.report_year;
      const ec = diff === null ? "UNKNOWN" : diff <= 0 ? "SAME_YEAR" : diff === 1 ? "POSSIBLY_GT_1Y" : "GT_1Y";
      const rerun = [];
      if (ec === "GT_1Y") rerun.push({ reason: "ELAPSED_OVER_1Y", restart_stage: "S03" });
      else if (ec === "POSSIBLY_GT_1Y") rerun.push({ reason: "ELAPSED_POSSIBLY_OVER_1Y", restart_stage: "S03" });
      if (ry !== null && t.report_year !== null && ry > t.report_year) rerun.push({ reason: "PHENOTYPE_UPDATED_SINCE_TEST", restart_stage: "S01" });
      if (t.result === "VUS_ONLY" || t.result === "PARTIAL_FINDING") rerun.push({ reason: "VARIANTS_REPORTED", restart_stage: "S04" });
      ledger.push({ test_id: t.test_id, method: t.method, analysis_scope: t.analysis_scope, result: t.result, report_year: t.report_year, years_elapsed: diff,
        elapsed_class: ec, strong_negative: ESGS.has(t.method) && t.analysis_scope === "EXOME_OR_GENOME_WIDE" && t.result === "NEGATIVE",
        basis: held ? "REPORT_OR_RAW_DATA_HELD" : "SELF_REPORTED", rerun });
    }
    if (intake.prior_variants_status === "UNKNOWN") add("R12", "MISSING");
    else {
      const need = intake.prior_tests.filter((t) => t.result === "VUS_ONLY" || t.result === "PARTIAL_FINDING").map((t) => t.test_id);
      const listed = new Set(intake.prior_variants.map((v) => v.test_id));
      const gaps = need.filter((id) => !listed.has(id));
      if (gaps.length) gaps.forEach((id) => add("R12", "MISSING", id)); else add("R12", "PRESENT");
    }
    const pvRows = [];
    for (const v of intake.prior_variants) {
      const t = tests.get(v.test_id);
      if (v.hgvs_g && v.assembly === "UNKNOWN") add("R13", "MISSING", v.variant_id, "PRIOR_VARIANT_ASSEMBLY_UNKNOWN", "LIMITING");
      else if (v.origin === "UNKNOWN" || v.zygosity === "UNKNOWN") add("R13", "MISSING", v.variant_id);
      else add("R13", "PRESENT", v.variant_id);
      const flags = [];
      if (t.report_year !== null && t.report_year <= CONFIG.pre_acmg_year) flags.push("REPORTED_AT_OR_BEFORE_ACMG_2015");
      const sameGene = intake.prior_variants.filter((w) => w.test_id === v.test_id && w.gene === v.gene && Boolean(v.gene));
      if (v.zygosity === "HET" && v.reported_gene_moi === "AR" && v.gene && sameGene.length === 1) flags.push("SINGLE_HET_IN_RECESSIVE_GENE");
      if (v.lab_phenotype_fit === "MISFIT") flags.push("LAB_PHENOTYPE_MISFIT");
      let priority = "MEDIUM";
      if (v.reported_class === "BENIGN" || v.reported_class === "LIKELY_BENIGN") priority = "LOW";
      else if (["UNCERTAIN_SIGNIFICANCE", "LIKELY_PATHOGENIC", "PATHOGENIC"].includes(v.reported_class) && flags.length) priority = "HIGH";
      pvRows.push({ variant_id: v.variant_id, test_id: v.test_id, gene: v.gene, reported_class: v.reported_class, flags, priority });
    }
    const f = intake.family, s = intake.samples;
    add("R14", f.parents_available === "UNKNOWN" ? "MISSING" : "PRESENT");
    add("R15", f.affected_relatives === "UNKNOWN" || f.parental_consanguinity === "UNKNOWN" ? "MISSING" : "PRESENT");
    if (["ONE", "TWO_OR_MORE"].includes(f.affected_relatives) || ["BOTH", "MOTHER_ONLY", "FATHER_ONLY"].includes(f.parents_available)) {
      add("R16", f.pedigree === "STRUCTURED_AVAILABLE" ? "PRESENT" : "MISSING");
    } else add("R16", "NOT_APPLICABLE");
    add("R17", Object.values(s).includes("UNKNOWN") ? "MISSING" : "PRESENT");
    add("R18", intake.ancestry_status === "NOT_DECLARED" ? "MISSING" : "PRESENT");
    add("R19", hasVariants ? (spec.assembly === null ? "MISSING" : "PRESENT") : "NOT_APPLICABLE");

    const missing = items.filter((i) => i.status === "MISSING");
    const blocking = missing.filter((i) => i.severity === "BLOCKING");
    const verdict = blocking.length ? "HOLD" : missing.some((i) => i.severity === "LIMITING") ? "READY_WITH_LIMITS" : "READY";
    let abstention = null;
    if (blocking.length) {
      const code = blocking[0].rule === "R01" ? "HOLD_F1_GATE" : "HOLD_NOTHING_TO_ANALYSE";
      abstention = { code, message: MESSAGES[code], fields: [] };
    }
    const prio = { BLOCKING: "HIGH", LIMITING: "MEDIUM", ADVISORY: "LOW" };
    const rank = { HIGH: 0, MEDIUM: 1, LOW: 2 };
    const seen = new Set(), requests = [];
    for (const i of items) {
      if (i.status !== "MISSING" && i.status !== "ATTESTED_UNVERIFIED") continue;
      const item_code = RULES[i.rule][3] + (i.subject ? ":" + i.subject : "");
      if (seen.has(item_code)) continue;
      seen.add(item_code);
      requests.push({ kind: "intake_item", source: "S19", item_code, rule: i.rule, priority: prio[i.severity], effect: RULES[i.rule][4], gain: null });
    }
    requests.sort((a, b) => (rank[a.priority] - rank[b.priority]) || (a.item_code < b.item_code ? -1 : a.item_code > b.item_code ? 1 : 0));
    return { schema_version: SCHEMA_VERSION, ruleset_version: RULESET_VERSION, case_ref: intake.f1_case_ref, verdict, abstention, calibration: "NOT_CALIBRATED_V0",
      checklist: items, ledger, prior_variants: pvRows, requests };
  }
  /** Validate, then evaluate, as S19 does. A schema failure gives HOLD_SCHEMA with field paths only. The S19 hashes and stage feeds are not computed here. */
  function triage(rawSpec, rawIntake) {
    const [spec, intake] = withDefaults(rawSpec, rawIntake);
    const paths = schemaPaths(spec, intake);
    if (paths.length) {
      return { schema_version: SCHEMA_VERSION, ruleset_version: RULESET_VERSION, case_ref: "UNPARSED", verdict: "HOLD",
        abstention: { code: "HOLD_SCHEMA", message: MESSAGES.HOLD_SCHEMA, fields: paths }, calibration: "NOT_CALIBRATED_V0",
        checklist: [], ledger: [], prior_variants: [], requests: [] };
    }
    return evaluate(spec, intake);
  }
  /** Triage for the live panel. The case reference does not change any rule, so a missing or refused reference is replaced by a placeholder
   * and the problem is shown beside the field instead of hiding the whole panel. case_ref is null in that case. */
  function triageState(state) {
    const { spec, intake } = splitState(state);
    const refOk = checkCaseRef(intake.f1_case_ref).ok;
    if (!refOk) intake.f1_case_ref = "PREVIEW-REFERENCE";
    const out = triage(spec, intake);
    if (!refOk && out.case_ref !== "UNPARSED") out.case_ref = null;
    return out;
  }

  // ---- plain-language text for the triage panel (page copy for owner review; the S19 effect text stays in each request) -----
  const RULE_TEXT = {
    R01: { label: "Data-use record (F1) is open", why: "Nothing is analysed until the data-use record is open.", target: "f1_gate" },
    R02: { label: "At least one phenotype term or variant", why: "With no phenotype terms and no variants there is nothing to analyse.", target: "present" },
    R03: { label: "Phenotype terms", why: "Without phenotype terms, ranking by phenotype cannot run.", target: "present" },
    R04: { label: "At least " + CONFIG.min_present_terms + " phenotype terms", why: "With fewer than " + CONFIG.min_present_terms + " terms, ranking by phenotype is weakly constrained.", target: "present" },
    R05: { label: "Age of onset", why: "Without onset, filters and priors that use onset are skipped.", target: "onset_hpo" },
    R06: { label: "Recent phenotype review", why: "Without a recent review date, re-phenotyping is not suggested.", target: "review_year" },
    R07: { label: "Whether earlier genetic tests were done", why: "Without this, earlier negative results cannot be read and tests may be repeated.", target: "prior_tests_status" },
    R08: { label: "Report year", why: "Without the year, the time since the test cannot be worked out, so a rerun cannot be suggested.", target: "report_year" },
    R09: { label: "Genome build", why: "Without the build, the coordinates of reported findings are ambiguous.", target: "genome_build" },
    R10: { label: "Coverage information", why: "Without coverage information, a negative result cannot be read as ruling a gene out.", target: "coverage" },
    R11: { label: "Raw data held", why: "Without raw data, only a reanalysis of the report is possible.", target: "data_available" },
    R12: { label: "Variants reported by earlier tests", why: "Without the reported variants, uncertain variants cannot be looked at again.", target: "prior_variants_status" },
    R13: { label: "Origin and zygosity", why: "Without origin and zygosity, the variant cannot be used in inheritance filtering.", target: "origin" },
    R14: { label: "Which parents are available", why: "Without this, de novo and segregation checks are skipped.", target: "parents_available" },
    R15: { label: "Family history and relatedness of the parents", why: "Without this, the inheritance prior stays uninformative.", target: "affected_relatives" },
    R16: { label: "Structured pedigree", why: "Without a structured pedigree, segregation analysis is not available.", target: "pedigree" },
    R17: { label: "Which samples are available", why: "Without this, follow-up assays cannot be judged feasible.", target: "proband_dna" },
    R18: { label: "Ancestry status", why: "Without a declared status, the analysis uses its undeclared-ancestry path.", target: "ancestry_status" },
    R19: { label: "Genome build for the case variants", why: "Without the build, the variants cannot be placed on the genome.", target: "assembly" },
    R20: { label: "Report or raw data on file", why: "The result is as reported by you and is not verified.", target: "data_available" },
  };
  const CODE_TEXT = {
    PHENOTYPE_REVIEW_YEAR_UNKNOWN: { label: "Year of the last phenotype review", why: "Without a review date, re-phenotyping is not suggested." },
    PHENOTYPE_REVIEW_OLD: { label: "Phenotype list is a year or more old at intake", why: "An old review may miss newer findings, so re-phenotyping is not triggered." },
    PRIOR_VARIANT_ASSEMBLY_UNKNOWN: { label: "Genome build", why: "Without the build, the genomic position of the earlier variant is ambiguous." },
  };
  const STATUS_TEXT = { PRESENT: "Present", MISSING: "Missing", NOT_APPLICABLE: "Not applicable", ATTESTED_UNVERIFIED: "Self-reported, not verified" };
  const SEVERITY_TEXT = { BLOCKING: "Blocking", LIMITING: "Limiting", ADVISORY: "Advisory" };
  const VERDICT_TEXT = { READY: "Ready", READY_WITH_LIMITS: "Ready with limits", HOLD: "Hold" };
  const VERDICT_NOTE = {
    READY: "Nothing blocking or limiting is missing. Ready means complete, not correct.",
    READY_WITH_LIMITS: "Analysis can start, with the limits listed below. Ready means complete, not correct.",
    HOLD: "Analysis cannot start yet.",
  };
  const FLAG_TEXT = { REPORTED_AT_OR_BEFORE_ACMG_2015: "Reported in 2015 or earlier", SINGLE_HET_IN_RECESSIVE_GENE: "One heterozygous variant in a recessive gene",
    LAB_PHENOTYPE_MISFIT: "The laboratory said it does not fit the phenotype" };
  const RERUN_TEXT = { ELAPSED_OVER_1Y: "More than one year since the report", ELAPSED_POSSIBLY_OVER_1Y: "Possibly more than one year since the report",
    PHENOTYPE_UPDATED_SINCE_TEST: "Phenotype updated since the test", VARIANTS_REPORTED: "Variants were reported" };
  const ELAPSED_TEXT = { SAME_YEAR: "Same year", POSSIBLY_GT_1Y: "Possibly over a year", GT_1Y: "Over a year", UNKNOWN: "Not known" };
  const FIELD_LABELS = {
    f1_case_ref: "Case reference", f1_gate: "Data-use record status", intake_year: "Intake year", phenotyping: "Phenotype source", source: "Phenotype source",
    last_review_year: "Year of last phenotype review", prior_tests_status: "Earlier tests: status", prior_tests: "Earlier tests",
    prior_variants_status: "Earlier variants: status", prior_variants: "Earlier variants", ancestry_status: "Ancestry status",
    present_phenotypes: "Present phenotypes", absent_phenotypes: "Absent phenotypes", variants: "Variants of this case", assembly: "Genome build",
    inheritance: "Inheritance pattern", sex: "Sex", onset_hpo: "Age of onset", schema_version: "Schema version", family: "Family", samples: "Samples",
    method: "Method", analysis_scope: "What was analysed", gene_count: "Number of genes", setting: "Setting", report_year: "Report year", result: "Result",
    genome_build: "Genome build", design: "Family design", reanalysis: "Reanalysis", data_available: "Data held", coverage: "Coverage information",
    test_id: "Test", variant_id: "Variant id", gene: "Gene", hgvs_g: "Genomic change", hgvs_c: "Coding change", reported_class: "Reported class",
    zygosity: "Zygosity", origin: "Origin", reported_gene_moi: "Inheritance pattern of the gene", lab_phenotype_fit: "Laboratory view of the fit",
    parents_available: "Parents available", affected_relatives: "Affected relatives", parental_consanguinity: "Parents related by blood", pedigree: "Pedigree",
    proband_dna: "DNA from the person", proband_rna_or_tissue: "RNA or tissue from the person", parent_dna: "DNA from a parent",
    affected_relative_dna: "DNA from an affected relative", resampling_possible: "A new sample can be taken",
    // the fields of the file around the case (not of the S19 contract): named so that a file of the wrong kind says what is wrong with it
    file_type: "File type", file_version: "File version", research_use_only: "Research-use-only statement", _label: "Label", provenance: "File details",
    tool: "Tool name", hpo_ontology_version: "HPO release", hpo_annotation_version: "HPO annotation release", case_spec: "Case specification",
    case_intake: "Case intake record",
  };
  const safeId = (id) => (typeof id === "string" && /^[TV]\d{2}$/.test(id) ? id : null);
  /** Human label for a HOLD_SCHEMA field path. Only fixed labels and well-formed ids are returned, never a value from the file. */
  function describePath(path, intake) {
    if (path === "<model>") return "The lists and their statuses do not agree";
    if (path === "<invalid_key>") return "An unexpected field";
    const parts = path.split(".");
    const label = (k) => (hasOwn(FIELD_LABELS, k) ? FIELD_LABELS[k] : "An unexpected field");
    if ((parts[0] === "prior_tests" || parts[0] === "prior_variants") && /^\d+$/.test(parts[1] || "")) {
      const list = isObj(intake) && Array.isArray(intake[parts[0]]) ? intake[parts[0]] : [];
      const rec = list[Number(parts[1])];
      const id = isObj(rec) ? safeId(parts[0] === "prior_tests" ? rec.test_id : rec.variant_id) : null;
      const who = (parts[0] === "prior_tests" ? "Test " : "Earlier variant ") + (id || "number " + (Number(parts[1]) + 1));
      return who + (parts[2] ? ": " + label(parts[2]) : "");
    }
    if (/^\d+$/.test(parts[1] || "")) return label(parts[0]) + ", item " + (Number(parts[1]) + 1);
    return parts.length > 1 && parts[0] !== "phenotyping" ? label(parts[0]) + ": " + label(parts[parts.length - 1]) : label(parts[parts.length - 1]);
  }
  /** Plain label, reason and form target for one checklist item. */
  function itemText(item) {
    const base = RULE_TEXT[item.rule];
    const over = CODE_TEXT[item.code] || {};
    const subject = item.subject;
    let label = over.label || base.label, target = base.target;
    if (item.rule === "R12" && subject) {
      label = "Variants reported by test " + subject;
      target = "add_prior_variant";
    } else if (subject && /^T\d{2}$/.test(subject)) {
      label += " for test " + subject;
      target = "t:" + subject + ":" + base.target;
    } else if (subject && /^V\d{2}$/.test(subject)) {
      label += " for earlier variant " + subject;
      target = "pv:" + subject + ":" + (item.code === "PRIOR_VARIANT_ASSEMBLY_UNKNOWN" ? "assembly" : "origin");
    }
    return { label, why: over.why || base.why, target };
  }
  /** Group a triage result for display: missing items by severity (self-reported results count as advisory), present items, not applicable count. */
  function summarize(result) {
    const out = { verdict: result.verdict, abstention: result.abstention, missing: { BLOCKING: [], LIMITING: [], ADVISORY: [] }, present: [], notApplicable: 0,
      counts: { BLOCKING: 0, LIMITING: 0, ADVISORY: 0, present: 0, checked: result.checklist.length } };
    for (const item of result.checklist) {
      const text = itemText(item);
      const row = { rule: item.rule, code: item.code, status: item.status, severity: item.severity, subject: item.subject, label: text.label, why: text.why, target: text.target };
      if (item.status === "MISSING" || item.status === "ATTESTED_UNVERIFIED") {
        const req = result.requests.find((r) => r.rule === item.rule && r.item_code === RULES[item.rule][3] + (item.subject ? ":" + item.subject : ""));
        row.request = req ? req.item_code : null;
        out.missing[item.severity].push(row);
        out.counts[item.severity] += 1;
      } else if (item.status === "PRESENT") { out.present.push(row); out.counts.present += 1; } else out.notApplicable += 1;
    }
    return out;
  }

  // ---- the case file ---------------------------------------------------------------------------------------------------
  const TOP_KEYS = ["_label", "file_type", "file_version", "research_use_only", "provenance", "case_spec", "case_intake"];
  const PROVENANCE_RE = /^[A-Za-z0-9._ -]{1,60}$/;
  const LABEL_RE = /^SYNTHETIC - [A-Za-z0-9 .,()-]{0,80}$/;
  /** The file the page downloads: an envelope around the S19 case_spec and case_intake objects. opts: {hpo_ontology_version, hpo_annotation_version}. */
  function buildFile(state, opts) {
    const o = opts || {};
    const { spec, intake, label } = splitState(state);
    const provenance = { tool: TOOL };
    if (o.hpo_ontology_version) provenance.hpo_ontology_version = String(o.hpo_ontology_version);
    if (o.hpo_annotation_version) provenance.hpo_annotation_version = String(o.hpo_annotation_version);
    const file = {};
    if (label) file._label = label;
    Object.assign(file, { file_type: FILE_TYPE, file_version: FILE_VERSION, research_use_only: RESEARCH_USE_ONLY, provenance, case_spec: spec, case_intake: intake });
    return file;
  }
  function serializeFile(file) { return JSON.stringify(file, null, 2) + "\n"; }
  /** Check an envelope. Returns [] when it is valid, else field paths (never values). Cross-field rules are those of the S19 contract. */
  function fileProblems(file) {
    if (!isObj(file)) return ["<model>"];
    const paths = [];
    for (const k of Object.keys(file)) if (!TOP_KEYS.includes(k)) paths.push(safePath(k));
    if (hasOwn(file, "file_type") && file.file_type !== FILE_TYPE) paths.push("file_type");
    if (hasOwn(file, "file_version") && file.file_version !== FILE_VERSION) paths.push("file_version");
    if (hasOwn(file, "research_use_only") && !(typeof file.research_use_only === "string" && file.research_use_only.length <= 300)) paths.push("research_use_only");
    if (hasOwn(file, "_label") && !(typeof file._label === "string" && LABEL_RE.test(file._label))) paths.push("_label");
    if (hasOwn(file, "provenance")) {
      const p = file.provenance;
      if (!isObj(p)) paths.push("provenance");
      else {
        for (const k of Object.keys(p)) {
          if (!["tool", "hpo_ontology_version", "hpo_annotation_version"].includes(k)) paths.push(safePath("provenance." + k));
          else if (!(typeof p[k] === "string" && PROVENANCE_RE.test(p[k]))) paths.push("provenance." + k);
        }
      }
    }
    if (!hasOwn(file, "case_spec")) paths.push("case_spec");
    if (!hasOwn(file, "case_intake")) paths.push("case_intake");
    if (hasOwn(file, "case_spec") && hasOwn(file, "case_intake")) {
      for (const p of schemaPaths(file.case_spec, file.case_intake, { all: true })) paths.push(p);
    }
    return Array.from(new Set(paths)).sort().slice(0, 20);
  }
  /** Read a case file from text. Returns {ok, file, state} or {ok:false, code, paths}. Nothing from the text is echoed in a message. */
  function parseFile(text) {
    if (typeof text !== "string") return { ok: false, code: "NOT_TEXT", paths: [] };
    if (text.length > LIMITS.file_chars) return { ok: false, code: "TOO_LARGE", paths: [] };
    let doc;
    try { doc = JSON.parse(text); } catch (e) { return { ok: false, code: "NOT_JSON", paths: [] }; }
    if (!isObj(doc)) return { ok: false, code: "NOT_AN_OBJECT", paths: [] };
    if (!hasOwn(doc, "case_spec") && !hasOwn(doc, "case_intake") && !hasOwn(doc, "file_type")) return { ok: false, code: "NOT_A_CASE_FILE", paths: [] };
    const paths = fileProblems(doc);
    if (paths.length) return { ok: false, code: "SCHEMA", paths };
    return { ok: true, file: doc, state: stateFromFile(doc) };
  }
  /** State from a valid file. Attestations are never part of a file, so none can be loaded. */
  function stateFromFile(file) {
    const sp = file.case_spec, it = file.case_intake, d = newState({ intake_year: it.intake_year });
    return Object.assign(d, {
      case_ref: it.f1_case_ref, f1_gate: it.f1_gate, label: typeof file._label === "string" ? file._label : null,
      present_phenotypes: (sp.present_phenotypes || []).slice(), absent_phenotypes: (sp.absent_phenotypes || []).slice(), variants: (sp.variants || []).slice(),
      onset_hpo: sp.onset_hpo === undefined ? null : sp.onset_hpo, assembly: sp.assembly === undefined ? null : sp.assembly,
      inheritance: sp.inheritance || "unknown", sex: sp.sex || "unknown",
      phenotyping: clone(it.phenotyping), prior_tests_status: it.prior_tests_status, prior_tests: clone(it.prior_tests || []),
      prior_variants_status: it.prior_variants_status, prior_variants: clone(it.prior_variants || []),
      family: clone(it.family), samples: clone(it.samples), ancestry_status: it.ancestry_status,
    });
  }

  // ---- synthetic examples (S19 example inputs; every value is invented) --------------------------------------------------
  const SYNTHETIC_LABEL = "SYNTHETIC - not real patient data";
  function exampleBase() {
    const s = newState({ intake_year: 2026 });
    return Object.assign(s, {
      case_ref: "SYNTH-BASE-0001", f1_gate: "OPEN", label: SYNTHETIC_LABEL,
      present_phenotypes: ["HP:0001250", "HP:0001263", "HP:0001252", "HP:0000252", "HP:0001249"], absent_phenotypes: ["HP:0001627", "HP:0000365"],
      variants: ["chr1:g.100000001A>G"], assembly: "GRCh38", sex: "F", onset_hpo: "HP:0003593",
      phenotyping: { source: "CLINICIAN_CODED", last_review_year: 2026 },
      prior_tests: [
        Object.assign(newTest("T01"), { method: "EXOME", analysis_scope: "EXOME_OR_GENOME_WIDE", gene_count: "NOT_APPLICABLE", setting: "CLINICAL", report_year: 2024,
          result: "NEGATIVE", genome_build: "GRCh38", design: "TRIO", reanalysis: "NONE_SINCE_REPORT", data_available: ["REPORT_ON_FILE", "VCF", "CRAM_OR_BAM", "COVERAGE_TABLE"],
          coverage: "PER_GENE_TABLE" }),
        Object.assign(newTest("T02"), { method: "CMA", analysis_scope: "NOT_APPLICABLE", gene_count: "NOT_APPLICABLE", setting: "CLINICAL", report_year: 2022,
          result: "NEGATIVE", genome_build: "GRCh37", design: "PROBAND_ONLY", reanalysis: "NONE_SINCE_REPORT", data_available: ["REPORT_ON_FILE"], coverage: "NONE" }),
      ],
      prior_tests_status: "LISTED", prior_variants_status: "NONE_REPORTED",
      family: { parents_available: "BOTH", affected_relatives: "NONE", parental_consanguinity: "NO", pedigree: "STRUCTURED_AVAILABLE" },
      samples: { proband_dna: "YES", proband_rna_or_tissue: "NO", parent_dna: "YES", affected_relative_dna: "NO", resampling_possible: "YES" },
      ancestry_status: "DECLARED_SELF",
    });
  }
  function exampleIncomplete() {
    const s = exampleBase();
    return Object.assign(s, {
      case_ref: "SYNTH-INCOMPLETE-0002", variants: [], assembly: null, sex: "M", phenotyping: { source: "CLINICIAN_CODED", last_review_year: 2024 },
      prior_tests: [
        Object.assign(newTest("T01"), { method: "TARGETED_PANEL", analysis_scope: "GENE_PANEL", gene_count: "100_TO_999", setting: "CLINICAL", report_year: 2014,
          result: "VUS_ONLY", genome_build: "GRCh37", design: "PROBAND_ONLY", reanalysis: "NONE_SINCE_REPORT", data_available: ["REPORT_ON_FILE"], coverage: "REPORT_STATEMENT" }),
        Object.assign(newTest("T02"), { method: "EXOME", analysis_scope: "EXOME_OR_GENOME_WIDE", gene_count: "NOT_APPLICABLE", setting: "CLINICAL", report_year: 2019,
          result: "NEGATIVE", genome_build: "UNKNOWN", design: "PROBAND_ONLY", reanalysis: "NONE_SINCE_REPORT", data_available: [], coverage: "UNKNOWN" }),
      ],
      prior_variants_status: "LISTED",
      prior_variants: [Object.assign(newPriorVariant("V01", "T01"), { gene: "AMT", hgvs_c: "NM_000481.4:c.1234A>T", reported_class: "UNCERTAIN_SIGNIFICANCE", zygosity: "HET",
        reported_gene_moi: "AR", lab_phenotype_fit: "PARTIAL_FIT" })],
      family: { parents_available: "UNKNOWN", affected_relatives: "NONE", parental_consanguinity: "UNKNOWN", pedigree: "NONE" },
      samples: { proband_dna: "YES", proband_rna_or_tissue: "UNKNOWN", parent_dna: "UNKNOWN", affected_relative_dna: "UNKNOWN", resampling_possible: "UNKNOWN" },
      ancestry_status: "NOT_DECLARED",
    });
  }
  function exampleHold() {
    return Object.assign(exampleBase(), { case_ref: "SYNTH-HOLD-0003", f1_gate: "UNKNOWN" });
  }
  const EXAMPLES = Object.freeze({
    complete: Object.freeze({ title: "Complete example", state: exampleBase }),
    incomplete: Object.freeze({ title: "Incomplete example", state: exampleIncomplete }),
    hold: Object.freeze({ title: "Held example (data-use record not known)", state: exampleHold }),
  });

  return {
    SCHEMA_VERSION, RULESET_VERSION, CONFIG, FILE_TYPE, FILE_VERSION, TOOL, RESEARCH_USE_ONLY, LIMITS, YEARS, ENUMS, VALUES, ONSET_CLASSES, ROOT_PHENOTYPE, PATTERNS,
    RULES, MESSAGES, MSG, RULE_TEXT, CODE_TEXT, STATUS_TEXT, SEVERITY_TEXT, VERDICT_TEXT, VERDICT_NOTE, FLAG_TEXT, RERUN_TEXT, ELAPSED_TEXT, FIELD_LABELS, EXAMPLES, SYNTHETIC_LABEL,
    enumLabel, schemaPaths, safePath, checkCaseRef, makeCaseRef, checkGene, normalizeHpo, reconcileTerms, parseHpoPaste,
    newState, nextId, newTest, newPriorVariant, variantsUsingTest, normalizeState, splitState, fieldId, validateForm,
    triage, triageState, describePath, itemText, summarize, buildFile, serializeFile, fileProblems, parseFile, stateFromFile,
  };
});
