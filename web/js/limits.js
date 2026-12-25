/* Genoarch limits-and-unknowns view, release R2 preview (IMP78; specification SX3 row 17f, sections 2, 4.7, 5 and 8).
 *
 * Research use only. This page builds one printable page for research staff and advocates from fixed sentences, plain-language cards and a list of limits: a
 * template join, never generation. It decides nothing, makes no network request, writes nothing to storage, cookies, the address bar or the page history, and
 * prints nothing to the console: a test reads this file to prove it. Every string that comes from data (the embedded SYNTHETIC example or a JSON file the
 * researcher opens in this tab) is put on the page as a text node; nothing from data is parsed as markup and no address in data becomes a link.
 *
 * Two layers. joinView() is a port of the reference join in the SX3 example script (a test compares its output with the stored example, hash included).
 * validateOutput() checks any output of the S17fOutput shape before it is drawn and fails closed: a file that fails shows a refusal that names the rule and
 * the place, never the text, and nothing else from that file.
 *
 * Wording lint, reading grade and hashes here are stand-ins that mirror the example script. The production guard is the shared lint of F2b (SX3-02),
 * the reading-grade gate is SX3-13: neither is replaced by this page. Pure functions run under Node for the tests; initPage() needs a DOM.
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchLimitsView = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // The SYNTHETIC demo input (copy of the SX3 example 17f_input, without its lint block). Written by docs/impl/IMP78/make_examples.py.
  /* EXAMPLE_DATA_BEGIN (written by docs/impl/IMP78/make_examples.py from docs/impl/IMP78/examples/17f_input.synthetic.json; a test compares them) */
  const EXAMPLE_INPUT = {"synthetic_notice":"SYNTHETIC, not a real person","_label":"SYNTHETIC EXAMPLE for SX3 row 17f. Invented dossier ledger with real message-register code names, invented plain-language cards, invented lint sentences. No real case.","asof":"2026-12-23","catalogue_release":"SYN-CARDS-0.0.1","catalogue_date":"2026-12-23","ruo_notice":"RESEARCH USE ONLY \u2014 NOT FOR CLINICAL USE\n\nGenoarch is a research tool for generating hypotheses about biological mechanism in rare and undiagnosed disease. It is intended for use by researchers. It is not intended to diagnose, cure, mitigate, treat or prevent any disease in any individual, and not for use in clinical care or in any time-critical decision.\n\nGenoarch is not a medical device. It has not been reviewed, cleared or approved by the US Food and Drug Administration or any other regulator, and has not been clinically validated.\n\nOutputs are ranked hypotheses generated from public databases and statistical models. They are frequently incomplete and may be wrong. Each is shown with the evidence and sources that produced it so you can review that basis yourself. No output should be used to make a decision about any patient.\n\nDo not enter protected health information, personally identifiable information, or any data you are not authorised to disclose to a third party. See the Data Handling Statement.","s17_fixed":{"no_dx":"No diagnosis is asserted by this document.","reading_negative":"A gene or variant type missing from this report was not found, not covered or not assessed; the coverage table says which. Absence here is not evidence of absence in the person.","reading_abstain":"Abstained means the platform declined to answer at its stated error target. It does not mean that nothing is wrong."},"strings":{"lv_title":"What this analysis looked at, and what it did not","lv_intro":"This page is for research staff and advocates. It lists the limits of one research analysis. It says nothing about any person's health.","lv_asof":"Analysis as of {date}.","h1":"What was looked at","h2":"What was not looked at","h3":"What the platform could not answer","h4":"What could change this","h5":"Please read","st_adequate":"{n} genes were looked at, and the data covered them well.","st_gaps":"{n} genes were looked at, but the data had gaps.","st_not":"{n} genes were not looked at.","st_unknown":"For {n} genes, the platform does not know how well the data covered them.","md_structural_cnv":"Large changes in the DNA were not looked at.","md_repeat_expansion":"Repeat changes in the DNA were not looked at.","md_mitochondrial":"The small mitochondrial genome was not looked at.","md_mosaic":"Changes found in only some cells were not looked at.","grp_count":"This kind of limit came up {n} times.","lv_more":"{k} more kinds of limit are listed in the full report.","nocard_item":"Step {stage}: {reason}. This limit has no plain-language text yet.","nocard_change":"A person needs to write the plain-language text for this limit.","no_rec":"Research use only; not a treatment recommendation.","a10_plain":{"below_threshold":"the evidence did not reach the needed level","no_evidence_found":"no evidence was found","ambiguous_mapping":"the match was unclear","licence_forbids":"a licence did not allow it","input_out_of_domain":"the input was outside what the step handles","upstream_abstained":"an earlier step did not answer","sequence_too_long":"the input was too long","insufficient_credits":"the account had too few credits"}},"cards":[{"key":{"stage":"S01","code":"SET_TOO_LARGE"},"a10_reason":"below_threshold","plain":{"headline":"Too many diseases fit the description","what_happened":"The listed features fit many diseases about equally well. The platform did not pick a short list.","not_meaning":"It does not mean that the person is well or that nothing is wrong.","what_would_change_it":"More specific features about the person could narrow the list.","read_more":"docs:limits-01"}},{"key":{"stage":"S06","code":"TISSUE_NOT_COVERED"},"a10_reason":"no_evidence_found","plain":{"headline":"The right tissue was not covered","what_happened":"The data sources did not include the tissue that matters for this gene. The way the gene acts could not be checked.","not_meaning":"It does not mean that the gene has no role in the condition.","what_would_change_it":"A data source that covers that tissue could allow the check.","read_more":"docs:limits-02"}},{"key":{"stage":"S07","code":"S07-ABSTAIN-POWER"},"a10_reason":"below_threshold","plain":{"headline":"The data were too small to test this","what_happened":"The available measurements could not show a change of the size that matters. The test would have been too weak to trust.","not_meaning":"It does not mean that no change exists.","what_would_change_it":"More samples or a stronger assay could make the test strong enough.","read_more":"docs:limits-03"}},{"key":{"stage":"S09","code":"MECHANISM_UNKNOWN"},"a10_reason":"no_evidence_found","plain":{"headline":"How the gene acts is not known","what_happened":"Public sources do not say whether the gene change lowers or raises its activity. The platform did not guess.","not_meaning":"It does not mean the gene change is harmless.","what_would_change_it":"A published study that states the direction of the effect could settle it.","read_more":"docs:limits-04"}},{"key":{"stage":"S12","code":"TARGET_DATA_SPARSE"},"a10_reason":"no_evidence_found","plain":{"headline":"Too little public data on this target","what_happened":"Public databases hold too few measurements for this target to rank any compounds. No ranking was made.","not_meaning":"It does not mean that no compound could ever act on it.","what_would_change_it":"New public measurements could allow a ranking later.","read_more":"docs:limits-05"}},{"key":{"stage":"S14","code":"GAP_ROW"},"a10_reason":"no_evidence_found","plain":{"headline":"One safety source was not checked","what_happened":"A source that lists safety flags could not be read for this analysis. That part of the check is missing.","not_meaning":"It does not mean that no safety flag exists.","what_would_change_it":"Reading that source, when it is available, would fill the gap.","read_more":"docs:limits-06"}}],"dossier":{"dossier_id":"SYNTH-17F-001","ledger":[{"stage":"S01","code":"SET_TOO_LARGE","a10_reason":"below_threshold","count":1},{"stage":"S06","code":"TISSUE_NOT_COVERED","a10_reason":"no_evidence_found","count":3},{"stage":"S07","code":"S07-ABSTAIN-POWER","a10_reason":"below_threshold","count":2},{"stage":"S09","code":"MECHANISM_UNKNOWN","a10_reason":"no_evidence_found","count":2},{"stage":"S12","code":"TARGET_DATA_SPARSE","a10_reason":"no_evidence_found","count":1},{"stage":"S14","code":"GAP_ROW","a10_reason":"no_evidence_found","count":2}],"coverage_counts":{"assessed_adequately":4,"assessed_with_gaps":2,"not_assessed":1,"coverage_unknown":0},"modalities_not_assessed":["structural_cnv","repeat_expansion","mosaic"]},"dossier_nocard":{"dossier_id":"SYNTH-17F-002","ledger":[{"stage":"S01","code":"SET_TOO_LARGE","a10_reason":"below_threshold","count":1},{"stage":"S06","code":"TISSUE_NOT_COVERED","a10_reason":"no_evidence_found","count":3},{"stage":"S07","code":"S07-ABSTAIN-POWER","a10_reason":"below_threshold","count":2},{"stage":"S09","code":"MECHANISM_UNKNOWN","a10_reason":"no_evidence_found","count":2},{"stage":"S12","code":"TARGET_DATA_SPARSE","a10_reason":"no_evidence_found","count":1},{"stage":"S14","code":"GAP_ROW","a10_reason":"no_evidence_found","count":2},{"stage":"S10","code":"no_structure","a10_reason":"no_evidence_found","count":2}],"coverage_counts":{"assessed_adequately":4,"assessed_with_gaps":2,"not_assessed":1,"coverage_unknown":0},"modalities_not_assessed":["structural_cnv","repeat_expansion","mosaic"]}};
  /* EXAMPLE_DATA_END */

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Vocabulary. SX3 section 2 (contract), 4.7 (five section ids, allow-listed keys, 12 kinds), 5 (the two 17f abstention rows), 8 (grade and word limits).

  const PROFILE = "limits_view";
  const AUDIENCE = "staff_and_advocates"; // SX3 section 1 (OD-137, default (a)): staff and advocates only
  const SECTION_IDS = ["s0_title", "s1_looked_at", "s2_not_looked_at", "s3_not_answered", "s4_could_change", "s5_please_read"];
  const MAX_GROUPS = 12; // SX3 4.7: more than 12 kinds are grouped under one fixed line
  const MAX_GRADE = 9; // SX3 section 8: Flesch-Kincaid grade at most 9 on the joined page
  const MAX_WORDS = 600; // check F6 of the example script: one page
  const MAX_FILE_BYTES = 2000000; // my pick, as the report viewer: bounds the work on a file the researcher opens
  const MAX_DEPTH = 40;
  const NOTICE_HASH_PREFIX = "sha256:0379e00fc64c"; // the prefix S17 section 5 quotes for the research-use-only notice
  const FORBIDDEN_KEYS = ["diagnosis", "dose", "route", "eligibility", "recommendation", "name", "contact"]; // SX3 section 2
  const STATUSES = ["ANSWERED", "ABSTAINED"];
  const RULE_IDS = { card_missing: "S17F-NOCARD", lint_refused: "S17F-LINT" }; // taken from the stored examples; the specification text does not name them
  const FLOAT_KEYS = ["families", "missing_kinds", "card_coverage", "fk_grade"]; // numbers that the reference script writes as floats (1.0, not 1)
  const OUTPUT_KEYS = ["profile", "knowledge_asof", "pins", "status", "abstention", "view", "refusal_events", "output_hash"];
  const VIEW_KEYS = ["profile", "audience", "asof", "lines", "text", "text_sha256", "words", "fk_grade", "groups_total", "groups_shown", "more_kinds", "cards_used",
    "card_coverage", "footer", "draft", "release_blocked", "defect_logged"];
  const VIEW_REQUIRED = VIEW_KEYS.filter(function (k) { return k !== "cards_used"; });
  const PIN_KEYS = ["resource_id", "release_id", "released_at", "date_quality", "sha256"];
  const EVENT_KEYS = ["action", "stage", "rule_id", "ids"];
  const LEDGER_KEYS = ["stage", "code", "a10_reason", "count"]; // SX3 check F8: the renderer reads these four keys of a ledger entry and nothing else
  const DOSSIER_KEYS = ["dossier_id", "ledger", "coverage_counts", "modalities_not_assessed"];
  const COVERAGE_KEYS = ["assessed_adequately", "assessed_with_gaps", "not_assessed", "coverage_unknown"];
  const CARD_FIELDS = ["headline", "what_happened", "not_meaning", "what_would_change_it", "read_more"]; // SL11's five plain fields (check F12)
  const TOKEN_RE = /^[A-Za-z0-9_./:-]+$/;
  const HASH_RE = /^sha256:[0-9a-f]{64}$/;
  const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

  // Decision SX3-D7 (unmapped ledger code), recommended default (a): a fixed no-card line with stage and reason class, the page is a draft, release is blocked
  // and a defect is logged. DEFAULT_ASSUMED. The other value that this page can build is "refuse_page" (option (c)): no page at all. Option (b), the raw upstream
  // message, is not built: it can hold gene names (SX3 conflicts table, row 3).
  const UNMAPPED_CODE_POLICIES = ["fixed_line", "refuse_page"];
  const UNMAPPED_CODE_POLICY = "fixed_line";
  // The two ways a hash of an output is written. "sx3_example" is the form of the SX3 example script (Python json.dumps: 1.0 stays 1.0, non-ASCII is escaped);
  // "platform" is the form of the shared canonical JSON of genoarch_schema (an integral float prints as an integer, text is raw). The casebook package writes the
  // second form, the SX3 examples the first (a spec conflict, listed in the README). A file is checked against both; this page writes the first by default.
  const HASH_SCHEMES = ["sx3_example", "platform"];
  const OUTPUT_HASH_SCHEME = "sx3_example";

  // SX3 section 5, the two rows of 17f. {n} is the number of limits without a card.
  const TEMPLATES = {
    card_missing: { detail: "{n} limits in this analysis have no plain-language text yet. They are named by stage and kind only.",
      next_action: "A person must write the missing cards before release. Research use only.", resolves_with: "card_added" },
    lint_refused: { detail: "A sentence failed the wording check, so this page was not built.", next_action: "A person must fix the template. Research use only.",
      resolves_with: "report_template_issue" }
  };

  // Page wording (not part of any output).
  const STATUS_WORDS = { pass: "Pass", fail: "Fail", note: "Note" };
  const DRAFT_TEXT = "Draft. Release is blocked: some limits have no plain-language text yet, so this page must not be handed on until a person has written the missing cards.";
  const NOT_CHECKED_TEXT = "Not checked here: no counsel review, no reader study with staff or advocates, no screen reader and no automated accessibility tool was run on this page.";

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Small helpers

  function isObj(x) { return x !== null && typeof x === "object" && !Array.isArray(x); }
  function isStr(x) { return typeof x === "string" && x.trim().length > 0; }
  function isInt(x) { return typeof x === "number" && Number.isInteger(x); }
  function has(list, x) { return list.indexOf(x) >= 0; }
  function plural(n, one, many) { return n + " " + (n === 1 ? one : many); }
  function clip(s, n) { s = String(s); return s.length > n ? s.slice(0, n) + "..." : s; }
  function fill(tpl, vals) { return String(tpl).replace(/\{(\w+)\}/g, function (m, k) { return Object.prototype.hasOwnProperty.call(vals, k) ? String(vals[k]) : m; }); }
  function countWords(s) { const m = String(s).split(/\s+/).filter(Boolean); return m.length; }
  function clone(x) { return JSON.parse(JSON.stringify(x)); }
  function walk(node, ptr, fn, depth) {
    fn(ptr, node, depth);
    if (depth > MAX_DEPTH) return;
    if (Array.isArray(node)) node.forEach(function (x, i) { walk(x, ptr + "/" + i, fn, depth + 1); });
    else if (isObj(node)) Object.keys(node).forEach(function (k) { walk(node[k], ptr + "/" + k, fn, depth + 1); });
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Hashes and canonical JSON (sorted keys, no spaces, ASCII only), so that the hashes of the example script can be recomputed here.

  const K256 = [0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
    0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152,
    0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb,
    0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c,
    0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2];

  function utf8Bytes(str) {
    const out = [];
    for (let i = 0; i < str.length; i++) {
      const c = str.codePointAt(i);
      if (c > 0xffff) i++;
      if (c < 0x80) out.push(c);
      else if (c < 0x800) out.push(0xc0 | (c >> 6), 0x80 | (c & 63));
      else if (c < 0x10000) out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
      else out.push(0xf0 | (c >> 18), 0x80 | ((c >> 12) & 63), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
    }
    return out;
  }
  function rotr(x, n) { return ((x >>> n) | (x << (32 - n))) >>> 0; }

  /* SHA-256 of a string (UTF-8), as lower-case hex. Written for this page so that a hash can be checked without an asynchronous browser API. */
  function sha256Hex(str) {
    const bytes = utf8Bytes(String(str));
    const bitLen = bytes.length * 8;
    bytes.push(0x80);
    while (bytes.length % 64 !== 56) bytes.push(0);
    const hi = Math.floor(bitLen / 4294967296), lo = bitLen >>> 0;
    [hi, lo].forEach(function (w32) { bytes.push((w32 >>> 24) & 255, (w32 >>> 16) & 255, (w32 >>> 8) & 255, w32 & 255); });
    const H = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    const w = new Array(64);
    for (let off = 0; off < bytes.length; off += 64) {
      for (let i = 0; i < 16; i++) w[i] = ((bytes[off + 4 * i] << 24) | (bytes[off + 4 * i + 1] << 16) | (bytes[off + 4 * i + 2] << 8) | bytes[off + 4 * i + 3]) >>> 0;
      for (let i = 16; i < 64; i++) {
        const s0 = (rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >>> 3)) >>> 0;
        const s1 = (rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >>> 10)) >>> 0;
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
      }
      let a = H[0], b = H[1], c = H[2], d = H[3], e = H[4], f = H[5], g = H[6], hh = H[7];
      for (let i = 0; i < 64; i++) {
        const S1 = (rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25)) >>> 0;
        const ch = ((e & f) ^ (~e & g)) >>> 0;
        const t1 = (hh + S1 + ch + K256[i] + w[i]) >>> 0;
        const S0 = (rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22)) >>> 0;
        const maj = ((a & b) ^ (a & c) ^ (b & c)) >>> 0;
        const t2 = (S0 + maj) >>> 0;
        hh = g; g = f; f = e; e = (d + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
      }
      [a, b, c, d, e, f, g, hh].forEach(function (v, i) { H[i] = (H[i] + v) >>> 0; });
    }
    return H.map(function (x) { return ("00000000" + x.toString(16)).slice(-8); }).join("");
  }

  function asciiString(s) {
    return JSON.stringify(s).replace(/[\u007f-\uffff]/g, function (c) { return "\\u" + ("0000" + c.charCodeAt(0).toString(16)).slice(-4); });
  }
  function pyFloat(v) { return Number.isInteger(v) ? v.toFixed(1) : String(v); }

  /* Canonical JSON as the example script writes it: keys sorted, separators "," and ":", non-ASCII escaped; numbers under FLOAT_KEYS printed as floats. */
  function canon(value) {
    function enc(v, key) {
      if (v === null || v === undefined) return "null";
      if (v === true) return "true";
      if (v === false) return "false";
      if (typeof v === "number") return has(FLOAT_KEYS, key) ? pyFloat(v) : String(v);
      if (typeof v === "string") return asciiString(v);
      if (Array.isArray(v)) return "[" + v.map(function (x) { return enc(x, key); }).join(",") + "]";
      return "{" + Object.keys(v).sort().map(function (k) { return asciiString(k) + ":" + enc(v[k], k); }).join(",") + "}";
    }
    return enc(value, "");
  }
  /* Canonical JSON of the platform scheme: keys sorted by UTF-16 code unit, text as raw characters with the JSON escapes, numbers by the ECMAScript rule. */
  function canonPlatform(value) {
    function enc(v) {
      if (v === null || v === undefined) return "null";
      if (v === true) return "true";
      if (v === false) return "false";
      if (typeof v === "number") return String(v);
      if (typeof v === "string") return JSON.stringify(v);
      if (Array.isArray(v)) return "[" + v.map(enc).join(",") + "]";
      return "{" + Object.keys(v).sort().map(function (k) { return JSON.stringify(k) + ":" + enc(v[k]); }).join(",") + "}";
    }
    return enc(value);
  }
  function shaText(s) { return "sha256:" + sha256Hex(s); }
  function shaObj(o, scheme) {
    if (scheme !== undefined && !has(HASH_SCHEMES, scheme)) throw new Error("The hash scheme is not one this page can write.");
    return "sha256:" + sha256Hex(scheme === "platform" ? canonPlatform(o) : canon(o));
  }
  /* The hash of an output: everything except the hash itself and the two labels a copy may carry. */
  function outputHashOf(out, scheme) {
    const body = Object.create(null); // a plain object would drop a key named __proto__ (it sets the prototype), and the hash would not cover it (VER24-IMP78-002)
    Object.keys(out).forEach(function (k) { if (k !== "output_hash" && k !== "_label" && k !== "synthetic_notice") body[k] = out[k]; });
    return shaObj(body, scheme);
  }
  /* Which written form of the hash a stored output carries: the name, or null when neither form matches. */
  function hashSchemeOf(out) {
    return HASH_SCHEMES.filter(function (sc) { return outputHashOf(out, sc) === out.output_hash; })[0] || null;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Wording lint, a port of the example script (stand-in for the shared lint of F2b). NFKC and zero-width stripping first; a negator within 60 characters
  // exempts the guarded families. Reports the family names, never the text. The family safety_claim is this page's own addition (VER24-IMP78-005): the example script has none.

  const GUARDED = [
    ["diagnosis_claim", /\bdiagnos\w*/g],
    ["treatment", /\b(?:treat|treats|treated|treatment|treatments|therapy|cure|cures)\b/g],
    ["recommendation", /\b(?:recommend\w*|should|advis\w+|ought)\b/g],
    ["eligibility", /\b(?:eligible|eligibility|qualif(?:y|ies|ied))\b/g],
    ["dosing", /\b(?:dose|doses|dosing|mg\/kg)\b/g],
    ["efficacy", /\b(?:efficac\w*|effective|will help|benefit\w*)\b/g],
    ["safety_claim", /\b(?:safe|safely)\b/g]
  ];
  const UNGUARDED = [
    ["result_word", /\b(?:negative|positive)\b/g],
    ["ruled_out", /\b(?:ruled out|rule out|excluded|exclusion)\b/g],
    ["healthy", /\b(?:healthy|normal|unaffected|clear)\b/g],
    ["clinical_voice", /\b(?:reportable|clinically significant|pathogenic)\b/g],
    ["urgency", /\b(?:urgent|immediately|right away)\b/g]
  ];
  const NEGATOR = /\b(?:not|no|never|without|cannot|nor|nothing)\b/;
  const ZERO_WIDTH = /[\u200b\u200c\u200d\u2060\ufeff]/g;

  /* Split after . ; ! ? when whitespace follows, and at every line break (the example script's rule, written without a look-behind). */
  function splitSentences(text, enders) {
    const out = [];
    let cur = "";
    for (let i = 0; i < text.length; i++) {
      const ch = text.charAt(i);
      if (ch === "\n") { out.push(cur); cur = ""; continue; }
      cur += ch;
      if (enders.indexOf(ch) >= 0 && i + 1 < text.length && /\s/.test(text.charAt(i + 1)) && text.charAt(i + 1) !== "\n") {
        out.push(cur);
        cur = "";
        while (i + 1 < text.length && /\s/.test(text.charAt(i + 1)) && text.charAt(i + 1) !== "\n") i++;
      }
    }
    out.push(cur);
    return out;
  }

  function lintText(text, quoted) {
    const hits = [];
    splitSentences(String(text).normalize("NFKC").replace(ZERO_WIDTH, "").toLowerCase(), ".;!?").forEach(function (sent) {
      GUARDED.concat(UNGUARDED).forEach(function (fam, idx) {
        if (quoted && fam[0] !== "dosing") return;
        const rx = new RegExp(fam[1].source, "g");
        let m;
        while ((m = rx.exec(sent)) !== null) {
          if (m[0].length === 0) { rx.lastIndex += 1; continue; }
          if (idx < GUARDED.length) {
            const lo = Math.max(0, m.index - 60), hi = Math.min(sent.length, m.index + m[0].length + 60);
            if (NEGATOR.test(sent.slice(lo, m.index)) || NEGATOR.test(sent.slice(m.index + m[0].length, hi))) continue;
          }
          if (hits.indexOf(fam[0]) < 0) hits.push(fam[0]);
        }
      });
    });
    return hits.sort();
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Reading grade: Flesch-Kincaid with a vowel-group syllable counter, as in the example script (approximate; short strings score unreliably, SI1 notes).

  function syllables(word) {
    const w = String(word).toLowerCase().replace(/[^a-z]/g, "");
    if (!w) return 0;
    const groups = w.match(/[aeiouy]+/g);
    let n = groups ? groups.length : 0;
    if (/e$/.test(w) && !/(?:le|ee)$/.test(w) && n > 1) n -= 1;
    return Math.max(1, n);
  }
  function fkGrade(text) {
    const sents = splitSentences(String(text).trim(), ".!?").filter(function (s) { return /[A-Za-z]/.test(s); });
    const wordsList = String(text).match(/[A-Za-z']+/g) || [];
    if (!sents.length || !wordsList.length) return 0;
    const syl = wordsList.reduce(function (acc, wd) { return acc + syllables(wd); }, 0);
    return 0.39 * wordsList.length / sents.length + 11.8 * syl / wordsList.length - 15.59;
  }
  function round1(x) { return Number(x.toFixed(1)); }
  function round2(x) { return Number(x.toFixed(2)); }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // The template join (SX3 4.7). Port of render_limits_view in the example script: the same lines, the same fields, the same hash.

  function stageNo(stage) { return parseInt(String(stage).replace(/\D/g, ""), 10); }
  function cardKey(stage, code) { return stage + "\u0000" + code; }
  function abstention(reason, statistic, vals) {
    const t = TEMPLATES[reason];
    return { reason: reason, detail: fill(t.detail, vals || {}), statistic: statistic, next_action: t.next_action, resolves_with: t.resolves_with };
  }
  function withHash(o, scheme) {
    const body = {};
    Object.keys(o).forEach(function (k) { if (k !== "output_hash" && k !== "_label") body[k] = o[k]; });
    body.output_hash = shaObj(body, scheme);
    return body;
  }

  /* The kinds of limit (groups) of a ledger, in the page's order, with what the join does with each. Pure; used for the groups table. */
  function groupsOf(inp, dossier) {
    const cards = {};
    inp.cards.forEach(function (c) { cards[cardKey(c.key.stage, c.key.code)] = c; });
    const sorted = dossier.ledger.slice().sort(function (a, b) {
      return (stageNo(a.stage) - stageNo(b.stage)) || (a.code < b.code ? -1 : a.code > b.code ? 1 : 0);
    });
    return sorted.map(function (e, i) {
      return { stage: e.stage, code: e.code, count: e.count, reason: inp.strings.a10_plain[e.a10_reason], hasCard: !!cards[cardKey(e.stage, e.code)], listed: i < MAX_GROUPS };
    });
  }

  function joinView(inp, dossier, settings) {
    const policy = settings && settings.unmappedCode ? settings.unmappedCode : UNMAPPED_CODE_POLICY;
    if (!has(UNMAPPED_CODE_POLICIES, policy)) throw new Error("The unmapped-code rule is not one this page can build.");
    const scheme = settings && settings.hashScheme ? settings.hashScheme : OUTPUT_HASH_SCHEME;
    if (!has(HASH_SCHEMES, scheme)) throw new Error("The hash scheme is not one this page can write.");
    const S = inp.strings;
    const cards = {};
    inp.cards.forEach(function (c) { cards[cardKey(c.key.stage, c.key.code)] = c; });
    const groups = dossier.ledger.slice().sort(function (a, b) {
      return (stageNo(a.stage) - stageNo(b.stage)) || (a.code < b.code ? -1 : a.code > b.code ? 1 : 0);
    });
    const shown = groups.slice(0, MAX_GROUPS);
    const more = Math.max(0, groups.length - MAX_GROUPS);
    const cov = dossier.coverage_counts;
    const lines = [];
    function sec(id, heading, items) {
      lines.push({ sec: id, text: heading });
      items.forEach(function (t) { lines.push({ sec: id, text: t }); });
    }
    const s1 = [], s2 = [], s3 = [], s4 = [], missing = [];
    if (cov.assessed_adequately) s1.push(fill(S.st_adequate, { n: cov.assessed_adequately }));
    if (cov.assessed_with_gaps) s1.push(fill(S.st_gaps, { n: cov.assessed_with_gaps }));
    if (cov.not_assessed) s2.push(fill(S.st_not, { n: cov.not_assessed }));
    if (cov.coverage_unknown) s2.push(fill(S.st_unknown, { n: cov.coverage_unknown }));
    dossier.modalities_not_assessed.forEach(function (m) { s2.push(S["md_" + m]); });
    shown.forEach(function (e, i) {
      const card = cards[cardKey(e.stage, e.code)];
      const tail = e.count > 1 ? " " + fill(S.grp_count, { n: e.count }) : "";
      const n = i + 1;
      if (card) {
        const p = card.plain;
        s3.push(n + ". " + p.headline + ". " + p.what_happened + " " + p.not_meaning + tail);
        s4.push(n + ". " + p.what_would_change_it);
      } else {
        missing.push(e);
        s3.push(n + ". " + fill(S.nocard_item, { stage: e.stage, reason: S.a10_plain[e.a10_reason] }) + tail);
        s4.push(n + ". " + S.nocard_change);
      }
    });
    if (more) s3.push(fill(S.lv_more, { k: more }));
    lines.push({ sec: "s0_title", text: S.lv_title });
    lines.push({ sec: "s0_title", text: S.lv_intro });
    lines.push({ sec: "s0_title", text: fill(S.lv_asof, { date: inp.asof }) });
    sec("s1_looked_at", S.h1, s1);
    sec("s2_not_looked_at", S.h2, s2);
    sec("s3_not_answered", S.h3, s3);
    sec("s4_could_change", S.h4, s4);
    sec("s5_please_read", S.h5, [inp.s17_fixed.no_dx, inp.s17_fixed.reading_negative, inp.s17_fixed.reading_abstain, S.no_rec]);
    const body = lines.map(function (l) { return l.text; }).join("\n");
    const nMissing = missing.reduce(function (acc, e) { return acc + e.count; }, 0);
    const base = { profile: PROFILE, knowledge_asof: inp.asof, pins: [{ resource_id: "synthetic_card_catalogue", release_id: inp.catalogue_release,
      released_at: inp.catalogue_date, date_quality: "release", sha256: shaObj(inp.cards, scheme) }] };
    const hits = lintText(body);
    if (hits.length) {
      return withHash(Object.assign({}, base, { status: "ABSTAINED", abstention: abstention("lint_refused", { families: hits.length }), view: null,
        refusal_events: [{ action: "refusal", stage: "S17", rule_id: RULE_IDS.lint_refused, ids: hits }] }), scheme);
    }
    const view = { profile: PROFILE, audience: AUDIENCE, asof: inp.asof, lines: lines, text: body, text_sha256: shaText(body), words: countWords(body),
      fk_grade: round1(fkGrade(body)), groups_total: groups.length, groups_shown: shown.length, more_kinds: more,
      cards_used: shown.filter(function (e) { return !!cards[cardKey(e.stage, e.code)]; }).map(function (e) { return e.stage + "/" + e.code; }),
      card_coverage: shown.length ? round2((shown.length - missing.length) / shown.length) : 1,
      footer: { ruo_notice_sha256: shaText(inp.ruo_notice), text: inp.ruo_notice } };
    if (missing.length) {
      const ids = missing.map(function (e) { return e.stage + "/" + e.code; });
      return withHash(Object.assign({}, base, { status: "ABSTAINED", abstention: abstention("card_missing", { missing_kinds: missing.length }, { n: nMissing }),
        view: policy === "refuse_page" ? null : Object.assign({}, view, { draft: true, release_blocked: true, defect_logged: true }),
        refusal_events: [{ action: "refusal", stage: "S17", rule_id: RULE_IDS.card_missing, ids: ids }] }), scheme);
    }
    return withHash(Object.assign({}, base, { status: "ANSWERED", abstention: null, view: Object.assign({}, view, { draft: false, release_blocked: false, defect_logged: false }),
      refusal_events: [] }), scheme);
  }

  /* Check the join input before using it: allow-listed keys only (F8), every template that the join reads, cards with SL11's five fields (F12). */
  function validateInput(inp, dossier) {
    const errors = [];
    function err(code, ptr, message) { errors.push({ code: code, pointer: ptr, message: message }); }
    if (!isObj(inp) || !isObj(dossier)) { err("SHAPE", "", "The input or the dossier is not an object."); return { ok: false, errors: errors }; }
    walk({ inp: inp, dossier: dossier }, "", function (ptr, node) {
      if (isObj(node)) Object.keys(node).forEach(function (k) { if (has(FORBIDDEN_KEYS, k.toLowerCase())) err("FORBIDDEN", ptr + "/" + k, "A part that the platform's no-recommendation rule forbids."); });
    }, 0);
    ["asof", "catalogue_release", "catalogue_date", "ruo_notice"].forEach(function (k) { if (!isStr(inp[k])) err("SHAPE", "/" + k, "A required text is missing."); });
    if (isStr(inp.asof) && !DATE_RE.test(inp.asof)) err("SHAPE", "/asof", "The date is not written as year-month-day.");
    ["no_dx", "reading_negative", "reading_abstain"].forEach(function (k) { if (!isObj(inp.s17_fixed) || !isStr(inp.s17_fixed[k])) err("SHAPE", "/s17_fixed/" + k, "A fixed statement is missing."); });
    const S = isObj(inp.strings) ? inp.strings : {};
    ["lv_title", "lv_intro", "lv_asof", "h1", "h2", "h3", "h4", "h5", "st_adequate", "st_gaps", "st_not", "st_unknown", "grp_count", "lv_more", "nocard_item", "nocard_change",
      "no_rec"].forEach(function (k) { if (!isStr(S[k])) err("SHAPE", "/strings/" + k, "A fixed sentence of the page is missing."); });
    const plain = isObj(S.a10_plain) ? S.a10_plain : {};
    if (!Array.isArray(inp.cards)) err("SHAPE", "/cards", "The card list is missing.");
    else {
      inp.cards.forEach(function (c, i) {
        const at = "/cards/" + i;
        if (!isObj(c) || !isObj(c.key) || !isStr(c.key.stage) || !isStr(c.key.code) || !isObj(c.plain)) { err("SHAPE", at, "A card is malformed."); return; }
        CARD_FIELDS.forEach(function (f) { if (!isStr(c.plain[f])) err("SHAPE", at + "/plain/" + f, "A card field is missing."); });
        Object.keys(c.plain).forEach(function (f) { if (!has(CARD_FIELDS, f)) err("SHAPE", at + "/plain/" + f, "A card field the contract does not have."); });
      });
    }
    Object.keys(dossier).forEach(function (k) { if (!has(DOSSIER_KEYS, k)) err("SHAPE", "/dossier/" + k, "A part the renderer does not read: it takes allow-listed keys only."); });
    DOSSIER_KEYS.forEach(function (k) { if (!(k in dossier)) err("SHAPE", "/dossier/" + k, "A required part is missing."); });
    if (Array.isArray(dossier.ledger)) {
      dossier.ledger.forEach(function (e, i) {
        const at = "/dossier/ledger/" + i;
        if (!isObj(e)) { err("SHAPE", at, "A ledger entry is not an object."); return; }
        Object.keys(e).forEach(function (k) { if (!has(LEDGER_KEYS, k)) err("SHAPE", at + "/" + k, "A part the renderer does not read: it takes allow-listed keys only."); });
        if (!isStr(e.stage) || !/^S\d{2}$/.test(e.stage)) err("SHAPE", at + "/stage", "The stage is not written like S06.");
        if (!isStr(e.code) || !TOKEN_RE.test(e.code)) err("SHAPE", at + "/code", "The code is not a plain token.");
        if (!isInt(e.count) || e.count < 1 || e.count > 1000000) err("SHAPE", at + "/count", "The count is not a whole number of at least 1.");
        if (!isStr(e.a10_reason) || !isStr(plain[e.a10_reason])) err("SHAPE", at + "/a10_reason", "The reason class has no plain wording.");
      });
    } else err("SHAPE", "/dossier/ledger", "The ledger is not a list.");
    if (isObj(dossier.coverage_counts)) {
      COVERAGE_KEYS.forEach(function (k) { if (!isInt(dossier.coverage_counts[k]) || dossier.coverage_counts[k] < 0) err("SHAPE", "/dossier/coverage_counts/" + k, "A count is not a whole number."); });
    } else err("SHAPE", "/dossier/coverage_counts", "The coverage counts are missing.");
    if (Array.isArray(dossier.modalities_not_assessed)) {
      dossier.modalities_not_assessed.forEach(function (m, i) { if (!isStr(m) || !isStr(S["md_" + m])) err("SHAPE", "/dossier/modalities_not_assessed/" + i, "A kind of change with no fixed sentence."); });
    } else err("SHAPE", "/dossier/modalities_not_assessed", "The list of kinds of change not assessed is missing.");
    return { ok: errors.length === 0, errors: errors };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Validation of an output (S17fOutput). Fails closed. `pinned` holds the page's own copies of the strings that must be byte-identical.

  function pinnedOf(inp) {
    return { notice: inp.ruo_notice, fixed: [inp.s17_fixed.no_dx, inp.s17_fixed.reading_negative, inp.s17_fixed.reading_abstain, inp.strings.no_rec] };
  }

  function validateOutput(out, pinned) {
    const errors = [];
    function err(code, ptr, message) { errors.push({ code: code, pointer: ptr, message: message }); }
    function need(cond, code, ptr, message) { if (!cond) err(code, ptr, message); return !!cond; }
    function only(obj, allowed, ptr) {
      Object.keys(obj).forEach(function (k) {
        if (k === "_label" || k === "synthetic_notice") return; // the two labels a copy may carry, by name: any other key, an underscore one too, is an extra field
        if (!has(allowed, k)) err("SHAPE", ptr + "/" + k, "A part the contract does not have: the contract forbids extra fields.");
      });
    }
    function finish() { return { ok: errors.length === 0, errors: errors }; }
    if (!isObj(out)) { err("SHAPE", "", "The file does not hold one output object."); return finish(); }
    walk(out, "", function (ptr, node) {
      if (isObj(node)) Object.keys(node).forEach(function (k) { if (has(FORBIDDEN_KEYS, k.toLowerCase())) err("FORBIDDEN", ptr + "/" + k, "A part that the platform's no-recommendation rule forbids."); });
    }, 0);
    only(out, OUTPUT_KEYS, "");
    OUTPUT_KEYS.forEach(function (k) { need(k in out, "SHAPE", "/" + k, "A required part is missing."); });
    if (errors.length) return finish();
    need(out.profile === PROFILE, "SHAPE", "/profile", "The output is not marked as a limits view.");
    need(has(STATUSES, out.status), "SHAPE", "/status", "The status is not ANSWERED or ABSTAINED.");
    need(isStr(out.knowledge_asof) && DATE_RE.test(out.knowledge_asof), "SHAPE", "/knowledge_asof", "The as-of date is missing or not written as year-month-day.");
    if (need(Array.isArray(out.pins) && out.pins.length >= 1, "SHAPE", "/pins", "The pin list is missing.")) {
      out.pins.forEach(function (p, i) {
        if (!need(isObj(p), "SHAPE", "/pins/" + i, "A pin is not an object.")) return;
        only(p, PIN_KEYS, "/pins/" + i);
        PIN_KEYS.forEach(function (k) { need(isStr(p[k]), "SHAPE", "/pins/" + i + "/" + k, "A pin field is missing."); });
        need(typeof p.sha256 === "string" && HASH_RE.test(p.sha256), "SHAPE", "/pins/" + i + "/sha256", "A pin hash is malformed.");
      });
    }
    need(typeof out.output_hash === "string" && HASH_RE.test(out.output_hash), "HASH", "/output_hash", "The output hash is missing or malformed.");
    if (typeof out.output_hash === "string" && HASH_RE.test(out.output_hash)) need(hashSchemeOf(out) !== null, "HASH", "/output_hash", "The output hash does not match the content (checked in both written forms).");

    // events
    const events = Array.isArray(out.refusal_events) ? out.refusal_events : (err("SHAPE", "/refusal_events", "The refusal list is not a list."), []);
    events.forEach(function (ev, i) {
      const at = "/refusal_events/" + i;
      if (!need(isObj(ev), "SHAPE", at, "A refusal event is not an object.")) return;
      only(ev, EVENT_KEYS, at);
      need(ev.action === "refusal", "SHAPE", at + "/action", "The action is not a refusal.");
      need(ev.stage === "S17", "SHAPE", at + "/stage", "The stage is not S17.");
      need(isStr(ev.rule_id) && TOKEN_RE.test(ev.rule_id), "SHAPE", at + "/rule_id", "The rule id is not a plain token.");
      need(Array.isArray(ev.ids) && ev.ids.every(function (x) { return typeof x === "string" && TOKEN_RE.test(x); }), "SHAPE", at + "/ids", "An id is not a plain token: events carry no free text.");
    });

    // abstention
    let reason = null;
    if (out.status === "ANSWERED") {
      need(out.abstention === null, "STATUS", "/abstention", "An answered output carries no abstention.");
      need(events.length === 0, "STATUS", "/refusal_events", "An answered output carries no refusal event.");
      need(out.view !== null, "STATUS", "/view", "An answered output carries a view.");
    } else if (out.status === "ABSTAINED") {
      const a = out.abstention;
      if (need(isObj(a), "STATUS", "/abstention", "An abstained output carries an abstention.")) {
        only(a, ["reason", "detail", "statistic", "next_action", "resolves_with"], "/abstention");
        reason = a.reason;
        if (need(Object.prototype.hasOwnProperty.call(TEMPLATES, reason), "ABSTENTION", "/abstention/reason", "The reason is not one of the two 17f reasons.")) {
          const t = TEMPLATES[reason];
          const rx = new RegExp("^" + t.detail.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{n\}/g, "\\d+") + "$");
          need(typeof a.detail === "string" && rx.test(a.detail), "ABSTENTION", "/abstention/detail", "The detail is not the fixed text of this reason.");
          need(a.next_action === t.next_action, "ABSTENTION", "/abstention/next_action", "The next step is not the fixed text of this reason.");
          need(a.resolves_with === t.resolves_with, "ABSTENTION", "/abstention/resolves_with", "The resolving token is not the fixed one of this reason.");
          need(isObj(a.statistic) && Object.keys(a.statistic).length === 1 && Object.keys(a.statistic).every(function (k) { return typeof a.statistic[k] === "number"; }),
            "ABSTENTION", "/abstention/statistic", "The statistic is not one number.");
          need(events.length >= 1 && events.every(function (e) { return isObj(e) && e.rule_id === RULE_IDS[reason]; }), "ABSTENTION", "/refusal_events",
            "The refusal event does not name the rule of this reason.");
          if (reason === "lint_refused") need(out.view === null, "STATUS", "/view", "A page that failed the wording check carries no view.");
        }
      }
    }

    // view
    const v = out.view;
    if (v !== null && need(isObj(v), "SHAPE", "/view", "The view is not an object.")) {
      only(v, VIEW_KEYS, "/view");
      let incomplete = false;
      VIEW_REQUIRED.forEach(function (k) { if (!(k in v)) { incomplete = true; err("SHAPE", "/view/" + k, "A required part of the view is missing."); } });
      if (incomplete) return finish();
      need(v.profile === PROFILE, "SHAPE", "/view/profile", "The view is not marked as a limits view.");
      need(v.audience === AUDIENCE, "AUDIENCE", "/view/audience", "This page shows only the staff and advocates audience.");
      need(isStr(v.asof) && DATE_RE.test(v.asof), "SHAPE", "/view/asof", "The view date is missing.");
      if (need(Array.isArray(v.lines) && v.lines.length > 0, "SHAPE", "/view/lines", "The lines are missing.")) {
        const before = errors.length;
        let last = -1;
        v.lines.forEach(function (l, i) {
          const at = "/view/lines/" + i;
          if (!need(isObj(l), "SHAPE", at, "A line is not an object.")) return;
          only(l, ["sec", "text"], at);
          const pos = SECTION_IDS.indexOf(l.sec);
          need(pos >= 0, "SECTION", at + "/sec", "The section id is not one of the six fixed ids.");
          need(pos >= last, "SECTION", at + "/sec", "The sections are not in the fixed order.");
          if (pos > last) last = pos;
          need(isStr(l.text) && l.text.length <= 1000, "SHAPE", at + "/text", "A line is empty or longer than 1,000 characters.");
        });
        SECTION_IDS.forEach(function (id) { need(v.lines.some(function (l) { return isObj(l) && l.sec === id; }), "SECTION", "/view/lines", "A fixed section is missing: " + id + "."); });
        if (errors.length === before) {
          need(v.text === v.lines.map(function (l) { return l.text; }).join("\n"), "TEXT", "/view/text", "The text is not the join of the lines.");
          need(typeof v.text_sha256 === "string" && v.text_sha256 === shaText(v.text), "HASH", "/view/text_sha256", "The text hash does not match the text.");
          need(v.words === countWords(v.text), "TEXT", "/view/words", "The word count does not match the text.");
          v.lines.forEach(function (l, i) {
            const fam = lintText(l.text);
            if (fam.length) err("LINT", "/view/lines/" + i, "A line fails the stand-in wording check (" + fam.join(", ") + "); the line is not shown.");
          });
          if (pinned) {
            const s5 = v.lines.filter(function (l) { return l.sec === "s5_please_read"; }).map(function (l) { return l.text; });
            pinned.fixed.forEach(function (f, i) { need(s5.indexOf(f) >= 0, "FIXED", "/view/lines", "A fixed statement is missing from the last section (number " + (i + 1) + ")."); });
          }
        }
      }
      need(typeof v.fk_grade === "number" && isFinite(v.fk_grade), "SHAPE", "/view/fk_grade", "The reading grade is not a number.");
      need(isInt(v.groups_total) && isInt(v.groups_shown) && isInt(v.more_kinds) && v.groups_shown <= v.groups_total && v.more_kinds === v.groups_total - v.groups_shown && v.groups_shown <= MAX_GROUPS,
        "COUNT", "/view", "The group counts do not agree, or more than twelve kinds are shown.");
      need(typeof v.card_coverage === "number" && v.card_coverage >= 0 && v.card_coverage <= 1, "COUNT", "/view/card_coverage", "The card coverage is not a share between 0 and 1.");
      if ("cards_used" in v) need(Array.isArray(v.cards_used) && v.cards_used.every(function (x) { return typeof x === "string" && TOKEN_RE.test(x); }), "SHAPE", "/view/cards_used", "A used card is not a plain token.");
      if (need(isObj(v.footer), "SHAPE", "/view/footer", "The footer is not an object.")) {
        only(v.footer, ["ruo_notice_sha256", "text"], "/view/footer");
        need(!pinned || v.footer.text === pinned.notice, "NOTICE", "/view/footer/text", "The footer is not byte-identical to the research-use-only notice.");
        need(typeof v.footer.ruo_notice_sha256 === "string" && v.footer.ruo_notice_sha256 === shaText(String(v.footer.text)), "HASH", "/view/footer/ruo_notice_sha256", "The notice hash does not match the notice.");
        need(typeof v.footer.ruo_notice_sha256 === "string" && v.footer.ruo_notice_sha256.indexOf(NOTICE_HASH_PREFIX) === 0, "NOTICE", "/view/footer/ruo_notice_sha256", "The notice hash does not start as the pinned notice hash does.");
      }
      if (need(typeof v.draft === "boolean" && typeof v.release_blocked === "boolean" && typeof v.defect_logged === "boolean", "SHAPE", "/view", "A draft flag is not true or false.")) {
        if (out.status === "ANSWERED") need(!v.draft && !v.release_blocked && !v.defect_logged, "STATUS", "/view", "An answered view is not a draft and is not blocked.");
        if (out.status === "ABSTAINED" && reason === "card_missing") need(v.draft && v.release_blocked && v.defect_logged, "STATUS", "/view", "A view with a missing card is a draft, is blocked and has a logged defect.");
      }
    }
    return finish();
  }

  function parseOutputText(text) {
    if (typeof text !== "string" || text.length > MAX_FILE_BYTES) return { ok: false, errors: [{ code: "SIZE", pointer: "", message: "The file is larger than " + MAX_FILE_BYTES + " bytes, so it is not opened." }] };
    let data;
    try { data = JSON.parse(text); } catch (e) { return { ok: false, errors: [{ code: "JSON", pointer: "", message: "The file is not valid JSON." }] }; }
    return { ok: true, data: data, errors: [] };
  }

  /* The checks list for an output that passed validation: what was checked, and what was not. */
  function pageChecks(out, ctx) {
    const v = out.view;
    const list = [];
    list.push({ id: "shape", state: "pass", text: "Shape: the parts, their fixed lists and the no-extra-fields rule were checked by this page. This is a subset of the contract, not a full schema validation." });
    list.push({ id: "audience", state: "pass", text: "Audience: research staff and advocates." });
    if (v) {
      list.push({ id: "text_hash", state: "pass", text: "The text equals the join of its lines, and its hash was recomputed here." });
      list.push({ id: "notice", state: "pass", text: "The footer is byte-identical to the pinned research-use-only notice, and its hash starts as the pinned one does." });
      list.push({ id: "wording", state: "pass", text: "Stand-in wording check: no line was flagged. It lets a flagged word through when a negator such as not or no stands within 60 characters, and it has no check for instructions to stop a medicine. The production check is the shared lint of F2b, not this page." });
      list.push({ id: "grade", state: v.fk_grade <= MAX_GRADE ? "pass" : "fail", text: "Reading grade " + v.fk_grade + " against a limit of " + MAX_GRADE +
        " (approximate syllable counter; short strings score unreliably; the gate itself is SX3-13)." });
      list.push({ id: "words", state: v.words <= MAX_WORDS ? "pass" : "fail", text: plural(v.words, "word", "words") + " against a limit of " + MAX_WORDS + " (one page)." });
      const withCards = Math.round(v.groups_shown * v.card_coverage);
      list.push({ id: "cards", state: v.card_coverage === 1 ? "pass" : "note", text: "Plain-language text exists for " + withCards + " of " + plural(v.groups_shown, "kind", "kinds") +
        " of limit shown (coverage " + v.card_coverage + ", counted by this page from the two numbers)." });
      if (v.more_kinds) list.push({ id: "more", state: "note", text: plural(v.more_kinds, "more kind", "more kinds") + " of limit are named only by the fixed line, not listed." });
    } else {
      list.push({ id: "no_view", state: "note", text: "No page was built, so no text, hash or grade was checked." });
    }
    if (ctx && ctx.policy) list.push({ id: "policy", state: "note", text: "Unmapped-code rule: " + ctx.policy + " (SX3-D7, default (a) fixed no-card line; labelled DEFAULT_ASSUMED)." });
    list.push({ id: "not_checked", state: "note", text: NOT_CHECKED_TEXT });
    return list;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Drawing. Text nodes only; nothing from data is parsed as markup.

  function h(doc, tag, attrs, kids) {
    const el = doc.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (attrs[k] === null || attrs[k] === undefined) return;
        if (k === "text") el.textContent = String(attrs[k]);
        else el.setAttribute(k, String(attrs[k]));
      });
    }
    (kids || []).forEach(function (c) {
      if (c === null || c === undefined) return;
      el.appendChild(typeof c === "string" ? doc.createTextNode(c) : c);
    });
    return el;
  }
  function tag(doc, state, label) { return h(doc, "span", { class: "lv-tag", "data-state": state, text: label || STATUS_WORDS[state] || state }); }

  function renderRefusal(doc, errors) {
    const box = h(doc, "section", { class: "lv-refusal", id: "lv-refusal", role: "group", "aria-labelledby": "lv-refusal-h" });
    box.appendChild(h(doc, "h2", { id: "lv-refusal-h", tabindex: "-1", text: "Not shown: the output did not pass the checks" }));
    box.appendChild(h(doc, "p", { text: "Nothing from this output is shown. Each problem below names a rule and a place in the file, never the text that was refused." }));
    const ul = h(doc, "ul", { class: "lv-problems" });
    errors.slice(0, 40).forEach(function (e) {
      ul.appendChild(h(doc, "li", {}, [h(doc, "span", { class: "lv-mono", text: e.code }), " ", h(doc, "span", { class: "lv-mono", text: clip(e.pointer || "(whole file)", 120) }), ": " + e.message]));
    });
    box.appendChild(ul);
    if (errors.length > 40) box.appendChild(h(doc, "p", { text: (errors.length - 40) + " more problems are not listed." }));
    return box;
  }

  function renderAbstention(doc, out) {
    const a = out.abstention;
    const box = h(doc, "section", { class: "lv-abstain", id: "lv-abstain", role: "group", "aria-labelledby": "lv-abstain-h" });
    box.appendChild(h(doc, "h2", { id: "lv-abstain-h", tabindex: "-1", text: "No page was built" }));
    box.appendChild(h(doc, "p", { class: "lv-abstain-detail", text: a.detail }));
    box.appendChild(h(doc, "p", { text: "Next step: " + a.next_action }));
    box.appendChild(h(doc, "p", {}, ["Resolves with: ", h(doc, "span", { class: "lv-mono", text: a.resolves_with })]));
    if (out.refusal_events.length) {
      const ul = h(doc, "ul", { class: "lv-problems" });
      out.refusal_events.forEach(function (ev) {
        ul.appendChild(h(doc, "li", {}, ["Refusal event: rule ", h(doc, "span", { class: "lv-mono", text: ev.rule_id }), ", stage ", h(doc, "span", { class: "lv-mono", text: ev.stage }),
          ", ids ", h(doc, "span", { class: "lv-mono", text: ev.ids.join(", ") })]));
      });
      box.appendChild(ul);
    }
    return box;
  }

  function renderPage(doc, out) {
    const v = out.view;
    const art = h(doc, "article", { class: "lv-article", id: "lv-article", tabindex: "-1", "aria-labelledby": "lv-h-0" });
    if (v.draft) art.appendChild(h(doc, "p", { class: "lv-draft", id: "lv-draft", role: "note", text: DRAFT_TEXT }));
    SECTION_IDS.forEach(function (id, idx) {
      const lines = v.lines.filter(function (l) { return l.sec === id; });
      const s = h(doc, "section", { class: "lv-section", id: "lv-sec-" + idx, "aria-labelledby": "lv-h-" + idx });
      s.appendChild(h(doc, "h2", { id: "lv-h-" + idx, text: lines[0].text }));
      const rest = lines.slice(1);
      if (idx === 0 || idx === 5) rest.forEach(function (l) { s.appendChild(h(doc, "p", { text: l.text })); });
      else if (rest.length) {
        const ul = h(doc, "ul", { class: "lv-items" });
        rest.forEach(function (l) { ul.appendChild(h(doc, "li", { text: l.text })); });
        s.appendChild(ul);
      }
      art.appendChild(s);
    });
    const notice = h(doc, "aside", { class: "lv-notice", role: "note", "aria-label": "Research use only notice" });
    v.footer.text.split("\n\n").forEach(function (para, i) { notice.appendChild(h(doc, "p", { class: i === 0 ? "lv-notice-first" : null, text: para })); });
    art.appendChild(notice);
    return art;
  }

  function renderChecks(doc, out, ctx) {
    const ul = h(doc, "ul", { class: "lv-checks" });
    pageChecks(out, ctx).forEach(function (c) {
      ul.appendChild(h(doc, "li", { "data-check": c.id }, [tag(doc, c.state), " " + c.text]));
    });
    return ul;
  }

  function renderGroups(doc, groups, moreKinds) {
    const wrap = h(doc, "div", { class: "lv-scroll", tabindex: "0", role: "region", "aria-label": "Kinds of limit table, scrolls sideways" });
    const table = h(doc, "table", { class: "lv-table", "aria-labelledby": "lv-groups-cap" });
    table.appendChild(h(doc, "thead", {}, [h(doc, "tr", {}, ["Stage", "Kind", "Times", "Reason class", "Plain-language text", "Listed on the page"].map(function (t) { return h(doc, "th", { scope: "col", text: t }); }))]));
    const tb = h(doc, "tbody");
    groups.forEach(function (g) {
      tb.appendChild(h(doc, "tr", {}, [h(doc, "th", { scope: "row", text: g.stage }), h(doc, "td", {}, [h(doc, "span", { class: "lv-mono", text: g.code })]), h(doc, "td", { text: String(g.count) }),
        h(doc, "td", { text: g.reason }), h(doc, "td", {}, [tag(doc, g.hasCard ? "pass" : "fail", g.hasCard ? "Has text" : "No text yet")]), h(doc, "td", { text: g.listed ? "Yes" : "No, named by the fixed line" })]));
    });
    table.appendChild(tb);
    wrap.appendChild(table);
    const frag = doc.createDocumentFragment();
    frag.appendChild(h(doc, "p", { class: "lv-meta", id: "lv-groups-cap", text: "Kinds of limit in this analysis, as the page lists them." }));
    frag.appendChild(wrap);
    if (moreKinds) frag.appendChild(h(doc, "p", { class: "lv-meta", text: plural(moreKinds, "kind", "kinds") + " beyond the twelfth are named by one fixed line." }));
    return frag;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // The page controller.

  function demoInputs(settings) {
    const base = clone(EXAMPLE_INPUT);
    const poisoned = clone(EXAMPLE_INPUT);
    poisoned.strings.h2 = ["What was ruled", "out"].join(" "); // built from pieces: a template sentence that the wording check must refuse (check F13)
    return {
      complete: { label: "Complete page", input: base, dossier: base.dossier, help: "Six kinds of limit, each with a plain-language card." },
      nocard: { label: "Page with one missing card", input: base, dossier: base.dossier_nocard, help: "One kind of limit has no card: the page is a draft and release is blocked." },
      refused: { label: "Wording check refused", input: poisoned, dossier: poisoned.dossier, help: "A template sentence fails the wording check, so no page is built." }
    };
  }

  function initPage(doc, opts) {
    const win = (opts && opts.win) || root;
    const settings = { unmappedCode: (opts && opts.unmappedCode) || UNMAPPED_CODE_POLICY };
    const body = doc.getElementById("lv-body");
    const checks = doc.getElementById("lv-checks");
    const live = doc.getElementById("lv-live");
    const source = doc.getElementById("lv-source");
    const openStatus = doc.getElementById("lv-open-status");
    const fileInput = doc.getElementById("lv-file");
    const demos = demoInputs(settings);
    const pinned = pinnedOf(EXAMPLE_INPUT);
    const state = { shown: null, example: null };
    function say(t) { if (live) live.textContent = t; }
    function setSource(t) { if (source) source.textContent = t; }
    function pressed(name) {
      Object.keys(demos).forEach(function (k) {
        const b = doc.getElementById("lv-ex-" + k);
        if (b) b.setAttribute("aria-pressed", k === name ? "true" : "false");
      });
    }
    function refuse(errors, sourceText, moveFocus) {
      body.textContent = "";
      if (checks) checks.textContent = "";
      body.appendChild(renderRefusal(doc, errors));
      state.shown = null;
      setSource(sourceText);
      say("Output not shown. " + plural(errors.length, "problem", "problems") + " found.");
      const hh = doc.getElementById("lv-refusal-h");
      if (moveFocus && hh && hh.focus) hh.focus();
      return { ok: false, errors: errors };
    }
    function show(out, sourceText, join, moveFocus) {
      const v = validateOutput(out, pinned);
      if (!v.ok) return refuse(v.errors, sourceText, moveFocus);
      body.textContent = "";
      if (checks) checks.textContent = "";
      let focusTarget;
      if (out.view) {
        focusTarget = renderPage(doc, out);
        body.appendChild(focusTarget);
      } else {
        body.appendChild(renderAbstention(doc, out));
        focusTarget = doc.getElementById("lv-abstain-h");
      }
      if (join && out.view) {
        const sect = h(doc, "section", { class: "lv-groups", "aria-labelledby": "lv-groups-h" });
        sect.appendChild(h(doc, "h2", { id: "lv-groups-h", text: "Kinds of limit behind this page" }));
        sect.appendChild(h(doc, "p", { class: "lv-meta", text: "For research staff checking the page. The stage and kind names are internal labels; they are not part of the printed page." }));
        sect.appendChild(renderGroups(doc, groupsOf(join.input, join.dossier), out.view ? out.view.more_kinds : 0));
        body.appendChild(sect);
      }
      if (checks) checks.appendChild(renderChecks(doc, out, join ? { policy: settings.unmappedCode } : null));
      state.shown = out;
      setSource(sourceText);
      say(out.view ? ("Limits page shown: " + plural(out.view.groups_shown, "kind", "kinds") + " of limit" + (out.view.draft ? ", draft, release blocked." : ".")) :
        "No page was built. The reason is shown.");
      if (moveFocus && focusTarget && focusTarget.focus) focusTarget.focus();
      return { ok: true, errors: [] };
    }
    function showExample(name, moveFocus) {
      const d = demos[name];
      state.example = name;
      pressed(name);
      const iv = validateInput(d.input, d.dossier);
      if (!iv.ok) return refuse(iv.errors, "Source: the embedded SYNTHETIC example input did not pass its checks.", moveFocus);
      return show(joinView(d.input, d.dossier, settings), "Source: the embedded SYNTHETIC example \"" + d.label + "\", joined in this tab from fixed sentences and cards.", d, moveFocus);
    }
    function openText(text, bytes) {
      const where = "Source: a file you opened (" + bytes + " bytes). This page cannot tell where its content came from. Nothing was uploaded or stored.";
      const parsed = parseOutputText(text);
      pressed("");
      if (!parsed.ok) return refuse(parsed.errors, where, true);
      return show(parsed.data, where, null, true);
    }
    function status(t) { if (openStatus) openStatus.textContent = t; }

    Object.keys(demos).forEach(function (k) {
      const b = doc.getElementById("lv-ex-" + k);
      if (b) b.addEventListener("click", function () { showExample(k, true); });
    });
    if (fileInput) {
      fileInput.addEventListener("change", function () {
        const f = fileInput.files && fileInput.files[0];
        if (!f) return;
        if (f.size > MAX_FILE_BYTES) {
          status("");
          refuse([{ code: "SIZE", pointer: "", message: "The file is larger than " + MAX_FILE_BYTES + " bytes, so it is not opened." }], "Source: a file you opened (not read).", true);
          fileInput.value = "";
          return;
        }
        const FR = (opts && opts.FileReader) || win.FileReader;
        const reader = new FR();
        reader.onload = function () { status(""); openText(String(reader.result), f.size); fileInput.value = ""; };
        reader.onerror = function () { status(""); refuse([{ code: "JSON", pointer: "", message: "The file could not be read." }], "Source: a file you opened (not read).", true); fileInput.value = ""; };
        reader.readAsText(f);
        status("Reading the file in this tab.");
      });
    }
    const first = showExample("complete", false);
    return { ok: first.ok, errors: first.errors, show: show, showExample: showExample, openText: openText, state: state, say: say, settings: settings };
  }

  function boot() {
    const doc = root.document;
    if (!doc || !doc.getElementById("lv-body") || !EXAMPLE_INPUT) return null;
    return initPage(doc, { win: root });
  }
  if (typeof document !== "undefined" && root.document === document && !root.GenoarchLimitsViewNoBoot) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
  }

  return {
    PROFILE: PROFILE, AUDIENCE: AUDIENCE, SECTION_IDS: SECTION_IDS, MAX_GROUPS: MAX_GROUPS, MAX_GRADE: MAX_GRADE, MAX_WORDS: MAX_WORDS, MAX_FILE_BYTES: MAX_FILE_BYTES,
    FORBIDDEN_KEYS: FORBIDDEN_KEYS, TEMPLATES: TEMPLATES, UNMAPPED_CODE_POLICIES: UNMAPPED_CODE_POLICIES, UNMAPPED_CODE_POLICY: UNMAPPED_CODE_POLICY, HASH_SCHEMES: HASH_SCHEMES, OUTPUT_HASH_SCHEME: OUTPUT_HASH_SCHEME,
    EXAMPLE_INPUT: EXAMPLE_INPUT, sha256Hex: sha256Hex, canon: canon, canonPlatform: canonPlatform, shaText: shaText, shaObj: shaObj, outputHashOf: outputHashOf, hashSchemeOf: hashSchemeOf, lintText: lintText,
    syllables: syllables, fkGrade: fkGrade, groupsOf: groupsOf, joinView: joinView, validateInput: validateInput, validateOutput: validateOutput, pinnedOf: pinnedOf,
    parseOutputText: parseOutputText, pageChecks: pageChecks, renderPage: renderPage, renderAbstention: renderAbstention, renderRefusal: renderRefusal,
    renderChecks: renderChecks, renderGroups: renderGroups, demoInputs: demoInputs, initPage: initPage
  };
});
