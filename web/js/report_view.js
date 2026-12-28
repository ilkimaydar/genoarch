/* Genoarch research findings report viewer, release R1 preview (IMP36).
 *
 * Research use only. This page shows one research findings report (S17 section 2) and decides nothing. It makes no network request, writes nothing to storage,
 * cookies, the address or history, and prints nothing to the console: a test reads this file to prove it. Every string that comes from a report is put on the
 * page as a text node; nothing from a report is parsed as markup, and no address in a report becomes a link.
 *
 * A report comes from web/js/report_data.js (one SYNTHETIC example) or from a JSON file the researcher opens in this tab. Either way it passes validateReport
 * first. A report that fails shows a refusal and nothing else from the report: no partial page.
 *
 * The viewer's wording lint is a stand-in for the production guard (the S17 assembler), not the guard. It mirrors the families S17 section 5 lists.
 * Pure functions run under Node for the tests. The page controller (initPage) needs a DOM.
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchReportView = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Vocabulary: S17 section 2 (contract), section 4.1 (eight section titles), section 5 (fixed statements, forbidden keys and wording).

  const SECTION_TITLES = ["Run status", "Abstentions and limits", "Coverage and what was not tested", "Candidate variants", "Investigator review",
    "How to read this report", "Data and model versions", "Provenance"];
  const FIXED_IDS = ["research_report", "no_dx", "no_e2e", "reading_negative", "reading_positive", "reading_abstain", "signoff_note", "secondary_not_sought"];
  const TOP_KEYS = ["header", "verdict", "hypotheses", "variants", "investigator_review_summary", "signoff_log", "coverage", "secondary_findings", "cascade",
    "abstention_ledger", "unverified_register", "methods", "pins", "exports"];
  const OPTIONAL_TOP_KEYS = ["trace"]; // parts that the S17 package adds to the spec example and that may be absent
  const KEYS = {
    header: ["ruo_notice", "report_kind", "fixed", "case_id", "run_id", "knowledge_asof", "assembled_at", "assembler_version", "layout", "content_sha256"],
    verdict: ["status", "answer_withheld", "rule", "message", "downgraded_by", "supports", "caveats", "carry_forward", "s08_routing_status", "composed_guarantee",
      "resolving_evidence"],
    hypothesis: ["rank", "disease_id", "gene_symbol", "variants", "posterior", "s06", "s07"],
    variant: ["variant_id", "gene", "coordinates", "nomenclature", "platform_assessment", "investigator_review", "evidence_sha256"],
    nomenclature: ["printed", "status"],
    assessment: ["label", "points_tier", "call_status", "points_total"],
    review: ["state", "decision", "acmg_class", "reason_code", "reviewer_display", "decided_at", "signoff_id", "statement"],
    measured: ["value", "unit", "prov", "label"]
  };
  const NOTICE_START = "RESEARCH USE ONLY \u2014 NOT FOR CLINICAL USE";
  const VERDICT_STATUSES = ["answered", "candidate", "abstained"];
  const REVIEW_STATES = ["live", "stale", "not_reviewed", "needs_second_review"];
  const COVERAGE_STATES = ["assessed_adequately", "assessed_with_gaps", "not_assessed", "coverage_unknown"];
  const MEASURED_LABELS = ["calibrated_stratum", "calibrated_marginal", "uncalibrated", "reported_by_source", "derived"];
  const DECISIONS = ["candidate", "rejected", "unknown", "contributory", "causative"];
  const NOMENCLATURE_STATUSES = ["validated", "not_printed_unvalidated"];
  const LICENCE_CLASSES = ["A", "B", "C", "D", "U"];
  const FORBIDDEN_KEYS = ["dose", "dosage", "dosing", "regimen", "route", "smiles", "eligible", "eligibility", "recommendation", "efficacy", "signature",
    "signature_image", "signed_by", "e_signature", "approved_by", "diagnosis", "interpretation", "conclusion", "free_text", "email", "phone"];
  const REF_RE = /^(?:prov_event:\d+|pin:\d+|ledger:S\d{2})$/;
  const HASH_RE = /^sha256:[0-9a-f]{64}$/;
  const STAGE_RE = /^S\d{2}$/;
  const MAX_FILE_BYTES = 2000000; // my pick: a report in the S17 example is 16.5 KB as compact JSON; two million bytes leaves room and bounds the work
  const MAX_DEPTH = 40;

  // Viewer wording. Not part of any report; the legend on the page says so.
  const VERDICT_WORDS = { answered: "Answered", candidate: "Candidate, answer withheld", abstained: "Abstained, answer withheld" };
  const REVIEW_WORDS = { live: "Live review", stale: "Stale review", not_reviewed: "Not reviewed", needs_second_review: "Needs second review" };
  const REVIEW_HELP = {
    live: "A named person recorded this review, and the evidence it was recorded on is the evidence now.",
    stale: "A review was recorded, but the evidence has changed since. No decision or class is shown.",
    not_reviewed: "No investigator review is recorded for this variant.",
    needs_second_review: "A second reviewer is required and has not recorded a review. No decision or class is shown."
  };
  const COVERAGE_WORDS = { assessed_adequately: "Assessed, adequate", assessed_with_gaps: "Assessed, with gaps", not_assessed: "Not assessed", coverage_unknown: "Coverage unknown" };
  const MODALITY_WORDS = { assessed_see_gene_coverage: "Assessed; see the per-gene coverage", not_assessed: "Not assessed" };
  const NOMEN_WORDS = { validated: "Name passed the nomenclature check", not_printed_unvalidated: "Name not printed: no passing validation record" };
  const LABEL_WORDS = {
    calibrated_stratum: "Calibrated within a stratum", calibrated_marginal: "Calibrated, marginal", uncalibrated: "Not calibrated",
    reported_by_source: "Reported by the source stage; no calibration claimed here", derived: "Derived by the platform from the cited records"
  };
  const NONE = "None recorded in this report.";

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Small helpers

  function isObj(x) { return x !== null && typeof x === "object" && !Array.isArray(x); }
  function isStr(x) { return typeof x === "string" && x.trim().length > 0; }
  function isInt(x) { return typeof x === "number" && Number.isInteger(x); }
  function isMeasuredShape(x) { return isObj(x) && "value" in x && "unit" in x && "prov" in x && "label" in x; }
  function words(s) { return String(s).replace(/_/g, " "); }
  function plural(n, one, many) { return n + " " + (n === 1 ? one : many); }
  function has(list, x) { return list.indexOf(x) >= 0; }
  function walk(node, ptr, fn, depth) {
    fn(ptr, node, depth);
    if (depth > MAX_DEPTH) return;
    if (Array.isArray(node)) node.forEach(function (x, i) { walk(x, ptr + "/" + i, fn, depth + 1); });
    else if (isObj(node)) Object.keys(node).forEach(function (k) { walk(node[k], ptr + "/" + k, fn, depth + 1); });
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Wording lint (stand-in for the production guard). A guarded phrase is allowed when a negator stands within 60 characters before it.

  const NEGATORS = /\b(?:no|not|never|without|neither|nor|cannot|does not|do not|did not|makes no|is not|are not)\b|n't/i;
  const GUARDED = [
    ["eligibility_claim", /\b(?:is|are|be|been|being)\s+eligible\b|\beligible for\b|\bqualif(?:y|ies|ied) for\b/i],
    ["recommendation", /\brecommend(?:s|ed|ation|ations)?\b/i],
    ["directive", /\b(?:should|must|ought to)\s+(?:take|receive|start|begin|use|be treated|be given|be started)\b/i],
    ["dosing", /\b(?:dose|doses|dosing|dosage|regimen|mg\/kg)\b/i],
    ["efficacy_claim", /\b(?:will|would)\s+(?:respond|benefit|work|improve|cure)\b|\bis\s+(?:effective|safe)\b|\bproven to\b|\bcures?\b/i],
    ["diagnosis_claim", /\bthe diagnosis is\b|\bconfirmed diagnosis\b|\bis diagnostic of\b|\bdiagnosed with\b/i],
    ["urgency", /\burgent(?:ly)?\b|\btime-critical\b/i],
    ["exclusion_claim", /\b(?:excluded|excludes|ruled out|rules out|rule out|exclusion)\b/i],
    ["clinical_voice", /\b(?:clinically significant|clinically actionable|reportable|is a carrier|tested positive|tested negative)\b/i]
  ];
  const UNGUARDED = [ // the negation is part of the match, so no guard applies
    ["negative_claim", /\bno\s+(?:(?:pathogenic|causative|disease-causing|significant|relevant|candidate|likely pathogenic)\s+){0,2}(?:variants?|mutations?|findings?|abnormalit(?:y|ies))\s+(?:(?:was|were|are|is)\s+)?(?:found|identified|detected|seen|present)\b/i],
    ["negative_label", /\bnegative for\b|\bunremarkable\b|\bnormal (?:result|findings?|exome|genome|sequence)\b|\b(?:result|status)\s*:\s*(?:positive|negative)\b|\b(?:positive|negative) (?:result|exome|genome|test)\b|\bnot detected\b/i]
  ];

  /* The rule names that a text breaks (empty list for clean text). Reports the rule, never the text. */
  function lintText(text) {
    const hits = [];
    UNGUARDED.forEach(function (p) { if (p[1].test(text)) hits.push(p[0]); });
    GUARDED.forEach(function (p) {
      const rx = new RegExp(p[1].source, "gi");
      let m;
      while ((m = rx.exec(text)) !== null) {
        if (!NEGATORS.test(text.slice(Math.max(0, m.index - 60), m.index))) { hits.push(p[0]); break; }
        if (m[0].length === 0) rx.lastIndex += 1;
      }
    });
    return hits;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Validation. Fails closed: any error means nothing from the report is shown.

  function validateReport(rep) {
    const errors = [];
    function err(code, ptr, message) { errors.push({ code: code, pointer: ptr, message: message }); }
    function need(cond, code, ptr, message) { if (!cond) err(code, ptr, message); return !!cond; }
    function only(obj, allowed, ptr) {
      Object.keys(obj).forEach(function (k) { if (!has(allowed, k)) err("SHAPE", ptr + "/" + k, "A part the report contract does not have: the contract forbids extra fields."); });
    }
    function arr(x, ptr) { if (Array.isArray(x)) return x; err("SHAPE", ptr, "A list is missing or is not a list."); return []; }
    function finish() { return { ok: errors.length === 0, errors: errors }; }

    if (!isObj(rep)) { err("SHAPE", "", "The file does not hold one report object."); return finish(); }
    try {
      walk(rep, "", function (ptr, node, depth) {
        if (depth > MAX_DEPTH + 1 || !isObj(node)) return;
        Object.keys(node).forEach(function (k) {
          if (has(FORBIDDEN_KEYS, k.toLowerCase())) err("FORBIDDEN", ptr + "/" + k, "A part that the platform's no-recommendation rule forbids: the key names a signature, free text, diagnosis, dose or recommendation.");
        });
      }, 0);
      // `trace` is the one part that the S17 package (genoarch_report) adds to the spec's top level; it is optional and is not shown (INT09, VER14-F07).
      only(rep, TOP_KEYS.concat(OPTIONAL_TOP_KEYS, Object.keys(rep).filter(function (k) { return k.charAt(0) === "_"; })), "");
      TOP_KEYS.forEach(function (k) { need(k in rep, "SHAPE", "/" + k, "A required part of the report is missing."); });
      if ("trace" in rep) need(isObj(rep.trace), "SHAPE", "/trace", "The trace part is not an object.");
      if (errors.length) return finish();

      // header: notice, fixed statements, layout
      const hd = rep.header;
      if (need(isObj(hd), "SHAPE", "/header", "The header is not an object.")) {
        only(hd, KEYS.header, "/header");
        need(hd.report_kind === "research_findings_report", "SHAPE", "/header/report_kind", "The file is not marked as a research findings report.");
        need(isStr(hd.ruo_notice) && hd.ruo_notice.indexOf(NOTICE_START) === 0, "NOTICE", "/header/ruo_notice",
          "The research-use-only notice is missing or does not begin as the fixed notice does.");
        need(Array.isArray(hd.layout) && hd.layout.length === SECTION_TITLES.length && hd.layout.every(function (t, i) { return t === SECTION_TITLES[i]; }), "LAYOUT",
          "/header/layout", "The section titles differ from the fixed list of eight, or are in another order.");
        const fixed = arr(hd.fixed, "/header/fixed");
        FIXED_IDS.forEach(function (id) {
          need(fixed.some(function (f) { return isObj(f) && f.id === id && isStr(f.text); }), "FIXED", "/header/fixed", "A required fixed statement is missing: " + id + ".");
        });
        ["case_id", "run_id", "knowledge_asof", "assembled_at", "assembler_version"].forEach(function (k) { need(isStr(hd[k]), "SHAPE", "/header/" + k, "A header field is missing."); });
        need(typeof hd.content_sha256 === "string" && HASH_RE.test(hd.content_sha256), "SHAPE", "/header/content_sha256", "The content hash is missing or malformed.");
      }

      // pins and stage ledger first: references are checked against them
      const pinIds = new Set();
      arr(rep.pins, "/pins").forEach(function (p, i) {
        const at = "/pins/" + i;
        if (!need(isObj(p), "SHAPE", at, "A pin is not an object.")) return;
        need(isInt(p.pin_id), "SHAPE", at + "/pin_id", "A pin has no whole-number id.");
        need(!pinIds.has(p.pin_id), "SHAPE", at + "/pin_id", "Two pins share an id.");
        pinIds.add(p.pin_id);
        ["resource", "version_label", "published_at", "attribution"].forEach(function (k) { need(isStr(p[k]), "SHAPE", at + "/" + k, "A pin field is missing."); });
        need(has(LICENCE_CLASSES, p.licence_class), "SHAPE", at + "/licence_class", "A pin has no licence class from A, B, C, D or U.");
      });
      const stageLedger = new Map();
      const cas = rep.cascade;
      if (need(isObj(cas), "SHAPE", "/cascade", "The cascade part is not an object.")) {
        need(cas.end_to_end_guarantee === "none_claimed", "GUARANTEE", "/cascade/end_to_end_guarantee", "The report claims an end-to-end guarantee; the platform claims none.");
        arr(cas.stage_ledger, "/cascade/stage_ledger").forEach(function (s, i) {
          const at = "/cascade/stage_ledger/" + i;
          if (!need(isObj(s) && typeof s.stage === "string" && STAGE_RE.test(s.stage) && isStr(s.guarantee), "SHAPE", at, "A stage ledger row needs a stage (S and two digits) and a guarantee.")) return;
          stageLedger.set(s.stage, s);
        });
      }

      // verdict
      const vd = rep.verdict;
      if (need(isObj(vd), "SHAPE", "/verdict", "The verdict is not an object.")) {
        only(vd, KEYS.verdict, "/verdict");
        need(has(VERDICT_STATUSES, vd.status), "VERDICT", "/verdict/status", "The composed status is not answered, candidate or abstained.");
        need(vd.rule === "monotone_downgrade_v1", "VERDICT", "/verdict/rule", "The composition rule is not the one this viewer was built for.");
        need(vd.composed_guarantee === "none_claimed", "GUARANTEE", "/verdict/composed_guarantee", "The report claims a composed guarantee; the platform claims none.");
        need(typeof vd.answer_withheld === "boolean" && vd.answer_withheld === (vd.status !== "answered"), "VERDICT", "/verdict/answer_withheld",
          "The withheld flag contradicts the composed status.");
        need(isStr(vd.message), "VERDICT", "/verdict/message", "The verdict has no message.");
        need(vd.downgraded_by === null || (isObj(vd.downgraded_by) && isStr(vd.downgraded_by.stage) && isStr(vd.downgraded_by.label)), "VERDICT", "/verdict/downgraded_by",
          "The downgrade record is not null or a stage with a label.");
        ["supports", "caveats"].forEach(function (k) {
          arr(vd[k], "/verdict/" + k).forEach(function (x, i) { need(isObj(x) && isStr(x.stage) && isStr(x.label), "VERDICT", "/verdict/" + k + "/" + i, "A stage label needs a stage and a label."); });
        });
        need(arr(vd.carry_forward, "/verdict/carry_forward").every(isInt), "VERDICT", "/verdict/carry_forward", "The carry-forward list holds something other than whole numbers.");
        arr(vd.resolving_evidence, "/verdict/resolving_evidence").forEach(function (x, i) { need(isObj(x) && isStr(x.kind), "VERDICT", "/verdict/resolving_evidence/" + i, "A resolving-evidence item has no kind."); });
      }

      // hypotheses
      const ranks = new Set();
      arr(rep.hypotheses, "/hypotheses").forEach(function (x, i) {
        const at = "/hypotheses/" + i;
        if (!need(isObj(x), "SHAPE", at, "A hypothesis is not an object.")) return;
        only(x, KEYS.hypothesis, at);
        need(isInt(x.rank) && x.rank >= 1 && !ranks.has(x.rank), "SHAPE", at + "/rank", "A rank is not a unique whole number from 1.");
        ranks.add(x.rank);
        need(isStr(x.gene_symbol) && isStr(x.disease_id), "SHAPE", at, "A hypothesis needs a gene symbol and a disease id.");
        need(Array.isArray(x.variants) && x.variants.every(isStr), "SHAPE", at + "/variants", "The variant list is not a list of ids.");
        need(isMeasuredShape(x.posterior), "SHAPE", at + "/posterior", "The estimate is not a measured value (value, unit, prov, label).");
      });

      // variants and their reviews
      const signoffs = new Map();
      arr(rep.signoff_log, "/signoff_log").forEach(function (s, i) {
        const at = "/signoff_log/" + i;
        if (!need(isObj(s) && isStr(s.signoff_id) && isObj(s.subject) && isStr(s.subject.id) && isStr(s.state), "SHAPE", at, "A sign-off log row needs an id, a subject and a state.")) return;
        need(!signoffs.has(s.signoff_id), "SHAPE", at + "/signoff_id", "Two sign-off rows share an id.");
        signoffs.set(s.signoff_id, s);
      });
      const counts = { live: 0, stale: 0, not_reviewed: 0, needs_second_review: 0 };
      const variantIds = new Set();
      const variants = arr(rep.variants, "/variants");
      variants.forEach(function (v, i) {
        const at = "/variants/" + i;
        if (!need(isObj(v), "SHAPE", at, "A variant is not an object.")) return;
        only(v, KEYS.variant, at);
        need(isStr(v.variant_id) && !variantIds.has(v.variant_id), "SHAPE", at + "/variant_id", "A variant has no unique id.");
        variantIds.add(v.variant_id);
        need(isStr(v.gene) && isStr(v.coordinates), "SHAPE", at, "A variant needs a gene and coordinates.");
        need(typeof v.evidence_sha256 === "string" && HASH_RE.test(v.evidence_sha256), "SHAPE", at + "/evidence_sha256", "The evidence hash is missing or malformed.");
        const nm = v.nomenclature;
        if (need(isObj(nm), "SHAPE", at + "/nomenclature", "The nomenclature part is not an object.")) {
          only(nm, KEYS.nomenclature, at + "/nomenclature");
          need(has(NOMENCLATURE_STATUSES, nm.status), "NOMENCLATURE", at + "/nomenclature/status", "The nomenclature status is not one this viewer knows.");
          need(Array.isArray(nm.printed) && nm.printed.every(isStr), "NOMENCLATURE", at + "/nomenclature/printed", "The printed names are not a list of strings.");
          need(nm.status === "validated" || (Array.isArray(nm.printed) && nm.printed.length === 0), "NOMENCLATURE", at + "/nomenclature/printed",
            "A name is printed without a passing validation record.");
        }
        const pa = v.platform_assessment;
        if (need(isObj(pa), "SHAPE", at + "/platform_assessment", "The platform assessment is not an object.")) {
          only(pa, KEYS.assessment, at + "/platform_assessment");
          need(isStr(pa.label) && isStr(pa.points_tier) && isStr(pa.call_status), "SHAPE", at + "/platform_assessment", "The platform assessment needs a label, a tier and a call status.");
          need(isMeasuredShape(pa.points_total), "SHAPE", at + "/platform_assessment/points_total", "The points total is not a measured value.");
        }
        const rv = v.investigator_review;
        if (need(isObj(rv), "SHAPE", at + "/investigator_review", "The investigator review is not an object.")) {
          only(rv, KEYS.review, at + "/investigator_review");
          if (need(has(REVIEW_STATES, rv.state), "REVIEW", at + "/investigator_review/state", "The review state is not live, stale, not reviewed or needs second review.")) {
            counts[rv.state] += 1;
            const decided = ["decision", "acmg_class", "reason_code", "reviewer_display", "decided_at", "signoff_id"];
            if (rv.state === "live") {
              need(has(DECISIONS, rv.decision) && isStr(rv.reviewer_display) && isStr(rv.decided_at) && isStr(rv.signoff_id), "REVIEW", at + "/investigator_review",
                "A live review needs a decision from the allowed list, a reviewer, a date and a sign-off id.");
              const row = signoffs.get(rv.signoff_id);
              need(!!row && row.state === "live" && row.subject.id === v.variant_id, "REVIEW", at + "/investigator_review/signoff_id",
                "A live review has no live sign-off row for this variant in the sign-off log.");
            } else {
              need(decided.every(function (k) { return rv[k] === undefined || rv[k] === null; }), "REVIEW", at + "/investigator_review",
                "A review that is not live carries a decision, class or reviewer. It must show none.");
            }
          }
          need(isStr(rv.statement), "REVIEW", at + "/investigator_review/statement", "The review has no fixed statement.");
        }
      });
      const sm = rep.investigator_review_summary;
      if (need(isObj(sm), "SHAPE", "/investigator_review_summary", "The review summary is not an object.")) {
        need(sm.n_total === variants.length, "SUMMARY", "/investigator_review_summary/n_total", "The summary count of variants differs from the variants listed.");
        need(sm.n_stale === counts.stale && sm.n_not_reviewed === counts.not_reviewed, "SUMMARY", "/investigator_review_summary", "The summary counts of stale and unreviewed variants differ from the variants listed.");
        need(sm.n_reviewed === counts.live || sm.n_reviewed === counts.live + counts.needs_second_review, "SUMMARY", "/investigator_review_summary/n_reviewed",
          "The summary count of reviewed variants differs from the variants listed.");
      }

      // coverage, ledger, register, methods, exports, secondary findings
      const cv = rep.coverage;
      if (need(isObj(cv), "SHAPE", "/coverage", "The coverage part is not an object.")) {
        arr(cv.genes, "/coverage/genes").forEach(function (g, i) {
          const at = "/coverage/genes/" + i;
          need(isObj(g) && isStr(g.gene) && has(COVERAGE_STATES, g.state), "COVERAGE", at, "A gene coverage row needs a gene and a coverage state from the fixed list.");
          need(!isObj(g) || g.statement === undefined || g.statement === null || typeof g.statement === "string", "COVERAGE", at + "/statement", "A coverage statement is not text.");
        });
        arr(cv.modalities, "/coverage/modalities").forEach(function (m, i) {
          need(isObj(m) && isStr(m.modality) && isStr(m.state) && Array.isArray(m.owner_stages), "COVERAGE", "/coverage/modalities/" + i, "A modality row needs a modality, a state and owning stages.");
        });
        need(cv.default_state === "coverage_unknown", "COVERAGE", "/coverage/default_state", "The default coverage state is not coverage unknown.");
      }
      arr(rep.abstention_ledger, "/abstention_ledger").forEach(function (a, i) {
        need(isObj(a) && isStr(a.stage) && isStr(a.kind) && isStr(a.code) && isStr(a.message), "LEDGER", "/abstention_ledger/" + i, "A ledger entry needs a stage, a kind, a code and a message.");
      });
      arr(rep.unverified_register, "/unverified_register").forEach(function (u, i) {
        need(isObj(u) && isStr(u.pointer) && isStr(u.reason), "SHAPE", "/unverified_register/" + i, "A register row needs a pointer and a reason.");
      });
      const mt = rep.methods;
      if (need(isObj(mt), "SHAPE", "/methods", "The methods part is not an object.")) {
        arr(mt.stages, "/methods/stages").forEach(function (s, i) { need(isObj(s) && isStr(s.stage) && isStr(s.status), "SHAPE", "/methods/stages/" + i, "A method row needs a stage and a status."); });
        need(Array.isArray(mt.author_only_items) && mt.author_only_items.every(isStr), "SHAPE", "/methods/author_only_items", "The author-only list is not a list of strings.");
      }
      need(isObj(rep.secondary_findings) && isStr(rep.secondary_findings.statement), "SHAPE", "/secondary_findings", "The secondary findings part has no statement.");
      need(isObj(rep.exports), "SHAPE", "/exports", "The exports part is not an object.");

      // whole-tree checks: forbidden keys, measured values, references, calibrated labels, wording
      const s05 = stageLedger.get("S05");
      walk(rep, "", function (ptr, node, depth) {
        if (depth > MAX_DEPTH) { err("SHAPE", ptr, "The report is nested too deeply."); return; }
        if (isObj(node)) {
          if (isMeasuredShape(node)) {
            only(node, KEYS.measured, ptr);
            need(node.value === null || typeof node.value === "number", "MEASURED", ptr + "/value", "A measured value is not a number or null.");
            need(isStr(node.unit), "MEASURED", ptr + "/unit", "A measured value has no unit.");
            need(has(MEASURED_LABELS, node.label), "MEASURED", ptr + "/label", "A measured value has no label from the fixed list.");
            if (need(Array.isArray(node.prov) && node.prov.every(isStr), "MEASURED", ptr + "/prov", "The evidence references of a measured value are not a list of strings.")) {
              node.prov.forEach(function (r) {
                if (!REF_RE.test(r)) { err("REFERENCE", ptr + "/prov", "An evidence reference is not prov_event, pin or ledger in the fixed form."); return; }
                const pin = /^pin:(\d+)$/.exec(r);
                if (pin && !pinIds.has(Number(pin[1]))) err("REFERENCE", ptr + "/prov", "A pin is cited but not listed under data and model versions.");
                const led = /^ledger:(S\d{2})$/.exec(r);
                if (led && !stageLedger.has(led[1])) err("REFERENCE", ptr + "/prov", "A stage ledger row is cited but not listed.");
              });
            }
            if (typeof node.label === "string" && node.label.indexOf("calibrated") === 0) {
              need(!!s05 && s05.guarantee !== "none", "LABEL", ptr + "/label", "A value is labelled calibrated, but the stage ledger reports no guarantee for S05.");
            }
          }
        } else if (typeof node === "string" && ptr.slice(-7) !== "_sha256") {
          lintText(node).forEach(function (rule) { err("WORDING", ptr, "The wording check flagged this passage (" + rule + "). The passage is not shown."); });
        }
      }, 0);
    } catch (e) {
      err("SHAPE", "", "The report could not be checked (" + (e && e.name ? e.name : "error") + "), so nothing is shown.");
    }
    return finish();
  }

  /* Text of a file or a string to a checked report: {ok, report, errors}. The size is checked before the text is parsed. */
  function parseReportText(text) {
    if (typeof text !== "string") return { ok: false, report: null, errors: [{ code: "JSON", pointer: "", message: "The file could not be read as text." }] };
    if (text.length > MAX_FILE_BYTES) return { ok: false, report: null, errors: [{ code: "SIZE", pointer: "", message: "The file is larger than " + MAX_FILE_BYTES + " bytes, so it is not opened." }] };
    let obj;
    try { obj = JSON.parse(text); } catch (e) { return { ok: false, report: null, errors: [{ code: "JSON", pointer: "", message: "The file is not valid JSON." }] }; }
    const v = validateReport(obj);
    return { ok: v.ok, report: v.ok ? obj : null, errors: v.errors };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Views of a checked report (no DOM): evidence references, claims, checks.

  function buildIndex(rep) {
    const idx = { pins: new Map(), ledger: new Map(), signoffs: new Map(), variants: new Map() };
    rep.pins.forEach(function (p) { idx.pins.set(p.pin_id, p); });
    rep.cascade.stage_ledger.forEach(function (s) { idx.ledger.set(s.stage, s); });
    rep.signoff_log.forEach(function (s, i) { idx.signoffs.set(s.signoff_id, i + 1); });
    rep.variants.forEach(function (v, i) { idx.variants.set(v.variant_id, i + 1); });
    return idx;
  }

  /* Where an evidence reference can be followed. A provenance event is held with the run, not in the report, so it is shown as an id and said so. */
  function resolveRef(ref, idx) {
    let m = /^pin:(\d+)$/.exec(ref);
    if (m) {
      const p = idx.pins.get(Number(m[1]));
      return p ? { raw: ref, kind: "pin", resolved: true, anchor: "rp-pin-" + p.pin_id, where: "Data and model versions", note: p.resource + " " + p.version_label }
        : { raw: ref, kind: "pin", resolved: false, anchor: null, where: "", note: "pin not listed in this report" };
    }
    m = /^ledger:(S\d{2})$/.exec(ref);
    if (m) {
      return idx.ledger.has(m[1]) ? { raw: ref, kind: "ledger", resolved: true, anchor: "rp-ledger-" + m[1], where: "Abstentions and limits", note: "stage ledger row " + m[1] }
        : { raw: ref, kind: "ledger", resolved: false, anchor: null, where: "", note: "stage not listed in this report" };
    }
    m = /^prov_event:(\d+)$/.exec(ref);
    if (m) return { raw: ref, kind: "prov_event", resolved: false, anchor: null, where: "Run record", note: "provenance event held with the run; not in this file" };
    if (HASH_RE.test(ref)) {
      const v = idx.hashes && idx.hashes.get(ref);
      return { raw: ref, kind: "hash", resolved: !!v, anchor: v ? "rp-variant-" + v : null, where: "Provenance", note: "evidence view hash; this viewer does not recompute it" };
    }
    m = /^coverage_source:(.+)$/.exec(ref);
    if (m) return { raw: ref, kind: "coverage_source", resolved: false, anchor: null, where: "Run record", note: "coverage source record held with the run; not in this file" };
    return { raw: ref, kind: "other", resolved: false, anchor: null, where: "", note: "reference form not recognised" };
  }

  /* The measured value as the page shows it. A value with no evidence reference is not shown (SI1 section 4.2). */
  function measuredText(m) {
    if (!isMeasuredShape(m) || !Array.isArray(m.prov) || m.prov.length === 0) return { shown: false, text: "Not shown: no evidence reference is recorded for this number." };
    if (m.value === null) return { shown: false, text: "No value was reported." };
    return { shown: true, text: String(m.value) + " " + words(m.unit) };
  }

  function stageNote(x) { return x.stage + " reports " + words(x.label); }

  /* Statements the report makes about the case, each with the evidence references it cites. */
  function claimsOf(rep) {
    const idx = buildIndex(rep);
    const claims = [];
    const vd = rep.verdict;
    const stageRefs = [];
    [vd.downgraded_by].concat(vd.supports, vd.caveats).forEach(function (x) {
      if (x && STAGE_RE.test(x.stage) && idx.ledger.has(x.stage) && stageRefs.indexOf("ledger:" + x.stage) < 0) stageRefs.push("ledger:" + x.stage);
    });
    claims.push({ id: "claim-verdict", section: SECTION_TITLES[0], kind: "Composed status", text: vd.message, refs: stageRefs });
    rep.hypotheses.forEach(function (x) {
      const mt = measuredText(x.posterior);
      claims.push({ id: "claim-hypothesis-" + x.rank, section: SECTION_TITLES[0], kind: "Hypothesis", refs: x.posterior.prov.slice(),
        text: "Rank " + x.rank + ": " + x.gene_symbol + " (" + x.disease_id + "), " + (mt.shown ? mt.text : "estimate not shown") });
    });
    rep.variants.forEach(function (v, i) {
      const n = i + 1;
      const pt = measuredText(v.platform_assessment.points_total);
      claims.push({ id: "claim-variant-" + n + "-tier", section: SECTION_TITLES[3], kind: "Platform assessment", refs: v.platform_assessment.points_total.prov.slice(),
        text: v.variant_id + ": points tier " + v.platform_assessment.points_tier + " computed by the platform, " + (pt.shown ? pt.text : "points not shown") });
      const rv = v.investigator_review;
      if (rv.state === "live") {
        claims.push({ id: "claim-variant-" + n + "-review", section: SECTION_TITLES[4], kind: "Investigator review", refs: [v.evidence_sha256],
          text: v.variant_id + ": review recorded by " + rv.reviewer_display + ", decision " + rv.decision });
      }
    });
    rep.coverage.genes.forEach(function (g, i) {
      if (typeof g.statement === "string" && g.statement) {
        claims.push({ id: "claim-coverage-" + (i + 1), section: SECTION_TITLES[2], kind: "Coverage statement", refs: isStr(g.ref) ? ["coverage_source:" + g.ref] : [], text: g.statement });
      }
    });
    return claims;
  }

  /* Every distinct evidence reference in the report with how often it is cited and where it can be followed. */
  function evidenceIndex(rep) {
    const idx = buildIndex(rep);
    idx.hashes = new Map();
    rep.variants.forEach(function (v, i) { idx.hashes.set(v.evidence_sha256, i + 1); });
    const order = [];
    const count = new Map();
    function cite(ref) { if (!count.has(ref)) { count.set(ref, 0); order.push(ref); } count.set(ref, count.get(ref) + 1); }
    claimsOf(rep).forEach(function (c) { c.refs.forEach(cite); });
    walk(rep, "", function (ptr, node) {
      if (isMeasuredShape(node) && Array.isArray(node.prov) && ptr.indexOf("/hypotheses/") !== 0 && ptr.indexOf("/platform_assessment/") < 0) node.prov.forEach(cite);
    }, 0);
    return order.map(function (ref) { const r = resolveRef(ref, idx); r.count = count.get(ref); return r; });
  }

  /* What this viewer checked, and what it did not, for the "Viewer checks" list. */
  function viewerChecks(rep) {
    const v = validateReport(rep);
    if (!v.ok) return [{ id: "refused", state: "fail", text: "The report did not pass the checks: " + plural(v.errors.length, "problem", "problems") + "." }];
    const claims = claimsOf(rep);
    const withRefs = claims.filter(function (c) { return c.refs.length > 0; }).length;
    let hidden = 0;
    let numbers = 0;
    walk(rep, "", function (ptr, node) { if (isMeasuredShape(node)) { numbers += 1; if (!measuredText(node).shown && node.value !== null) hidden += 1; } }, 0);
    const refs = evidenceIndex(rep);
    const runOnly = refs.filter(function (r) { return !r.resolved; }).length;
    return [
      { id: "shape", state: "pass", text: "Shape: the fourteen parts, their fixed lists and the no-extra-fields rule were checked by this viewer. This is a subset of the S17 contract, not a full schema validation." },
      { id: "layout", state: "pass", text: "The eight section titles are the fixed list, in the fixed order. The fixed statements are all present." },
      { id: "guarantee", state: "pass", text: "No composed or end-to-end guarantee is claimed." },
      { id: "wording", state: "pass", text: "Stand-in wording check: no flagged passage. The production guard is the report assembler's, not this viewer's." },
      { id: "claims", state: withRefs === claims.length ? "pass" : "note", text: plural(claims.length, "claim", "claims") + " listed, " + withRefs + " with evidence references and " + (claims.length - withRefs) + " without." },
      { id: "numbers", state: hidden === 0 ? "pass" : "note", text: plural(numbers, "number", "numbers") + " carry a measured-value record; " + hidden + " not shown for want of an evidence reference." },
      { id: "references", state: runOnly === 0 ? "pass" : "note", text: plural(refs.length, "distinct evidence reference", "distinct evidence references") + "; " + runOnly +
        " can only be followed in the run record, which is not part of this file." },
      { id: "not_checked", state: "note", text: "Not checked here: the content hash is not recomputed, no nomenclature is validated, no sign-off hash is compared, and no source record is opened." }
    ];
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // DOM building. Text only: every string goes in through textContent or a text node.

  function append(parent, kid) {
    if (kid === null || kid === undefined || kid === false) return;
    if (Array.isArray(kid)) { kid.forEach(function (k) { append(parent, k); }); return; }
    parent.appendChild(typeof kid === "string" ? parent.ownerDocument.createTextNode(kid) : kid);
  }
  function h(doc, tag, attrs) {
    const e = doc.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (k === "text") e.textContent = String(attrs[k]);
        else if (k === "class") e.className = attrs[k];
        else e.setAttribute(k, String(attrs[k]));
      });
    }
    for (let i = 3; i < arguments.length; i++) append(e, arguments[i]);
    return e;
  }
  function tag(doc, state, word) { return h(doc, "span", { class: "rp-tag", "data-state": state, text: word }); }
  function para(doc, text, cls) { return h(doc, "p", { class: cls || "rp-p", text: text }); }
  function none(doc) { return para(doc, NONE, "rp-none"); }
  function dl(doc, pairs) {
    const d = h(doc, "dl", { class: "rp-facts" });
    pairs.forEach(function (p) { d.appendChild(h(doc, "div", null, h(doc, "dt", { text: p[0] }), h(doc, "dd", null, p[1]))); });
    return d;
  }
  function table(doc, caption, head, rows, rowHeader) {
    if (!rows.length) return h(doc, "div", { class: "rp-emptytable" }, h(doc, "p", { class: "rp-none", text: caption + ": " + NONE }));
    const t = h(doc, "table", { class: "rp-table" }, h(doc, "caption", { text: caption }));
    t.appendChild(h(doc, "thead", null, h(doc, "tr", null, head.map(function (c) { return h(doc, "th", { scope: "col", text: c }); }))));
    const body = h(doc, "tbody");
    rows.forEach(function (r) {
      const tr = h(doc, "tr", r.attrs || null);
      r.cells.forEach(function (c, i) {
        const cell = (i === 0 && rowHeader) ? h(doc, "th", { scope: "row" }) : h(doc, "td");
        append(cell, c);
        tr.appendChild(cell);
      });
      body.appendChild(tr);
    });
    t.appendChild(body);
    return h(doc, "div", { class: "rp-scroll", role: "region", tabindex: "0", "aria-label": caption + " (scrolls sideways on a narrow screen)" }, t);
  }

  function refList(doc, refs, idx) {
    if (!refs.length) return h(doc, "span", { class: "rp-none", text: "No evidence reference recorded" });
    const ul = h(doc, "ul", { class: "rp-refs" });
    refs.forEach(function (raw) {
      const r = resolveRef(raw, idx);
      const shown = r.kind === "hash" ? raw.slice(0, 19) + "\u2026" : (r.kind === "coverage_source" ? raw.replace(/^coverage_source:/, "coverage source ") : raw);
      const id = r.anchor ? h(doc, "a", { href: "#" + r.anchor, class: "rp-refid", text: shown }) : h(doc, "span", { class: "rp-refid", text: shown });
      ul.appendChild(h(doc, "li", { "data-resolved": r.resolved ? "yes" : "no" }, id, " ", h(doc, "span", { class: "rp-refnote", text: "(" + (r.resolved ? "in this report: " + r.where : r.note) + ")" })));
    });
    return ul;
  }
  function measuredCell(doc, m, idx) {
    const t = measuredText(m);
    const out = [h(doc, "span", { class: t.shown ? "rp-num" : "rp-none", text: t.text })];
    if (t.shown) out.push(h(doc, "span", { class: "rp-basis", text: LABEL_WORDS[m.label] }));
    if (Array.isArray(m.prov) && m.prov.length) out.push(refList(doc, m.prov, idx));
    return out;
  }
  function fixedText(rep, id) {
    const f = rep.header.fixed.filter(function (x) { return x.id === id; })[0];
    return f ? f.text : "";
  }
  function section(ctx, n) {
    const id = "rp-sec-" + n;
    const s = h(ctx.doc, "section", { class: "rp-section", id: "rp-section-" + n, "aria-labelledby": id + "-h" });
    s.appendChild(h(ctx.doc, "h2", { id: id + "-h", tabindex: "-1", text: SECTION_TITLES[n - 1] }));
    return s;
  }

  function renderRunStatus(c) {
    const doc = c.doc, rep = c.rep, vd = rep.verdict;
    const s = section(c, 1);
    s.appendChild(h(doc, "p", { class: "rp-statusline" }, tag(doc, vd.status, VERDICT_WORDS[vd.status]), " ",
      h(doc, "span", { text: vd.answer_withheld ? "The platform states no answer. This report lists candidates." : "The reconciliation stage answered at its stated error target. This is a hypothesis for investigator review." })));
    s.appendChild(h(doc, "p", { class: "rp-message", id: "claim-verdict", tabindex: "-1", text: vd.message }));
    s.appendChild(h(doc, "p", { class: "rp-refline" }, h(doc, "span", { class: "rp-refhead", text: "Evidence references: " }), refList(doc, c.claimRefs["claim-verdict"], c.idx)));
    s.appendChild(dl(doc, [
      ["Composed by rule", vd.rule],
      ["Lowered by", vd.downgraded_by ? stageNote(vd.downgraded_by) : "Not lowered"],
      ["Supported by", vd.supports.length ? vd.supports.map(stageNote).join("; ") : NONE],
      ["Caveats", vd.caveats.length ? vd.caveats.map(stageNote).join("; ") : NONE],
      ["Carried forward by S05 (numbers as given)", vd.carry_forward.length ? vd.carry_forward.join(", ") : NONE],
      ["S08 routing status (as given)", isStr(vd.s08_routing_status) ? vd.s08_routing_status : "Not available"],
      ["Composed guarantee", "None claimed"]
    ]));
    s.appendChild(h(doc, "h3", { text: "Candidate hypotheses, for hypothesis generation only" }));
    s.appendChild(table(doc, "Candidate hypotheses", ["Rank", "Gene", "Disease id", "Estimate", "Stage S06", "Stage S07"],
      rep.hypotheses.map(function (x) {
        return { attrs: { id: "claim-hypothesis-" + x.rank, tabindex: "-1" }, cells: [String(x.rank), x.gene_symbol, x.disease_id, measuredCell(doc, x.posterior, c.idx),
          isStr(x.s06) ? words(x.s06) : "Not available", isStr(x.s07) ? words(x.s07) : "Not available"] };
      }), true));
    s.appendChild(h(doc, "h3", { text: "Evidence that could change the status" }));
    s.appendChild(table(doc, "Evidence that could change the status", ["Kind", "Source", "Detail", "Estimates"],
      vd.resolving_evidence.map(function (x) {
        const est = [];
        Object.keys(x).forEach(function (k) {
          if (isMeasuredShape(x[k])) est.push(h(doc, "div", { class: "rp-est" }, h(doc, "strong", { text: words(k) + ": " }), measuredCell(doc, x[k], c.idx)));
          else if (x[k] === null && k === "gain") est.push(h(doc, "div", { class: "rp-est rp-none", text: "gain: no estimate given" }));
        });
        return { cells: [words(x.kind), isStr(x.source) ? x.source : "Not stated", isStr(x.detail) ? x.detail : "Not stated", est.length ? est : "No estimate given"] };
      })));
    return s;
  }

  function ledgerRows(doc, list) {
    return list.map(function (a) {
      return { cells: [a.stage, words(a.kind), words(a.code), a.message, isStr(a.resolves_with) ? words(a.resolves_with) : "Nothing named", isStr(a.subject) ? a.subject : "Whole report",
        h(doc, "span", { class: "rp-mono", text: isStr(a.source_pointer) ? a.source_pointer : "Not stated" })] };
    });
  }
  function renderLimits(c) {
    const doc = c.doc, rep = c.rep;
    const s = section(c, 2);
    s.appendChild(para(doc, fixedText(rep, "reading_abstain")));
    const head = ["Stage", "Kind", "Code", "Message", "Resolves with", "Subject", "Source pointer"];
    const upstream = rep.abstention_ledger.filter(function (a) { return a.stage !== "S17"; });
    const own = rep.abstention_ledger.filter(function (a) { return a.stage === "S17"; });
    s.appendChild(h(doc, "h3", { text: "Reported by the stages" }));
    s.appendChild(table(doc, "Abstentions and limits reported by the stages", head, ledgerRows(doc, upstream)));
    s.appendChild(h(doc, "h3", { text: "Stated by this report" }));
    s.appendChild(table(doc, "Limits stated by this report (S17)", head, ledgerRows(doc, own)));
    s.appendChild(h(doc, "h3", { text: "Items this report could not verify" }));
    s.appendChild(table(doc, "Items this report could not verify", ["Pointer", "Reason"], rep.unverified_register.map(function (u) {
      return { cells: [h(doc, "span", { class: "rp-mono", text: u.pointer }), u.reason] };
    })));
    s.appendChild(h(doc, "h3", { text: "Stage guarantees as reported" }));
    s.appendChild(para(doc, fixedText(rep, "no_e2e")));
    s.appendChild(table(doc, "Stage guarantees as reported, not composed", ["Stage", "Guarantee", "Stratum", "Calibration cases"], rep.cascade.stage_ledger.map(function (x) {
      return { attrs: { id: "rp-ledger-" + x.stage, tabindex: "-1" }, cells: [x.stage, words(x.guarantee), isStr(x.stratum) ? x.stratum : "None", typeof x.n_cal === "number" ? String(x.n_cal) : "None"] };
    }), true));
    s.appendChild(para(doc, "End-to-end guarantee: none claimed."));
    s.appendChild(h(doc, "h3", { text: "Secondary findings" }));
    s.appendChild(dl(doc, [["Policy", words(rep.secondary_findings.policy === undefined ? "not stated" : rep.secondary_findings.policy)], ["Statement", rep.secondary_findings.statement]]));
    return s;
  }

  function renderCoverage(c) {
    const doc = c.doc, rep = c.rep;
    const s = section(c, 3);
    s.appendChild(para(doc, fixedText(rep, "reading_negative")));
    s.appendChild(table(doc, "Coverage by gene", ["Gene", "State", "Source record and detail", "Statement"], rep.coverage.genes.map(function (g, i) {
      return { attrs: { id: "claim-coverage-" + (i + 1), tabindex: "-1" }, cells: [g.gene, [tag(doc, g.state, COVERAGE_WORDS[g.state])],
        [isStr(g.ref) ? h(doc, "div", { class: "rp-mono", text: g.ref }) : null, isStr(g.detail) ? h(doc, "div", { text: g.detail }) : (isStr(g.ref) ? null : "None recorded")],
        isStr(g.statement) ? g.statement : "No statement: coverage was not reported for this gene."] };
    }), true));
    s.appendChild(table(doc, "What was not tested, by kind of change", ["Kind of change", "State", "Owning stages"], rep.coverage.modalities.map(function (m) {
      return { cells: [words(m.modality), [tag(doc, m.state === "not_assessed" ? "not_assessed" : "assessed_adequately", MODALITY_WORDS[m.state] || words(m.state))],
        m.owner_stages.length ? m.owner_stages.join(", ") : "No owning stage"] };
    }), true));
    s.appendChild(para(doc, "When no source reports coverage for a gene, its state is " + COVERAGE_WORDS[rep.coverage.default_state].toLowerCase() + "."));
    return s;
  }

  function renderVariants(c) {
    const doc = c.doc, rep = c.rep;
    const s = section(c, 4);
    s.appendChild(para(doc, fixedText(rep, "reading_positive")));
    if (!rep.variants.length) { s.appendChild(none(doc)); return s; }
    rep.variants.forEach(function (v, i) {
      const n = i + 1, pa = v.platform_assessment, rv = v.investigator_review, nm = v.nomenclature;
      const box = h(doc, "div", { class: "rp-variant", id: "rp-variant-" + n, tabindex: "-1", role: "group", "aria-labelledby": "rp-variant-" + n + "-h" });
      box.appendChild(h(doc, "h3", { id: "rp-variant-" + n + "-h", text: "Variant " + v.variant_id }));
      box.appendChild(dl(doc, [
        ["Gene", v.gene],
        ["Coordinates", h(doc, "span", { class: "rp-mono", text: v.coordinates })],
        ["Nomenclature", [tag(doc, nm.status, NOMEN_WORDS[nm.status]), nm.printed.length ? h(doc, "ul", { class: "rp-plain" }, nm.printed.map(function (x) { return h(doc, "li", { class: "rp-mono", text: x }); })) : " Coordinates are shown instead."]],
        ["Platform assessment", [h(doc, "span", { text: "Points tier " + pa.points_tier + ", call status " + words(pa.call_status) + ". " }), h(doc, "em", { text: pa.label })]],
        ["Points", measuredCell(doc, pa.points_total, c.idx)],
        ["Investigator review", [tag(doc, rv.state, REVIEW_WORDS[rv.state]), " ", h(doc, "span", { text: REVIEW_HELP[rv.state] })]],
        ["Evidence view hash", h(doc, "span", { class: "rp-mono", text: v.evidence_sha256 })]
      ]));
      box.appendChild(h(doc, "p", { class: "rp-refline" }, h(doc, "span", { class: "rp-refhead", text: "Evidence references for the points: " }), refList(doc, pa.points_total.prov, c.idx)));
      s.appendChild(box);
    });
    return s;
  }

  function renderReview(c) {
    const doc = c.doc, rep = c.rep, sm = rep.investigator_review_summary;
    const s = section(c, 5);
    s.appendChild(para(doc, fixedText(rep, "signoff_note")));
    s.appendChild(para(doc, plural(sm.n_total, "candidate variant", "candidate variants") + ": " + sm.n_reviewed + " reviewed and live, " + sm.n_stale + " stale, " + sm.n_not_reviewed + " not reviewed."));
    s.appendChild(table(doc, "Review state by variant", ["Variant", "State", "Decision", "Class recorded by the investigator", "Reason code", "Reviewer", "Recorded", "Sign-off id"],
      rep.variants.map(function (v) {
        const rv = v.investigator_review, live = rv.state === "live";
        return { attrs: { id: "claim-variant-" + (c.idx.variants.get(v.variant_id)) + "-review", tabindex: "-1" }, cells: [v.variant_id, [tag(doc, rv.state, REVIEW_WORDS[rv.state])],
          live ? words(rv.decision) : "None shown", live && isStr(rv.acmg_class) ? words(rv.acmg_class) : "None shown", live && isStr(rv.reason_code) ? words(rv.reason_code) : "None shown",
          live ? rv.reviewer_display : "None shown", live ? rv.decided_at : "None shown", live ? rv.signoff_id : "None shown"] };
      }), true));
    s.appendChild(h(doc, "h3", { text: "Sign-off log" }));
    s.appendChild(table(doc, "Sign-off log", ["Sign-off id", "Subject", "State", "Decision", "Class", "Reason code", "Reviewer", "Account", "Recorded", "Supersedes"], rep.signoff_log.map(function (x) {
      const rvw = isObj(x.reviewer) ? x.reviewer : {};
      return { attrs: { id: "rp-signoff-" + c.idx.signoffs.get(x.signoff_id), tabindex: "-1" }, cells: [x.signoff_id, (isStr(x.subject.kind) ? x.subject.kind + " " : "") + x.subject.id,
        [tag(doc, x.state, words(x.state))], isStr(x.decision) ? words(x.decision) : "None shown", isStr(x.acmg_class) ? words(x.acmg_class) : "None shown",
        isStr(x.reason_code) ? words(x.reason_code) : "None shown", isStr(rvw.display_name) ? rvw.display_name : "Not named", isStr(rvw.account_id) ? rvw.account_id : "Not stated",
        isStr(x.decided_at) ? x.decided_at : "Not stated", isStr(x.supersedes) ? x.supersedes : "None"] };
    }), true));
    return s;
  }

  function renderReading(c) {
    const doc = c.doc, rep = c.rep;
    const s = section(c, 6);
    s.appendChild(h(doc, "h3", { text: "Fixed statements" }));
    s.appendChild(h(doc, "ol", { class: "rp-fixed" }, rep.header.fixed.map(function (f) {
      return h(doc, "li", { id: "rp-fixed-" + f.id }, h(doc, "span", { text: f.text }), " ", h(doc, "span", { class: "rp-mono rp-idtag", text: "[" + f.id + "]" }));
    })));
    s.appendChild(h(doc, "h3", { text: "Reading the state words (wording by this viewer, not part of the report)" }));
    s.appendChild(dl(doc, [
      [VERDICT_WORDS.answered, "The reconciliation stage answered at its stated error target. The report still asserts no diagnosis."],
      [VERDICT_WORDS.candidate, "The stage's answer was lowered by a later stage or withheld. Candidates are listed, no answer is stated."],
      [VERDICT_WORDS.abstained, "The platform declined to answer at its stated error target. It does not mean that nothing is wrong."],
      [REVIEW_WORDS.live, REVIEW_HELP.live], [REVIEW_WORDS.stale, REVIEW_HELP.stale], [REVIEW_WORDS.not_reviewed, REVIEW_HELP.not_reviewed], [REVIEW_WORDS.needs_second_review, REVIEW_HELP.needs_second_review],
      [COVERAGE_WORDS.assessed_adequately, "Coverage was assessed as adequate for the gene. A variant can still be missed."], [COVERAGE_WORDS.assessed_with_gaps, "Parts of the gene were not covered well enough to be seen."],
      [COVERAGE_WORDS.not_assessed, "No stage assessed this."], [COVERAGE_WORDS.coverage_unknown, "No source reported coverage. This is the default, and it lowers what can be said."],
      ["Evidence reference in this report", "A link that leads to the row it names, on this page."], ["Evidence reference held with the run", "An id only. The record behind it is not part of this file."]
    ]));
    return s;
  }

  function renderVersions(c) {
    const doc = c.doc, rep = c.rep, mt = rep.methods;
    const s = section(c, 7);
    s.appendChild(table(doc, "Stages, status and model versions", ["Stage", "Status", "Model or ruleset version"], mt.stages.map(function (x) {
      return { cells: [x.stage, words(x.status), isStr(x.model_version) ? x.model_version : "None recorded"] };
    }), true));
    s.appendChild(dl(doc, [["Assembler version", isStr(mt.assembler) ? mt.assembler : "Not stated"], ["Composition rule", isStr(mt.rule) ? mt.rule : "Not stated"]]));
    s.appendChild(h(doc, "h3", { text: "Only the authors can supply" }));
    s.appendChild(mt.author_only_items.length ? h(doc, "ul", { class: "rp-plain" }, mt.author_only_items.map(function (x) { return h(doc, "li", { text: x }); })) : none(doc));
    s.appendChild(h(doc, "h3", { text: "Resource pins" }));
    s.appendChild(table(doc, "Resource pins used by this run", ["Pin", "Resource", "Version", "Published", "Age at the as-of date", "Licence class", "Attribution, as given"], rep.pins.map(function (p) {
      return { attrs: { id: "rp-pin-" + p.pin_id, tabindex: "-1" }, cells: ["pin:" + p.pin_id, p.resource, p.version_label, p.published_at,
        isMeasuredShape(p.age_days_at_asof) ? measuredCell(doc, p.age_days_at_asof, c.idx) : "Not stated", p.licence_class, p.attribution] };
    }), true));
    return s;
  }

  function renderProvenance(c) {
    const doc = c.doc, rep = c.rep, hd = rep.header;
    const s = section(c, 8);
    s.appendChild(dl(doc, [
      ["Case id", hd.case_id], ["Run id", hd.run_id], ["Knowledge as of", hd.knowledge_asof], ["Assembled at", hd.assembled_at], ["Assembler version", hd.assembler_version],
      ["Content hash (recorded, not recomputed here)", h(doc, "span", { class: "rp-mono", text: hd.content_sha256 })]
    ]));
    s.appendChild(h(doc, "h3", { text: "Evidence index" }));
    s.appendChild(table(doc, "Every evidence reference in this report", ["Reference", "Kind", "Cited", "Where it can be followed"], c.refIndex.map(function (r) {
      const shown = r.kind === "hash" ? r.raw.slice(0, 19) + "\u2026" : r.raw;
      return { cells: [r.anchor ? h(doc, "a", { href: "#" + r.anchor, class: "rp-refid", text: shown }) : h(doc, "span", { class: "rp-refid", text: shown }), words(r.kind), String(r.count),
        r.resolved ? "In this report: " + r.where + " (" + r.note + ")" : (r.where ? r.where + ": " : "") + r.note] };
    })));
    s.appendChild(h(doc, "h3", { text: "Phenopacket fragments prepared, not sent" }));
    const frags = Array.isArray(rep.exports.phenopacket_interpretations) ? rep.exports.phenopacket_interpretations : [];
    s.appendChild(para(doc, "Shown as recorded. This viewer exports, sends and saves nothing."));
    s.appendChild(table(doc, "Phenopacket interpretation fragments", ["Variant", "Interpretation status", "Class", "Actionability"], frags.map(function (f) {
      const vi = isObj(f.variantInterpretation) ? f.variantInterpretation : {};
      const vdsc = isObj(vi.variationDescriptor) ? vi.variationDescriptor : {};
      return { cells: [isStr(vdsc.id) ? vdsc.id : "Not stated", isStr(f.interpretationStatus) ? f.interpretationStatus : "Not stated",
        isStr(vi.acmgPathogenicityClassification) ? vi.acmgPathogenicityClassification : "Not stated", isStr(vi.therapeuticActionability) ? vi.therapeuticActionability : "Not stated"] };
    })));
    if (isStr(rep.exports.progressStatus)) s.appendChild(para(doc, "Progress status: " + rep.exports.progressStatus));
    return s;
  }

  /* The article for one checked report. */
  function renderReport(doc, rep) {
    const idx = buildIndex(rep);
    idx.hashes = new Map();
    rep.variants.forEach(function (v, i) { idx.hashes.set(v.evidence_sha256, i + 1); });
    const claims = claimsOf(rep);
    const claimRefs = {};
    claims.forEach(function (x) { claimRefs[x.id] = x.refs; });
    const ctx = { doc: doc, rep: rep, idx: idx, claims: claims, claimRefs: claimRefs, refIndex: evidenceIndex(rep) };
    const hd = rep.header;
    const art = h(doc, "article", { class: "rp-report", id: "rp-report", tabindex: "-1", "aria-label": "Research findings report, case " + hd.case_id + ", run " + hd.run_id });
    art.appendChild(h(doc, "div", { class: "rp-notice", role: "note", "aria-label": "Research use only notice" },
      hd.ruo_notice.split("\n\n").map(function (para1, i) { return h(doc, "p", { class: i === 0 ? "rp-notice-first" : "rp-notice-p", text: para1 }); })));
    art.appendChild(h(doc, "p", { class: "rp-identity" }, "Case ", h(doc, "strong", { text: hd.case_id }), ", run ", h(doc, "strong", { text: hd.run_id }), ", knowledge as of ", h(doc, "strong", { text: hd.knowledge_asof }),
      ", assembled ", hd.assembled_at, "."));
    if (isStr(rep._label)) art.appendChild(h(doc, "p", { class: "rp-label", role: "note" }, h(doc, "strong", { text: "Label in the file: " }), rep._label));
    art.appendChild(h(doc, "nav", { class: "rp-toc", "aria-label": "Report sections" }, h(doc, "ol", null,
      SECTION_TITLES.map(function (t, i) { return h(doc, "li", null, h(doc, "a", { href: "#rp-sec-" + (i + 1) + "-h", text: t })); }))));
    [renderRunStatus, renderLimits, renderCoverage, renderVariants, renderReview, renderReading, renderVersions, renderProvenance].forEach(function (f) { art.appendChild(f(ctx)); });
    return art;
  }

  function renderChecks(doc, rep) {
    const ul = h(doc, "ul", { class: "rp-checks" });
    viewerChecks(rep).forEach(function (x) {
      ul.appendChild(h(doc, "li", null, tag(doc, x.state, x.state === "pass" ? "Passed" : "Note"), " ", h(doc, "span", { text: x.text })));
    });
    return ul;
  }

  function renderRefusal(doc, errors) {
    const box = h(doc, "div", { class: "rp-refusal", role: "alert" });
    box.appendChild(h(doc, "h2", { id: "rp-refusal-h", tabindex: "-1", text: "Report not shown" }));
    box.appendChild(para(doc, "The viewer checks a report before it shows any of it, and a report that fails a check is not shown at all. " + plural(errors.length, "problem", "problems") + " found."));
    const ul = h(doc, "ul", { class: "rp-problems" });
    errors.slice(0, 20).forEach(function (e) {
      ul.appendChild(h(doc, "li", null, tag(doc, "refused", e.code), " ", h(doc, "span", { class: "rp-mono", text: e.pointer || "(whole file)" }), " ", e.message));
    });
    box.appendChild(ul);
    if (errors.length > 20) box.appendChild(para(doc, "And " + (errors.length - 20) + " more."));
    return box;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // The page

  function initPage(doc, data, env) {
    env = env || {};
    const win = env.win || doc.defaultView || root;
    const body = doc.getElementById("rp-body");
    const checks = doc.getElementById("rp-checks");
    const live = doc.getElementById("rp-live");
    const source = doc.getElementById("rp-source");
    const fileInput = doc.getElementById("rp-file");
    const resetBtn = doc.getElementById("rp-reset");
    const openStatus = doc.getElementById("rp-open-status");
    const printHead = doc.getElementById("rp-printhead");
    if (!body) return { ok: false, errors: ["the page has no report area"] };
    const state = { shown: null, source: "none" };

    function say(text) { if (live) { live.textContent = ""; live.textContent = text; } }
    function setSource(text) { if (source) source.textContent = text; }
    function setPrint(rep) {
      if (!printHead) return;
      const first = rep ? rep.header.ruo_notice.split("\n\n")[0] : NOTICE_START;
      printHead.textContent = first + ". Research findings report" + (rep ? ", case " + rep.header.case_id + ", run " + rep.header.run_id : "") + ". Not for clinical use. Not a medical device. Not for diagnosis.";
    }
    function refuse(errors, sourceText) {
      body.textContent = "";
      if (checks) checks.textContent = "";
      body.appendChild(renderRefusal(doc, errors));
      state.shown = null;
      setSource(sourceText);
      setPrint(null);
      say("Report not shown. " + plural(errors.length, "problem", "problems") + " found.");
      const hh = doc.getElementById("rp-refusal-h");
      if (hh && hh.focus) hh.focus();
      return { ok: false, errors: errors };
    }
    function show(rep, sourceText, moveFocus) {
      const v = validateReport(rep);
      if (!v.ok) return refuse(v.errors, sourceText);
      body.textContent = "";
      const art = renderReport(doc, rep);
      body.appendChild(art);
      if (checks) { checks.textContent = ""; checks.appendChild(renderChecks(doc, rep)); }
      state.shown = rep;
      setSource(sourceText);
      setPrint(rep);
      say("Report shown: case " + rep.header.case_id + ", " + SECTION_TITLES.length + " sections, " + claimsOf(rep).length + " claims.");
      if (moveFocus && art.focus) art.focus();
      return { ok: true, errors: [] };
    }
    function openText(text, bytes) {
      const parsed = parseReportText(text);
      const where = "Source: a file you opened (" + bytes + " bytes). This page cannot tell where its content came from. Nothing was uploaded or stored.";
      if (!parsed.ok) return refuse(parsed.errors, where);
      return show(parsed.report, where, true);
    }
    function status(text) { if (openStatus) openStatus.textContent = text; }

    if (fileInput) {
      fileInput.addEventListener("change", function () {
        const f = fileInput.files && fileInput.files[0];
        if (!f) return;
        if (f.size > MAX_FILE_BYTES) { status(""); refuse([{ code: "SIZE", pointer: "", message: "The file is larger than " + MAX_FILE_BYTES + " bytes, so it is not opened." }], "Source: a file you opened (not read)."); fileInput.value = ""; return; }
        const FR = env.FileReader || win.FileReader;
        const reader = new FR();
        reader.onload = function () { status(""); openText(String(reader.result), f.size); fileInput.value = ""; };
        reader.onerror = function () { refuse([{ code: "JSON", pointer: "", message: "The file could not be read." }], "Source: a file you opened (not read)."); fileInput.value = ""; };
        reader.readAsText(f);
        status("Reading the file in this tab.");
      });
    }
    if (resetBtn) resetBtn.addEventListener("click", function () { show(data, "Source: the embedded SYNTHETIC example report.", true); });
    body.addEventListener("click", function (ev) {
      let a = ev.target;
      while (a && a !== body && !(a.tagName === "A" && a.getAttribute("href"))) a = a.parentNode;
      if (!a || a === body) return;
      const href = a.getAttribute("href");
      if (href.charAt(0) !== "#") return;
      const target = doc.getElementById(href.slice(1));
      if (!target) return;
      ev.preventDefault();
      target.focus();
    });

    const first = show(data, "Source: the embedded SYNTHETIC example report.", false);
    return { ok: first.ok, errors: first.errors, show: show, openText: openText, state: state, say: say };
  }

  function boot() {
    const doc = root.document;
    if (!doc || !doc.getElementById("rp-body") || !root.GenoarchReportData) return null;
    return initPage(doc, root.GenoarchReportData, { win: root });
  }
  if (typeof document !== "undefined" && root.document === document && !root.GenoarchReportViewNoBoot) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
  }

  return {
    SECTION_TITLES: SECTION_TITLES, FIXED_IDS: FIXED_IDS, TOP_KEYS: TOP_KEYS, MAX_FILE_BYTES: MAX_FILE_BYTES, REVIEW_WORDS: REVIEW_WORDS, VERDICT_WORDS: VERDICT_WORDS,
    COVERAGE_WORDS: COVERAGE_WORDS, validateReport: validateReport, parseReportText: parseReportText, lintText: lintText, resolveRef: resolveRef, measuredText: measuredText,
    buildIndex: buildIndex, claimsOf: claimsOf, evidenceIndex: evidenceIndex, viewerChecks: viewerChecks, renderReport: renderReport, renderRefusal: renderRefusal, initPage: initPage
  };
});
