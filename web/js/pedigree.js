/* Genoarch pedigree form editor v0, release R1 preview (IMP77, spec S16 task S16-10; default of owner decision D-S16-7: form and import first, no canvas editor, no GPL code).
 *
 * Research use only. This page builds one family structure from coded fields and checks it. It computes no segregation result, no Bayes factor and no evidence
 * strength, and decides nothing. It makes no network request, writes nothing to storage, cookies, the address or history, prints nothing to the console and
 * offers no download or copy button (D-S16-8 default: export off): a test reads this file to prove each of these. Every string shown on the page is put there as a
 * text node; nothing a person types is parsed as markup.
 *
 * Nothing in a person's row can hold a name, a birth date or free text: the person's id is made by the page (S1, S2, ...), and every other field is a choice from a
 * list. PED text pasted in is read only when every id is a coded member id (P, F, M, S1 to S99); a refusal names row numbers and codes, never a value.
 *
 * The checks are a port of the structural validator of packages/genoarch_pedigree (validate.py: codes, severities, messages and repair hints are the package's own;
 * a parity test runs both on the same families). This page needs no genotypes, so the genotype and relatedness checks of that package are not ported.
 * Pure functions run under Node for the tests. The page controller (initPage) needs a DOM.
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchPedigree = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const SYNTHETIC_NOTICE = "SYNTHETIC, not a real person";
  // Choices that the spec leaves to the owner, built here under the spec's recommended default. One place, one label per value (DEFAULT_ASSUMED).
  const DEFAULT_SETTINGS = Object.freeze({ sizeCap: 12, attestationRequired: true });
  const DEFAULT_ASSUMED = Object.freeze({
    sizeCap: "D-S16-8 (size cap 12; SF4 outline allows 12)", attestationRequired: "D-S16-8 (attestation before import)",
    editor: "D-S16-7 (form and import first; canvas editor later; no GPL code)", export: "D-S16-8 (export off: no download or copy control)",
    compute: "D-S16-6 (browser first; this page computes no segregation)", ids: "IFC04 TH03 option (a) (coded member ids P, F, M, S1 to S99 inside the platform)",
  });
  const CASESPEC_CAP = 12; // genoarch_interop.MAX_PEDIGREE: the CaseSpec `pedigree` limit, kept apart from the page's own cap
  const MEMBER_ID = /^(?:P|F|M|S[1-9][0-9]?)$/;
  const PACKAGE_ID = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$/; // genoarch_pedigree ID_PATTERN (the parity test passes it as an option)
  const DATE_SHAPE = /^(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.]\d{1,2}[/.]\d{2,4}|\d{8})$/;
  const SEX_WORD = { M: "male", F: "female", U: "sex not stated" };
  const STATUS_WORD = { A: "affected", N: "unaffected", "?": "status unknown" };
  const SEVERITY_WORD = { error: "Error", warn: "Warning", info: "Note" };
  const TRI_WORD = { YES: "yes", NO: "no", UNKNOWN: "not stated" };
  // Errors that the form cannot hold, so an import that has one is refused (the other findings are loaded and listed).
  const FORM_BLOCKING = ["E_ID_SHAPE", "E_DUPLICATE_ID", "E_MISSING_PARENT", "E_SELF_PARENT", "E_CAP_PEDIGREE"];

  // code -> [severity, message, repair hint]; the strings are those of packages/genoarch_pedigree/genoarch_pedigree/validate.py CHECK_TABLE (structural rows).
  const CHECK_TABLE = {
    E_DUPLICATE_ID: ["error", "an individual id appears on more than one row", "give every person a unique id"],
    E_SELF_PARENT: ["error", "a person is listed as their own parent", "clear the parent column of the listed person"],
    E_MISSING_PARENT: ["error", "a parent id has no row of its own", "add a row for the parent, or write 0 for a parent who is not in the dataset"],
    E_SAME_FATHER_MOTHER: ["error", "father and mother are the same individual", "correct one of the two parent columns"],
    E_FATHER_CODED_FEMALE: ["error", "a person listed as a father is coded female", "correct the sex of the parent or the parent column of the child"],
    E_MOTHER_CODED_MALE: ["error", "a person listed as a mother is coded male", "correct the sex of the parent or the parent column of the child"],
    E_CYCLE: ["error", "a person is their own ancestor", "correct the parent columns along the loop of ancestry"],
    E_PROBAND_MISSING: ["error", "the proband id is not in the pedigree", "name a proband who has a row"],
    E_ID_SHAPE: ["error", "an id is not a short pseudonymous token (it looks like a name, a date or an identifier)", "rename the person to a pseudonym such as S1"],
    E_CAP_PEDIGREE: ["error", "the pedigree has more people than the size cap", "choose family members, or raise the cap with the owner's decision (D-S16-8)"],
    E_MZ_TWIN: ["error", "a monozygotic twin link is not possible (unknown person, themselves, other parents or different sex)", "correct mz_twin_of or the parents"],
    W_PARENT_SEX_UNKNOWN: ["warn", "the sex of a parent is unknown; their role implies it", "code the sex of the parent"],
    W_SINGLE_PARENT: ["warn", "only one parent is given; an unrelated untyped founder is assumed for the other", "add the other parent, or leave as is"],
    W_DISCONNECTED: ["warn", "the pedigree has unconnected groups of individuals", "link the groups through parents, or remove the unrelated people"],
    W_NO_AFFECTED: ["warn", "no individual is coded affected; segregation is not computable", "code the affected relatives"],
    W_PROBAND_NOT_AFFECTED: ["warn", "the proband is not coded affected", "check the affected status of the proband"],
    I_PEDIGREE_LOOP: ["info", "the pedigree contains a loop; the exact likelihood still applies but costs more", ""],
    I_CONSANGUINEOUS_MATING: ["info", "the parents of a person share an ancestor", ""],
    I_CONSANGUINITY_DECLARED_MISMATCH: ["info", "the declared consanguinity flag does not match the pedigree for the proband's parents", "check the flag or add the missing ancestors"],
  };
  // PED reader refusals: genoarch_interop PED_CODES (messages) as used by genoarch_pedigree parse_ped. The refusal for two families reads "give one family per case" on the page
  // and in the package since INT11 commit 0093ca4, in words that suggest nothing is sent, as a page that sends nothing needs (VER24-IMP77-004; VER28D-007).
  const PED_CODES = {
    E_PED_INPUT_TYPE: "the input must be text or an iterable of text lines",
    E_PED_EMPTY: "the file has no person rows",
    E_PED_COLUMNS: "a person row has fewer than six columns",
    E_PED_MULTIPLE_FAMILIES: "the rows name more than one family; give one family per case",
  };
  // The page's own limit on pasted text (VER24-IMP77-003): not a value of the spec (UNVERIFIED). Twelve rows at the longest that the package id pattern allows (four ids of 32
  // characters, a sex and a phenotype column, five spaces: 136 characters) are under 2,000 characters, so this leaves room for header and comment lines.
  const PED_TEXT_LIMIT = 20000;
  const PAGE_CODES = { E_PED_TOO_LONG: "the text is longer than this page reads (at most " + PED_TEXT_LIMIT + " characters)" };
  // What an import refused for the shape of its ids says about the form (VER24-IMP77-002): a fixed sentence, never an id. The form holds coded member ids only (IFC04 TH03 option a).
  const ID_FORM_HINT = "Rename each person to P, F, M or S1 to S99, and the family to a short code such as FAM1.";
  const CASESPEC_CODES = {
    E_PEDIGREE: "the pedigree cannot be placed (the proband is missing, an id repeats, a parent is not a listed person, or the parents form a loop)",
    E_CAP_PEDIGREE: "the pedigree has more than 12 people",
  };

  // The synthetic family of the S16 worked example (SYN-F1, nine people, three generations; PED text of S16_examples/example.ped, packages/genoarch_pedigree/examples/syn_f1.ped).
  const DEMO = Object.freeze({
    synthetic_notice: SYNTHETIC_NOTICE,
    family_id: "SYN-F1",
    proband: "S6",
    declared_consanguinity: null,
    ped_text: "# SYNTHETIC, not a real person: a made-up nine-person family for the worked example\n" +
      "SYN-F1 S1 0 0 1 -9\nSYN-F1 S2 0 0 2 2\nSYN-F1 S3 S1 S2 2 2\nSYN-F1 S4 S1 S2 1 1\nSYN-F1 S9 S1 S2 2 1\n" +
      "SYN-F1 S5 0 0 1 1\nSYN-F1 S6 S5 S3 2 2\nSYN-F1 S7 S5 S3 1 2\nSYN-F1 S8 S5 S3 2 1\n",
  });

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Identifier screen: genoarch_schema identifier_shape (a format filter, not a detector of personal data). Patterns are built from pieces so this file does not match itself.

  const RX_EMAIL = new RegExp("[^\\s@]+" + String.fromCharCode(64) + "[^\\s@]+");
  const RX_SSN = /(?:^|[^0-9])[0-9]{3}-[0-9]{2}-[0-9]{4}(?![0-9])/;
  const RX_GOV = /(?:^|[^a-z])(?:nhs|ssn|nin|passport)[ _:#-]*[0-9a-z]{5,}/i;
  const RX_MRN = /(?:^|[^a-z])mrn[ _:#-]*[0-9a-z]{4,}/i;
  const RX_PHONE = /^\+?[0-9][0-9 ().-]{5,20}[0-9]$/;
  const RX_LONG_DIGITS = /[0-9]{9,}/;

  function identifierShape(text) {
    if (RX_EMAIL.test(text)) return "email";
    if (RX_SSN.test(text) || RX_GOV.test(text)) return "government_id";
    if (RX_MRN.test(text)) return "record_number";
    const digits = (text.match(/[0-9]/g) || []).length;
    if (RX_PHONE.test(text) && digits >= 7 && digits <= 15) return "phone";
    if (RX_LONG_DIGITS.test(text)) return "government_id";
    return null;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // The family record: { familyId, persons: [{id, father, mother, sex, status, mzTwinOf}], proband, declaredConsanguinity }

  function newFamily(familyId) {
    return { familyId: familyId || "FAM1", persons: [], proband: null, declaredConsanguinity: null };
  }
  function clonePerson(p) {
    return { id: p.id, father: p.father || null, mother: p.mother || null, sex: p.sex || "U", status: p.status || "?", mzTwinOf: p.mzTwinOf || null };
  }
  function cloneFamily(f) {
    return { familyId: f.familyId, persons: f.persons.map(clonePerson), proband: f.proband || null, declaredConsanguinity: f.declaredConsanguinity === undefined ? null : f.declaredConsanguinity };
  }
  function byId(persons) {
    const out = new Map();
    persons.forEach(function (p) { out.set(p.id, p); });
    return out;
  }
  function nextId(fam) {
    const used = new Set(fam.persons.map(function (p) { return p.id; }));
    for (let n = 1; n <= 99; n++) if (!used.has("S" + n)) return "S" + n;
    return null;
  }
  function addPerson(fam) {
    const id = nextId(fam);
    if (id === null) return null;
    fam.persons.push({ id: id, father: null, mother: null, sex: "U", status: "?", mzTwinOf: null });
    return id;
  }
  // Remove a person and every reference to them. Returns the number of other rows that pointed at the person.
  function removePerson(fam, id) {
    fam.persons = fam.persons.filter(function (p) { return p.id !== id; });
    let touched = 0;
    fam.persons.forEach(function (p) {
      let hit = false;
      if (p.father === id) { p.father = null; hit = true; }
      if (p.mother === id) { p.mother = null; hit = true; }
      if (p.mzTwinOf === id) { p.mzTwinOf = null; hit = true; }
      if (hit) touched += 1;
    });
    if (fam.proband === id) fam.proband = null;
    return touched;
  }
  function sexWord(s) { return SEX_WORD[s] || SEX_WORD.U; }
  function statusWord(s) { return STATUS_WORD[s] || STATUS_WORD["?"]; }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // PED text (PLINK .fam): six fields, 0 for an absent parent, sex 1 or 2, phenotype 1 control, 2 case, -9 or 0 missing (S16 section 3).

  const PED_SEX = { "1": "M", "2": "F" };
  const PED_STATUS = { "2": "A", "1": "N" };

  function parsePed(text) {
    if (typeof text !== "string") return { ok: false, errors: [{ code: "E_PED_INPUT_TYPE", message: PED_CODES.E_PED_INPUT_TYPE, where: "" }] };
    const rows = [];
    const folded = {};
    const lines = text.split(/\r\n|\n|\r/);
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i].trim();
      if (!line || line.charAt(0) === "#") continue;
      const parts = line.split(/\s+/);
      if (!rows.length && parts[0].toLowerCase() === "fid") { folded.header_rows = (folded.header_rows || 0) + 1; continue; }
      if (parts.length < 6) return { ok: false, errors: [{ code: "E_PED_COLUMNS", message: PED_CODES.E_PED_COLUMNS, where: "line " + (i + 1) }] };
      if (parts.length > 6) folded.rows_with_extra_columns_dropped = (folded.rows_with_extra_columns_dropped || 0) + 1;
      rows.push({ parts: parts.slice(0, 6), line: i + 1 });
    }
    if (!rows.length) return { ok: false, errors: [{ code: "E_PED_EMPTY", message: PED_CODES.E_PED_EMPTY, where: "" }] };
    const families = new Set(rows.map(function (r) { return r.parts[0]; }));
    if (families.size > 1) return { ok: false, errors: [{ code: "E_PED_MULTIPLE_FAMILIES", message: PED_CODES.E_PED_MULTIPLE_FAMILIES, where: "" }] };
    const norm = function (v) { return v === "" || v === "0" ? null : v; };
    const persons = rows.map(function (r) {
      const q = r.parts;
      if (["0", "1", "2"].indexOf(q[4]) < 0) folded.SEX_FOLDED_TO_UNKNOWN = (folded.SEX_FOLDED_TO_UNKNOWN || 0) + 1;
      if (["0", "1", "2", "-9"].indexOf(q[5]) < 0) folded.AFFECTED_FOLDED_TO_UNKNOWN = (folded.AFFECTED_FOLDED_TO_UNKNOWN || 0) + 1;
      return { id: q[1], father: norm(q[2]), mother: norm(q[3]), sex: PED_SEX[q[4]] || "U", status: PED_STATUS[q[5]] || "?", mzTwinOf: null };
    });
    return { ok: true, family: { familyId: rows[0].parts[0], persons: persons, proband: null, declaredConsanguinity: null }, folded: folded, rowLines: rows.map(function (r) { return r.line; }) };
  }

  function toPed(fam, header) {
    const out = header ? ["# " + header] : [];
    fam.persons.forEach(function (p) {
      out.push([fam.familyId, p.id, p.father || "0", p.mother || "0", p.sex === "M" ? "1" : p.sex === "F" ? "2" : "0", p.status === "A" ? "2" : p.status === "N" ? "1" : "-9"].join(" "));
    });
    return out.join("\n") + "\n";
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // The structural validator (port of genoarch_pedigree.validate). Findings keep the package's order and are deduplicated by code and ids.

  function ancestors(by, id) {
    const out = new Set();
    const stack = [id];
    while (stack.length) {
      const person = by.get(stack.pop());
      if (!person) continue;
      [person.father, person.mother].forEach(function (parent) {
        if (parent && !out.has(parent)) { out.add(parent); stack.push(parent); }
      });
    }
    return out;
  }
  function withSelf(by, id) {
    const set = ancestors(by, id);
    set.add(id);
    return set;
  }
  function intersects(a, b) {
    for (const x of a) if (b.has(x)) return true;
    return false;
  }

  // [loop present, number of unconnected groups]; persons and couples form a bipartite graph, so an ordinary sibship is not a loop.
  function hasLoop(fam) {
    const known = new Set(fam.persons.map(function (p) { return p.id; }));
    const parent = new Map();
    const find = function (x) {
      if (!parent.has(x)) parent.set(x, x);
      while (parent.get(x) !== x) { parent.set(x, parent.get(parent.get(x))); x = parent.get(x); }
      return x;
    };
    let loop = false;
    const edges = new Set();
    fam.persons.forEach(function (p) {
      find(p.id);
      if (!p.father && !p.mother) return;
      const couple = "couple|" + (p.father || "") + "|" + (p.mother || "");
      [p.father, p.mother, p.id].forEach(function (node) {
        if (!node || !known.has(node)) return;
        const key = node + "\u0000" + couple;
        if (edges.has(key)) return;
        edges.add(key);
        const a = find(node), b = find(couple);
        if (a === b) loop = true; else parent.set(a, b);
      });
    });
    const groups = new Set(fam.persons.map(function (p) { return find(p.id); }));
    return [loop, groups.size];
  }

  function probandParentsConsanguineous(fam) {
    const by = byId(fam.persons);
    const proband = by.get(fam.proband || "");
    if (!proband || !proband.father || !proband.mother || !by.has(proband.father) || !by.has(proband.mother)) return null;
    return intersects(withSelf(by, proband.father), withSelf(by, proband.mother));
  }

  // The package prints an id that fails the shape rule (name, date or identifier look) as a fixed token, never as the text (genoarch_pedigree echo_safe).
  const UNUSABLE_ID = "(id of unusable shape)";
  // The shape rule of genoarch_pedigree for an id it will print (the id pattern, no date shape, no identifier shape); the family id of an import gets the same screen.
  function pseudonymLike(id) {
    return typeof id === "string" && PACKAGE_ID.test(id) && !DATE_SHAPE.test(id) && identifierShape(id) === null;
  }
  function echoSafe(ids) {
    return (ids || []).map(function (i) { return pseudonymLike(i) ? i : UNUSABLE_ID; });
  }

  function makeCheck(code, ids) {
    const row = CHECK_TABLE[code];
    const shown = code === "E_ID_SHAPE" ? (ids || []) : echoSafe(ids);
    const set = Array.from(new Set(shown)).sort();
    return { code: code, severity: row[0], ids: set, message: row[1], hint: row[2] };
  }

  /* opts: maxPersons (number or null; default the page cap), idPattern (default the coded member ids), declaredConsanguinity (overrides the family's flag),
     requireProband (default true). */
  function validate(fam, opts) {
    opts = opts || {};
    const maxPersons = opts.maxPersons === undefined ? DEFAULT_SETTINGS.sizeCap : opts.maxPersons;
    const idPattern = opts.idPattern || MEMBER_ID;
    const requireProband = opts.requireProband === undefined ? true : opts.requireProband;
    const out = [];
    const add = function (code, ids) { out.push(makeCheck(code, ids)); };
    const persons = fam.persons;
    const ids = persons.map(function (p) { return p.id; });
    const by = byId(persons);
    if (maxPersons !== null && persons.length > maxPersons) add("E_CAP_PEDIGREE", []);
    // An id that failed the shape rule looked like a name, a date or an identifier: the check names its row, never the text (as genoarch_pedigree does).
    const shaped = [];
    ids.forEach(function (i, n) { if (!idPattern.test(i) || DATE_SHAPE.test(i) || identifierShape(i) !== null) shaped.push("row " + (n + 1)); });
    if (shaped.length) add("E_ID_SHAPE", shaped);
    const dup = ids.filter(function (i) { return ids.indexOf(i) !== ids.lastIndexOf(i); });
    if (dup.length) add("E_DUPLICATE_ID", dup);
    persons.forEach(function (p) {
      [p.father, p.mother].forEach(function (pid) {
        if (pid === null || pid === undefined) return;
        if (pid === p.id) add("E_SELF_PARENT", [p.id]);
        else if (!by.has(pid)) add("E_MISSING_PARENT", [p.id, pid]);
      });
      if (p.father !== null && p.father !== undefined && p.father === p.mother) add("E_SAME_FATHER_MOTHER", [p.id]);
      const father = by.get(p.father || ""), mother = by.get(p.mother || "");
      if (father && father.sex === "F") add("E_FATHER_CODED_FEMALE", [p.id, father.id]);
      if (mother && mother.sex === "M") add("E_MOTHER_CODED_MALE", [p.id, mother.id]);
      [father, mother].forEach(function (q) { if (q && q.sex === "U") add("W_PARENT_SEX_UNKNOWN", [q.id]); });
      if (!p.father !== !p.mother) add("W_SINGLE_PARENT", [p.id]);
      if (p.mzTwinOf) {
        const twin = by.get(p.mzTwinOf);
        const sexesDiffer = twin && twin.sex !== "U" && p.sex !== "U" && twin.sex !== p.sex;
        if (!twin || twin.id === p.id || (twin.father || null) !== (p.father || null) || (twin.mother || null) !== (p.mother || null) || sexesDiffer) add("E_MZ_TWIN", [p.id]);
      }
    });
    persons.forEach(function (p) { if (ancestors(by, p.id).has(p.id)) add("E_CYCLE", [p.id]); });
    const lg = hasLoop(fam);
    if (lg[0]) add("I_PEDIGREE_LOOP", []);
    persons.forEach(function (p) {
      if (p.father && p.mother && by.has(p.father) && by.has(p.mother) && intersects(withSelf(by, p.father), withSelf(by, p.mother))) add("I_CONSANGUINEOUS_MATING", [p.id, p.father, p.mother]);
    });
    if (lg[1] > 1) add("W_DISCONNECTED", []);
    if (!persons.some(function (p) { return p.status === "A"; })) add("W_NO_AFFECTED", []);
    if (!fam.proband && requireProband) add("E_PROBAND_MISSING", []);
    if (fam.proband) {
      if (!by.has(fam.proband)) add("E_PROBAND_MISSING", [fam.proband]);
      else if (by.get(fam.proband).status !== "A") add("W_PROBAND_NOT_AFFECTED", [fam.proband]);
    }
    const declared = opts.declaredConsanguinity !== undefined ? opts.declaredConsanguinity : fam.declaredConsanguinity;
    const detected = probandParentsConsanguineous(fam);
    if (declared !== null && declared !== undefined && detected !== null && declared !== detected) add("I_CONSANGUINITY_DECLARED_MISMATCH", [fam.proband]);
    const seen = new Set();
    return out.filter(function (c) {
      const key = c.code + "|" + c.ids.join(",");
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }

  function countBySeverity(checks) {
    const n = { error: 0, warn: 0, info: 0 };
    checks.forEach(function (c) { n[c.severity] += 1; });
    return n;
  }

  // The `pedigree` block of the S16 output (S16 section 2). `n_typed` is 0: this page collects no genotypes.
  function summarize(fam, checks) {
    return {
      n_persons: fam.persons.length, n_affected: fam.persons.filter(function (p) { return p.status === "A"; }).length, n_typed: 0,
      has_loop: hasLoop(fam)[0], consanguineous: checks.some(function (c) { return c.code === "I_CONSANGUINEOUS_MATING"; }),
      checks: checks.map(function (c) { return { code: c.code, severity: c.severity, ids: c.ids.slice() }; }),
    };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Import of PED text under the form's rules: refuse what the form cannot hold, by code and row number, never by value.

  // What the reader folded to unknown or dropped, in words and counts, never as values (VER24-IMP77-003).
  function foldNotes(folded) {
    const f = folded || {};
    const notes = [];
    [["SEX_FOLDED_TO_UNKNOWN", "sex value", "not stated"], ["AFFECTED_FOLDED_TO_UNKNOWN", "phenotype value", "status unknown"]].forEach(function (r) {
      const n = f[r[0]] || 0;
      if (n) notes.push(n + " " + r[1] + (n === 1 ? " was" : "s were") + " not recognised and " + (n === 1 ? "is" : "are") + " read as " + r[2] + ".");
    });
    const extra = f.rows_with_extra_columns_dropped || 0;
    if (extra) notes.push(extra + (extra === 1 ? " row" : " rows") + " had more than six columns; the extra columns were ignored.");
    return notes;
  }

  function importPed(text, settings) {
    const cap = (settings && settings.sizeCap) || DEFAULT_SETTINGS.sizeCap;
    if (typeof text === "string" && text.length > PED_TEXT_LIMIT) return { ok: false, errors: [{ code: "E_PED_TOO_LONG", message: PAGE_CODES.E_PED_TOO_LONG, where: "" }] };
    const parsed = parsePed(text);
    if (!parsed.ok) return { ok: false, errors: parsed.errors };
    const fam = parsed.family;
    const checks = validate(fam, { maxPersons: cap, requireProband: false });
    const errors = [];
    FORM_BLOCKING.forEach(function (code) {
      const hit = checks.filter(function (c) { return c.code === code; });
      if (!hit.length) return;
      const rows = new Set();
      hit.forEach(function (c) {
        if (code === "E_ID_SHAPE") {
          c.ids.forEach(function (i) { const m = /^row ([0-9]+)$/.exec(i); if (m) rows.add(Number(m[1])); });
          return;
        }
        fam.persons.forEach(function (p, i) { if (c.ids.indexOf(p.id) >= 0) rows.add(i + 1); });
      });
      errors.push({ code: code, message: CHECK_TABLE[code][1], hint: CHECK_TABLE[code][2], where: rows.size ? "rows " + Array.from(rows).sort(function (a, b) { return a - b; }).join(", ") : "" });
    });
    // The family column is an id too (VER24-IMP77-001): one that looks like an address, a date, an identifier or a long text is refused by column, never by value.
    if (!pseudonymLike(fam.familyId)) {
      const shape = errors.filter(function (e) { return e.code === "E_ID_SHAPE"; })[0];
      if (shape) shape.where = "family column" + (shape.where ? ", " + shape.where : "");
      else errors.unshift({ code: "E_ID_SHAPE", message: CHECK_TABLE.E_ID_SHAPE[1], hint: CHECK_TABLE.E_ID_SHAPE[2], where: "family column" });
    }
    errors.forEach(function (e) { if (e.code === "E_ID_SHAPE") e.importHint = ID_FORM_HINT; });
    if (errors.length) return { ok: false, errors: errors };
    return { ok: true, family: fam, folded: parsed.folded, checks: checks, notes: foldNotes(parsed.folded) };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // CaseSpec members (port of genoarch_interop.build_pedigree): the proband is P, its father F, its mother M, the rest S1, S2 ... in the order of their sorted ids.

  function buildCaseSpecMembers(fam) {
    const fail = function (code, reason) { return { ok: false, code: code, reason: reason, message: CASESPEC_CODES[code] || CHECK_TABLE[code][1] }; };
    const people = fam.persons;
    if (!fam.proband) return fail("E_PROBAND_MISSING", "proband");
    if (people.length > CASESPEC_CAP) return fail("E_CAP_PEDIGREE", "too_many_people");
    const keys = people.map(function (p) { return p.id; });
    if (new Set(keys).size !== keys.length) return fail("E_PEDIGREE", "duplicate_id");
    const by = byId(people);
    if (!fam.proband || !by.has(fam.proband)) return fail("E_PEDIGREE", "proband_missing");
    for (const p of people) {
      const parents = [p.father, p.mother].filter(function (x) { return x !== null && x !== undefined; });
      if (parents.some(function (x) { return !by.has(x); })) return fail("E_PEDIGREE", "parent_missing");
      if (parents.indexOf(p.id) >= 0) return fail("E_PEDIGREE", "own_parent");
      if (p.father && p.father === p.mother) return fail("E_PEDIGREE", "same_father_and_mother");
    }
    if (people.some(function (p) { return ancestors(by, p.id).has(p.id); })) return fail("E_PEDIGREE", "parent_loop");
    const idMap = {};
    idMap[fam.proband] = "P";
    const proband = by.get(fam.proband);
    if (proband.father) idMap[proband.father] = "F";
    if (proband.mother) idMap[proband.mother] = "M";
    keys.filter(function (k) { return !(k in idMap); }).sort().forEach(function (k, i) { idMap[k] = "S" + (i + 1); });
    const sexOut = { M: "M", F: "F", U: "unknown" }, statusOut = { A: "affected", N: "unaffected", "?": "unknown" };
    const members = people.map(function (p) {
      return { id: idMap[p.id], father: p.father ? idMap[p.father] : null, mother: p.mother ? idMap[p.mother] : null, sex: sexOut[p.sex], affected: statusOut[p.status] };
    }).sort(function (a, b) { return a.id < b.id ? -1 : a.id > b.id ? 1 : 0; });
    const lost = [];
    if (people.some(function (p) { return p.mzTwinOf; })) lost.push("mz_twin_of");
    if (fam.declaredConsanguinity !== null && fam.declaredConsanguinity !== undefined) lost.push("declared_consanguinity");
    return { ok: true, members: members, idMap: idMap, lostFields: lost };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // What the pedigree suggests for the four presence flags of the intake form (S19 section 2, FamilySummary). The mapping is this page's own (UNVERIFIED: S19 names the
  // flags and their values but gives no derivation). Availability of parents for testing is not a property of a pedigree, so that flag is never suggested.

  // The proband's blood relatives: its ancestors, its descendants and every person who shares an ancestor with it. A married-in partner is none of these (VER24-IMP77-007).
  function bloodRelatives(fam, probandId) {
    const by = byId(fam.persons);
    const mine = ancestors(by, probandId);
    return fam.persons.filter(function (p) {
      if (p.id === probandId) return false;
      if (mine.has(p.id)) return true;
      const theirs = ancestors(by, p.id);
      return theirs.has(probandId) || intersects(theirs, mine);
    });
  }

  function intakeSuggestion(fam, checks) {
    const n = fam.persons.length;
    const hasError = checks.some(function (c) { return c.severity === "error" && c.code !== "E_PROBAND_MISSING"; });
    const out = { pedigree: n === 0 ? "NONE" : hasError ? "DRAWN_ONLY" : "STRUCTURED_AVAILABLE", parents_available: null, affected_relatives: null, parental_consanguinity: "UNKNOWN" };
    if (fam.proband && fam.persons.some(function (p) { return p.id === fam.proband; })) {
      const others = bloodRelatives(fam, fam.proband);
      const affected = others.filter(function (p) { return p.status === "A"; }).length;
      const unknown = others.filter(function (p) { return p.status === "?"; }).length;
      out.affected_relatives = affected >= 2 ? "TWO_OR_MORE" : affected === 1 ? "ONE" : (unknown > 0 || others.length === 0 ? "UNKNOWN" : "NONE");
    }
    if (fam.declaredConsanguinity === true) out.parental_consanguinity = "YES";
    else if (fam.declaredConsanguinity === false) out.parental_consanguinity = "NO";
    else if (probandParentsConsanguineous(fam) === true) out.parental_consanguinity = "YES";
    return out;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Drawing data (same rows as genoarch_pedigree drawing.py: a generation per person, an order within it). Partners are placed side by side.

  function generations(fam) {
    const by = byId(fam.persons);
    const gen = new Map(fam.persons.map(function (p) { return [p.id, 0]; }));
    for (let round = 0; round < fam.persons.length + 2; round++) {
      let changed = false;
      fam.persons.forEach(function (p) {
        const parents = [p.father, p.mother].filter(function (x) { return x && by.has(x); });
        if (parents.length) {
          const want = Math.max.apply(null, parents.map(function (x) { return gen.get(x); })) + 1;
          if (gen.get(p.id) < want) { gen.set(p.id, want); changed = true; }
        }
        if (p.father && p.mother && by.has(p.father) && by.has(p.mother)) {
          const top = Math.max(gen.get(p.father), gen.get(p.mother));
          [p.father, p.mother].forEach(function (x) { if (gen.get(x) < top) { gen.set(x, top); changed = true; } });
        }
      });
      if (!changed) return { gen: gen, settled: true };
    }
    return { gen: gen, settled: false };
  }

  function drawingLayout(fam) {
    const by = byId(fam.persons);
    const g = generations(fam);
    const order = new Map();
    const levels = Array.from(new Set(g.gen.values())).sort(function (a, b) { return a - b; });
    const index = new Map(fam.persons.map(function (p, i) { return [p.id, i]; }));
    levels.forEach(function (level) {
      const members = fam.persons.filter(function (p) { return g.gen.get(p.id) === level; });
      const key = function (p) {
        const places = [p.father, p.mother].filter(function (x) { return x && by.has(x) && order.has(x); }).map(function (x) { return order.get(x); });
        return places.length ? Math.min.apply(null, places) : -1;
      };
      members.sort(function (a, b) { return key(a) - key(b) || index.get(a.id) - index.get(b.id); });
      const placed = [];
      const seen = new Set();
      members.forEach(function (p) {
        if (seen.has(p.id)) return;
        seen.add(p.id);
        placed.push(p);
        fam.persons.forEach(function (c) {
          const partnerId = c.father === p.id ? c.mother : c.mother === p.id ? c.father : null;
          const partner = partnerId ? by.get(partnerId) : null;
          if (partner && !seen.has(partner.id) && g.gen.get(partner.id) === level) { seen.add(partner.id); placed.push(partner); }
        });
      });
      placed.forEach(function (p, i) { order.set(p.id, i); });
    });
    const couplesMap = new Map();
    fam.persons.forEach(function (p) {
      if (!p.father && !p.mother) return;
      const key = (p.father || "") + "|" + (p.mother || "");
      if (!couplesMap.has(key)) couplesMap.set(key, { father: p.father || null, mother: p.mother || null, children: [] });
      couplesMap.get(key).children.push(p.id);
    });
    const couples = Array.from(couplesMap.values()).map(function (c) {
      const both = c.father && c.mother && by.has(c.father) && by.has(c.mother);
      return { father: c.father, mother: c.mother, children: c.children, consanguineous: !!(both && intersects(withSelf(by, c.father), withSelf(by, c.mother))) };
    });
    const nodes = fam.persons.map(function (p) {
      return { id: p.id, sex: p.sex, status: p.status, proband: p.id === fam.proband, generation: g.gen.get(p.id), order: order.get(p.id), mzTwinOf: p.mzTwinOf || null };
    });
    return { nodes: nodes, couples: couples, settled: g.settled, generations: levels.length };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Page controller (needs a DOM). Everything is built with createElement and textContent.

  const SVG_NS = "http://www.w3.org/2000/svg";

  function initPage(doc, opts) {
    opts = opts || {};
    const settings = Object.assign({}, DEFAULT_SETTINGS, opts.settings || {});
    const $ = function (id) { return doc.getElementById(id); };
    const el = function (tag, attrs, kids) {
      const node = doc.createElement(tag);
      Object.keys(attrs || {}).forEach(function (k) {
        if (k === "text") node.textContent = attrs[k]; else node.setAttribute(k, attrs[k]);
      });
      (kids || []).forEach(function (k) { node.appendChild(typeof k === "string" ? doc.createTextNode(k) : k); });
      return node;
    };
    const need = ["pd-rows", "pd-live", "pd-add", "pd-demo", "pd-clear", "pd-proband", "pd-consang", "pd-checks", "pd-verdict", "pd-summary", "pd-diagram", "pd-ped", "pd-casespec",
      "pd-idmap", "pd-intake", "pd-import-text", "pd-import-go", "pd-import-msg", "pd-attest", "pd-confirm", "pd-confirm-text", "pd-confirm-yes", "pd-confirm-no", "pd-cap-note",
      "pd-settings-note", "pd-casespec-note", "pd-attest-row"];
    if (need.some(function (id) { return !$(id); })) return { ok: false, errors: ["page parts missing"] };

    let fam = newFamily();
    let isDemo = false;
    let pending = null;
    const live = $("pd-live");
    const say = function (text) { live.textContent = ""; live.textContent = text; };

    function replaceKids(node, kids) {
      while (node.firstChild) node.removeChild(node.firstChild);
      kids.forEach(function (k) { node.appendChild(typeof k === "string" ? doc.createTextNode(k) : k); });
    }
    function option(value, label, selected) {
      const o = el("option", { value: value, text: label });
      if (selected) o.selected = true;
      return o;
    }
    function personLabel(p) { return p.id + " (" + sexWord(p.sex) + ", " + statusWord(p.status) + ")"; }
    function factList(pairs) {
      const out = [];
      pairs.forEach(function (pair) { out.push(el("div", {}, [el("dt", { text: pair[0] }), " ", el("dd", { text: pair[1] })])); out.push(" "); });
      return out;
    }
    function checkLine(c) {
      const where = c.code === "E_ID_SHAPE" ? "" : c.ids.length ? " People: " + c.ids.join(", ") + "." : "";
      const li = el("li", { class: "pd-check", "data-severity": c.severity }, [
        el("span", { class: "pd-tag", "data-severity": c.severity, text: SEVERITY_WORD[c.severity] }), " ", el("code", { text: c.code }), ": " + c.message + "." + where,
      ]);
      if (c.hint) li.appendChild(el("span", { class: "pd-hint", text: " To fix: " + c.hint + "." }));
      return li;
    }

    function renderRows(focusId) {
      const rows = fam.persons.map(function (p, i) {
        const others = fam.persons.filter(function (q) { return q.id !== p.id; });
        const sel = function (field, label, options, current, onChange) {
          const s = el("select", { id: "pd-" + field + "-" + p.id, "aria-label": label + ", " + p.id });
          options.forEach(function (o) { s.appendChild(option(o[0], o[1], o[0] === current)); });
          s.addEventListener("change", function () { onChange(s.value); });
          return el("td", {}, [s]);
        };
        const parentOptions = [["", "Not in this family"]].concat(others.map(function (q) { return [q.id, personLabel(q)]; }));
        const th = el("th", { scope: "row" }, [el("span", { class: "pd-id", text: p.id })]);
        if (fam.proband === p.id) { th.appendChild(doc.createTextNode(" ")); th.appendChild(el("span", { class: "pd-tag pd-proband-tag", text: "Proband" })); }
        const remove = el("button", { type: "button", class: "pd-btn", id: "pd-remove-" + p.id, "aria-label": "Remove " + p.id, text: "Remove" });
        remove.addEventListener("click", function () {
          const touched = removePerson(fam, p.id);
          const next = fam.persons[Math.min(i, fam.persons.length - 1)];
          render(next ? "pd-remove-" + next.id : "pd-add");
          say("Removed " + p.id + (touched ? ", and cleared it from " + touched + " other " + (touched === 1 ? "row" : "rows") : "") + ". " + fam.persons.length + " people left.");
        });
        const set = function (field) { return function (value) { p[field] = value === "" ? null : value; render("pd-" + ({ father: "father", mother: "mother", mzTwinOf: "twin" }[field] || field) + "-" + p.id); }; };
        return el("tr", {}, [
          th,
          sel("sex", "Sex", [["U", "Not stated"], ["M", "Male"], ["F", "Female"]], p.sex, function (v) { p.sex = v; render("pd-sex-" + p.id); }),
          sel("status", "Affected status", [["?", "Unknown"], ["A", "Affected"], ["N", "Unaffected"]], p.status, function (v) { p.status = v; render("pd-status-" + p.id); }),
          sel("father", "Father", parentOptions, p.father || "", set("father")),
          sel("mother", "Mother", parentOptions, p.mother || "", set("mother")),
          sel("twin", "Identical twin of", [["", "No twin"]].concat(others.map(function (q) { return [q.id, personLabel(q)]; })), p.mzTwinOf || "", set("mzTwinOf")),
          el("td", {}, [remove]),
        ]);
      });
      if (!rows.length) rows.push(el("tr", {}, [el("td", { colspan: "7", class: "pd-empty", text: "No people yet. Use Add a person, or load the synthetic example." })]));
      replaceKids($("pd-rows"), rows);
      const probandSel = $("pd-proband");
      replaceKids(probandSel, [option("", "Not chosen yet", !fam.proband)].concat(fam.persons.map(function (p) { return option(p.id, personLabel(p), fam.proband === p.id); })));
      $("pd-consang").value = fam.declaredConsanguinity === true ? "YES" : fam.declaredConsanguinity === false ? "NO" : "UNKNOWN";
      const atCap = fam.persons.length >= settings.sizeCap || nextId(fam) === null;
      $("pd-add").setAttribute("aria-disabled", atCap ? "true" : "false");
      $("pd-cap-note").textContent = "Size cap: " + settings.sizeCap + " people (" + DEFAULT_ASSUMED.sizeCap + "; DEFAULT_ASSUMED). " + fam.persons.length + " in the form." + (atCap ? " The cap is reached: remove a person to add another." : "");
      if (focusId && $(focusId)) $(focusId).focus();
    }

    function renderDiagram(layout) {
      const host = $("pd-diagram");
      replaceKids(host, []);
      if (!fam.persons.length) { host.appendChild(el("p", { class: "pd-empty", text: "The diagram appears when the form has people." })); return; }
      if (!layout.settled) { host.appendChild(el("p", { class: "pd-empty", text: "The diagram is not drawn while a person is their own ancestor (see the checks)." })); return; }
      const SX = 92, SY = 112, R = 17, PAD = 48;
      const perLevel = {};
      layout.nodes.forEach(function (n) { perLevel[n.generation] = Math.max(perLevel[n.generation] || 0, n.order + 1); });
      const widest = Math.max.apply(null, Object.keys(perLevel).map(function (k) { return perLevel[k]; }));
      const W = widest * SX + PAD * 2 - 20, H = layout.generations * SY + PAD * 2 - 30;
      const pos = new Map();
      layout.nodes.forEach(function (n) {
        const count = perLevel[n.generation];
        const shift = ((widest - count) * SX) / 2;
        pos.set(n.id, { x: PAD + shift + n.order * SX + R, y: PAD + n.generation * SY + R });
      });
      const svg = doc.createElementNS(SVG_NS, "svg");
      const sv = function (tag, attrs, text) {
        const node = doc.createElementNS(SVG_NS, tag);
        Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
        if (text !== undefined) node.textContent = text;
        return node;
      };
      svg.setAttribute("viewBox", "0 0 " + W + " " + H);
      svg.setAttribute("width", String(W));
      svg.setAttribute("height", String(H));
      svg.setAttribute("role", "img");
      svg.setAttribute("aria-labelledby", "pd-svg-title pd-svg-desc");
      svg.setAttribute("class", "pd-svg");
      svg.appendChild(sv("title", { id: "pd-svg-title" }, "Pedigree diagram"));
      svg.appendChild(sv("desc", { id: "pd-svg-desc" }, fam.persons.length + " people in " + layout.generations + " generations. The table above lists every person, and is the text version of this diagram."));
      const line = function (x1, y1, x2, y2, cls) { svg.appendChild(sv("line", { x1: x1, y1: y1, x2: x2, y2: y2, class: cls || "pd-line" })); };
      layout.couples.forEach(function (c) {
        const f = c.father && pos.get(c.father), m = c.mother && pos.get(c.mother);
        let mx, my;
        if (f && m) {
          const y = f.y;
          line(f.x + R, y, m.x - R, y);
          if (c.consanguineous) line(f.x + R, y + 5, m.x - R, y + 5);
          mx = (f.x + m.x) / 2; my = y;
        } else { const one = f || m; if (!one) return; mx = one.x; my = one.y + R; }
        const kids = c.children.map(function (id) { return pos.get(id); }).filter(Boolean);
        if (!kids.length) return;
        const barY = my + 56;
        line(mx, my, mx, barY);
        const xs = kids.map(function (k) { return k.x; }).concat([mx]);
        line(Math.min.apply(null, xs), barY, Math.max.apply(null, xs), barY);
        kids.forEach(function (k) { line(k.x, barY, k.x, k.y - R); });
      });
      layout.nodes.forEach(function (n) {
        const p = pos.get(n.id);
        const g = sv("g", { class: "pd-node", "data-affected": n.status === "A" ? "yes" : n.status === "N" ? "no" : "unknown" });
        const cls = "pd-sym" + (n.status === "A" ? " pd-sym-affected" : "") + (n.status === "?" ? " pd-sym-unknown" : "");
        if (n.sex === "M") g.appendChild(sv("rect", { x: p.x - R, y: p.y - R, width: 2 * R, height: 2 * R, class: cls }));
        else if (n.sex === "F") g.appendChild(sv("circle", { cx: p.x, cy: p.y, r: R, class: cls }));
        else g.appendChild(sv("polygon", { points: [p.x + "," + (p.y - R - 4), (p.x + R + 4) + "," + p.y, p.x + "," + (p.y + R + 4), (p.x - R - 4) + "," + p.y].join(" "), class: cls }));
        if (n.status === "?") g.appendChild(sv("text", { x: p.x, y: p.y + 5, class: "pd-mark", "text-anchor": "middle" }, "?"));
        g.appendChild(sv("text", { x: p.x, y: p.y + R + 18, class: "pd-label", "text-anchor": "middle" }, n.id));
        if (n.proband) g.appendChild(sv("text", { x: p.x, y: p.y + R + 32, class: "pd-label pd-proband-label", "text-anchor": "middle" }, "proband")); // below the id: above the symbol runs the line from the parents
        svg.appendChild(g);
      });
      layout.nodes.forEach(function (n) {
        if (!n.mzTwinOf || n.id > n.mzTwinOf || !pos.has(n.mzTwinOf)) return;
        const a = pos.get(n.id), b = pos.get(n.mzTwinOf);
        line(a.x, a.y - R - 14, b.x, b.y - R - 14, "pd-line pd-twin");
      });
      host.appendChild(svg);
    }

    function renderOutputs() {
      const hidden = fam.persons.some(function (p) { return !MEMBER_ID.test(p.id); });
      const checks = validate(fam, { maxPersons: settings.sizeCap });
      const n = countBySeverity(checks);
      const sum = summarize(fam, checks);
      let verdict;
      if (!fam.persons.length) verdict = "No people yet. Nothing was checked.";
      else if (n.error) verdict = "Structure check: " + n.error + (n.error === 1 ? " error" : " errors") + ", " + n.warn + (n.warn === 1 ? " warning" : " warnings") + ", " + n.info + (n.info === 1 ? " note" : " notes") +
        ". A later segregation step would refuse this pedigree until the errors are fixed. Nothing is computed on this page.";
      else verdict = "Structure check: no errors, " + n.warn + (n.warn === 1 ? " warning" : " warnings") + ", " + n.info + (n.info === 1 ? " note" : " notes") +
        ". This page computes no segregation result and no evidence strength.";
      $("pd-verdict").textContent = verdict;
      $("pd-verdict").setAttribute("data-state", !fam.persons.length ? "empty" : n.error ? "errors" : "ok");
      replaceKids($("pd-checks"), checks.length ? checks.map(checkLine) : [el("li", { class: "pd-check pd-none", text: fam.persons.length ? "No findings." : "Nothing to check yet." })]);
      replaceKids($("pd-summary"), factList([
        ["People", String(sum.n_persons)], ["Affected", String(sum.n_affected)], ["Genotypes typed", "0 (this page collects none)"],
        ["Loop in the pedigree", sum.has_loop ? "yes" : "no"], ["Parents who share an ancestor", sum.consanguineous ? "yes" : "none found in the listed people"],
      ]));
      const layout = drawingLayout(fam);
      renderDiagram(hidden ? { settled: false, nodes: [], couples: [], generations: 0 } : layout);
      $("pd-ped").textContent = hidden ? "Not shown while an id is not a coded member id." : toPed(fam, isDemo ? SYNTHETIC_NOTICE : null);
      const built = buildCaseSpecMembers(fam);
      if (built.ok) {
        $("pd-casespec").textContent = JSON.stringify({ members: built.members }, null, 2) + "\n";
        const rowsMap = Object.keys(built.idMap).sort().map(function (k) { return el("tr", {}, [el("th", { scope: "row", text: k }), el("td", { text: built.idMap[k] })]); });
        replaceKids($("pd-idmap"), rowsMap);
        $("pd-casespec-note").textContent = "Pseudonyms: the proband is P, its father F, its mother M, everyone else S1, S2 and so on. The map stays on this page." +
          (built.lostFields.length ? " The CaseSpec member has no slot for: " + built.lostFields.join(", ") + "." : "");
      } else {
        $("pd-casespec").textContent = "Not available yet: " + built.code + ", " + built.message + " (" + built.reason.replace(/_/g, " ") + ").\n";
        replaceKids($("pd-idmap"), [el("tr", {}, [el("td", { colspan: "2", class: "pd-none", text: "No map yet." })])]);
        $("pd-casespec-note").textContent = "";
      }
      const s = intakeSuggestion(fam, checks);
      replaceKids($("pd-intake"), factList([
        ["Pedigree", s.pedigree], ["Affected relatives", s.affected_relatives || "not suggested: choose the proband first"], ["Parental consanguinity", s.parental_consanguinity],
        ["Parents available", "not suggested: whether parents can be tested is not in a pedigree"],
      ]));
      return { checks: checks, counts: n };
    }

    function render(focusId) {
      renderRows(focusId);
      return renderOutputs();
    }

    function ask(text, action, returnTo) {
      pending = { action: action, returnTo: returnTo };
      $("pd-confirm-text").textContent = text;
      $("pd-confirm").hidden = false;
      $("pd-confirm-yes").focus();
    }
    function closeConfirm(ok) {
      const p = pending;
      pending = null;
      $("pd-confirm").hidden = true;
      if (ok && p) p.action();
      else if (p && $(p.returnTo)) $(p.returnTo).focus();
      if (!ok) say("Kept what you have.");
    }
    function replaceWith(next, demo, message, returnTo) {
      const run = function () {
        fam = next; isDemo = demo;
        render(returnTo);
        say(message + " " + fam.persons.length + " people. " + countText());
      };
      if (fam.persons.length) ask("This replaces the " + fam.persons.length + " people now in the form.", run, returnTo); else run();
    }
    function countText() {
      const n = countBySeverity(validate(fam, { maxPersons: settings.sizeCap }));
      return "Checks: " + n.error + " errors, " + n.warn + " warnings, " + n.info + " notes.";
    }
    function demoFamily() {
      const parsed = parsePed(DEMO.ped_text);
      const f = parsed.family;
      f.proband = DEMO.proband;
      return f;
    }

    $("pd-add").addEventListener("click", function () {
      if (fam.persons.length >= settings.sizeCap) { say("The size cap of " + settings.sizeCap + " people is reached. Remove a person to add another."); return; }
      const id = addPerson(fam);
      if (id === null) { say("No free id is left."); return; }
      render("pd-sex-" + id);
      say("Added " + id + ". " + fam.persons.length + " people. Choose its sex, status and parents.");
    });
    $("pd-demo").addEventListener("click", function () { replaceWith(demoFamily(), true, "Loaded the synthetic example family SYN-F1.", "pd-demo"); });
    $("pd-clear").addEventListener("click", function () { replaceWith(newFamily(), false, "Cleared the form.", "pd-clear"); });
    $("pd-confirm-yes").addEventListener("click", function () { closeConfirm(true); });
    $("pd-confirm-no").addEventListener("click", function () { closeConfirm(false); });
    $("pd-proband").addEventListener("change", function () {
      fam.proband = $("pd-proband").value || null;
      render("pd-proband");
      say(fam.proband ? "Proband set to " + fam.proband + ". " + countText() : "Proband cleared. " + countText());
    });
    $("pd-consang").addEventListener("change", function () {
      const v = $("pd-consang").value;
      fam.declaredConsanguinity = v === "YES" ? true : v === "NO" ? false : null;
      render("pd-consang");
      say("Declared consanguinity: " + TRI_WORD[v] + ". " + countText());
    });

    // import
    $("pd-attest").hidden = !settings.attestationRequired;
    $("pd-attest-row").hidden = !settings.attestationRequired;
    $("pd-settings-note").textContent = "Built with these defaults, each marked DEFAULT_ASSUMED: size cap " + settings.sizeCap + " and " + (settings.attestationRequired ? "an attestation before import" : "no attestation before import") +
      " (" + DEFAULT_ASSUMED.sizeCap.split(" ")[0] + "); form and import first, no canvas editor (" + DEFAULT_ASSUMED.editor.split(" ")[0] + "); export off (" + DEFAULT_ASSUMED.export.split(" ")[0] + ").";
    $("pd-import-go").addEventListener("click", function () {
      const msg = $("pd-import-msg");
      if (settings.attestationRequired && !$("pd-attest").checked) {
        msg.textContent = "Tick the confirmation box before reading PED text.";
        msg.setAttribute("data-state", "refused");
        say(msg.textContent);
        $("pd-attest").focus();
        return;
      }
      const res = importPed($("pd-import-text").value, settings);
      if (!res.ok) {
        replaceKids(msg, [el("span", { text: "Nothing was loaded. " + res.errors.length + (res.errors.length === 1 ? " reason: " : " reasons: ") }), el("ul", { class: "pd-problems" }, res.errors.map(function (e) {
          return el("li", {}, [el("code", { text: e.code }), ": " + e.message + (e.where ? " (" + e.where + ")" : "") + "." + (e.importHint ? " " + e.importHint : "")]);
        }))]);
        msg.setAttribute("data-state", "refused");
        say("Nothing was loaded. " + res.errors.length + (res.errors.length === 1 ? " reason" : " reasons") + " are listed.");
        return;
      }
      msg.textContent = "Read " + res.family.persons.length + " people. " + (res.notes.length ? res.notes.join(" ") + " " : "") + "Choose the proband to finish.";
      msg.setAttribute("data-state", "ok");
      $("pd-import-text").value = "";
      replaceWith(res.family, false, "Read PED text.", "pd-import-go");
    });

    render();
    return {
      ok: true, errors: [], settings: settings, family: function () { return cloneFamily(fam); }, render: render, say: say,
      load: function (f, demo) { fam = cloneFamily(f); isDemo = !!demo; return render(); },
    };
  }

  function boot() {
    const doc = root.document;
    if (!doc || !doc.getElementById("pd-rows")) return null;
    return initPage(doc, {});
  }
  if (typeof document !== "undefined" && root.document === document && !root.GenoarchPedigreeNoBoot) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
  }

  return {
    SYNTHETIC_NOTICE: SYNTHETIC_NOTICE, DEFAULT_SETTINGS: DEFAULT_SETTINGS, DEFAULT_ASSUMED: DEFAULT_ASSUMED, CASESPEC_CAP: CASESPEC_CAP, MEMBER_ID: MEMBER_ID, PACKAGE_ID: PACKAGE_ID,
    ID_FORM_HINT: ID_FORM_HINT, PED_TEXT_LIMIT: PED_TEXT_LIMIT, CHECK_TABLE: CHECK_TABLE, PED_CODES: PED_CODES, FORM_BLOCKING: FORM_BLOCKING, DEMO: DEMO, identifierShape: identifierShape, newFamily: newFamily, cloneFamily: cloneFamily,
    addPerson: addPerson, removePerson: removePerson, nextId: nextId, parsePed: parsePed, toPed: toPed, importPed: importPed, validate: validate, summarize: summarize,
    countBySeverity: countBySeverity, hasLoop: hasLoop, buildCaseSpecMembers: buildCaseSpecMembers, intakeSuggestion: intakeSuggestion, drawingLayout: drawingLayout, initPage: initPage,
  };
});
