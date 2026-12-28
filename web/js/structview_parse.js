/* Genoarch structure viewer, part 1: readers. Pure functions, no DOM, no network, no clock, no storage.
 *
 *   parseStructure(text, options)  coordinate text (PDB fixed columns or mmCIF atom_site) -> { ok, structure, warnings } or { ok: false, error }
 *   readS10Result(text, options)   S10 result JSON (S10Output, or the S10 example file that wraps it) -> { ok, meta, warnings } or { ok: false, error }
 *
 * Research use only. This code reads files and describes them; it computes no score, ranks nothing and designs nothing.
 *
 * Written from the published file-format descriptions as the implementer knows them (wwPDB PDB format, version 3.x column layout; the mmCIF
 * dictionary's atom_site items). The plan files do not summarise either format, and the primary documents were NOT read in this session:
 * every column position and item name below is UNVERIFIED against its source. See docs/impl/IMP20/README.md, section "Not checked".
 *
 * Stable error codes (ERROR_CODES). Malformed or oversized input is refused whole: there is never a partial structure.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.StructViewParse = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const PARSER_VERSION = "0.1.0";
  // Limits are IMP20's own choices (not from a specification); the owner may change them. Performance on files near the limits is UNMEASURED.
  const LIMITS = Object.freeze({ maxBytes: 10000000, maxAtoms: 300000, maxResidues: 20000, maxLigandGroups: 500, maxJsonBytes: 1000000,
    maxTitleChars: 200, maxMessageChars: 10000, maxResiduesOfInterest: 20, maxSites: 20, maxSiteResidues: 500 });
  // A C-alpha to C-alpha distance above this (angstroms) between consecutive residues is drawn as a break (IMP20 heuristic; typical spacing is near 3.8).
  const BREAK_DISTANCE = 5.0;

  const ERROR_CODES = Object.freeze({
    E_EMPTY: "no text was given",
    E_NOT_TEXT: "the file looks binary, not text",
    E_TOO_LARGE: "the file is larger than the limit",
    E_TOO_MANY_ATOMS: "the file has more atoms than the limit",
    E_TOO_MANY_RESIDUES: "the file has more residues than the limit",
    E_FORMAT_UNKNOWN: "neither PDB nor mmCIF coordinates were recognised",
    E_NO_ATOMS: "no ATOM records or no atom_site loop were found",
    E_PDB_LINE_TOO_SHORT: "an ATOM or HETATM line is too short to hold coordinates",
    E_BAD_COORDINATE: "a coordinate is not a usable number",
    E_BAD_NUMBER: "an occupancy or confidence column holds text that is not a number",
    E_BAD_RESIDUE_NUMBER: "a residue number is not an integer",
    E_CIF_LOOP: "the atom_site loop has a row with the wrong number of values",
    E_CIF_FIELDS: "the atom_site loop lacks a required item",
    E_CIF_SYNTAX: "the mmCIF text has an unterminated quote or text block",
    E_NO_CALPHA: "no C-alpha atoms of polymer residues were found",
    E_JSON: "the S10 result is not valid JSON",
    E_S10_SHAPE: "the JSON does not look like an S10 result",
    E_S10_TOO_LONG: "an S10 result text field is longer than the limit",
    E_INTERNAL: "an unexpected error occurred while reading",
  });

  class ParseError extends Error {
    constructor(code, message, line) {
      super(message);
      this.code = code;
      this.line = line === undefined ? null : line;
    }
  }

  const AA3 = Object.freeze({ ALA: "A", ARG: "R", ASN: "N", ASP: "D", CYS: "C", GLN: "Q", GLU: "E", GLY: "G", HIS: "H", ILE: "I", LEU: "L", LYS: "K",
    MET: "M", PHE: "F", PRO: "P", SER: "S", THR: "T", TRP: "W", TYR: "Y", VAL: "V", SEC: "U", PYL: "O" });
  const AA_NAME = Object.freeze({ A: "Ala", R: "Arg", N: "Asn", D: "Asp", C: "Cys", Q: "Gln", E: "Glu", G: "Gly", H: "His", I: "Ile", L: "Leu", K: "Lys",
    M: "Met", F: "Phe", P: "Pro", S: "Ser", T: "Thr", W: "Trp", Y: "Tyr", V: "Val", U: "Sec", O: "Pyl", X: "unknown residue" });
  const WATER = Object.freeze({ HOH: true, WAT: true, DOD: true });
  const NUM = /^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/;
  const INT = /^[+-]?\d+$/;
  const MAX_ABS_COORD = 1000000;

  const fail = (code, message, line) => new ParseError(code, message, line);

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Builder shared by both readers: residue grouping, alternate-location rule, ligand list, counts.

  function createBuilder(limits) {
    return {
      limits, atomsRead: 0, atomsKept: 0, altlocDropped: 0, waters: 0, nonCaPolymerAtoms: 0, overflowLigands: 0,
      polymer: new Map(), order: [], hetero: new Map(), heteroOrder: [], seq: 0,
    };
  }

  function isCalpha(group, atomName, element) {
    return group === "ATOM" && atomName === "CA" && (element === "" || element === "C");
  }

  // a: { group, atomName, alt, resName, chain, num, ins, x, y, z, occ, b, element }
  function addAtom(bd, a, lineNo) {
    bd.atomsRead += 1;
    if (bd.atomsRead > bd.limits.maxAtoms) {
      throw fail("E_TOO_MANY_ATOMS", `The file has more than ${bd.limits.maxAtoms.toLocaleString("en-US")} atoms, the limit of this viewer. Nothing was drawn.`, lineNo);
    }
    if (a.group === "HETATM") {
      if (WATER[a.resName]) { bd.waters += 1; return; }
      const key = `${a.chain}|${a.num}|${a.ins}|${a.resName}`;
      let g = bd.hetero.get(key);
      if (!g) {
        if (bd.heteroOrder.length >= bd.limits.maxLigandGroups) { bd.overflowLigands += 1; return; }
        g = { chain: a.chain, num: a.num, ins: a.ins, name: a.resName, atoms: 0 };
        bd.hetero.set(key, g);
        bd.heteroOrder.push(g);
      }
      g.atoms += 1;
      return;
    }
    const key = `${a.chain}|${a.num}|${a.ins}`;
    let r = bd.polymer.get(key);
    if (!r) {
      r = { chain: a.chain, num: a.num, ins: a.ins, name: a.resName, aa: AA3[a.resName] || "X", atoms: 0, cands: [] };
      bd.polymer.set(key, r);
      bd.order.push(r);
      if (bd.order.length > bd.limits.maxResidues) {
        throw fail("E_TOO_MANY_RESIDUES", `The file has more than ${bd.limits.maxResidues.toLocaleString("en-US")} residues, the limit of this viewer. Nothing was drawn.`, lineNo);
      }
    }
    r.atoms += 1;
    bd.atomsKept += 1;
    if (isCalpha(a.group, a.atomName, a.element)) {
      bd.seq += 1;
      r.cands.push({ x: a.x, y: a.y, z: a.z, occ: a.occ, b: a.b, alt: a.alt, order: bd.seq, resName: a.resName });
    } else {
      bd.nonCaPolymerAtoms += 1;
    }
  }

  // Alternate-location rule (stated, tested): an atom with no indicator wins; otherwise the highest occupancy wins (a missing occupancy counts
  // as lower than any number); a tie goes to the candidate that appears first in the file.
  function chooseAlternate(cands) {
    let best = null;
    for (const c of cands) {
      if (best === null) { best = c; continue; }
      const cb = best.alt === "", cc = c.alt === "";
      if (cb !== cc) { if (cc) best = c; continue; }
      if (cb && cc) continue;
      const ob = best.occ === null ? -1 : best.occ, oc = c.occ === null ? -1 : c.occ;
      if (oc > ob) best = c;
    }
    return best;
  }

  function finishBuilder(bd, meta) {
    const residues = [];
    let withoutCa = 0, altDropped = 0, anyConfidence = false, anyOcc = false;
    for (const r of bd.order) {
      if (r.cands.length === 0) { withoutCa += 1; continue; }
      const c = chooseAlternate(r.cands);
      altDropped += r.cands.length - 1;
      if (c.b !== null) anyConfidence = true;
      if (c.occ !== null) anyOcc = true;
      residues.push({ chain: r.chain, num: r.num, ins: r.ins, name: c.resName || r.name, aa: AA3[c.resName || r.name] || "X", x: c.x, y: c.y, z: c.z,
        b: c.b, occ: c.occ, alt: c.alt, atoms: r.atoms, gap: null });
    }
    if (residues.length === 0) {
      throw fail("E_NO_CALPHA", "The file has atoms but no C-alpha atom of a polymer residue (ATOM records named CA). Nothing was drawn.", null);
    }
    // chains, in order of first appearance
    const chainMap = new Map(), chains = [];
    residues.forEach((r, i) => {
      let c = chainMap.get(r.chain);
      if (!c) { c = { id: r.chain, count: 0, first: r.num, last: r.num, indices: [] }; chainMap.set(r.chain, c); chains.push(c); }
      c.count += 1; c.last = r.num; c.indices.push(i);
    });
    // breaks: chain change, numbering gap, or a long C-alpha to C-alpha distance
    const gaps = [];
    for (let i = 1; i < residues.length; i++) {
      const p = residues[i - 1], q = residues[i];
      if (p.chain !== q.chain) { q.gap = { kind: "chain", missing: null, distance: null }; continue; }
      const dx = q.x - p.x, dy = q.y - p.y, dz = q.z - p.z, d = Math.sqrt(dx * dx + dy * dy + dz * dz);
      const jump = q.num - p.num;
      if (jump > 1) {
        q.gap = { kind: "numbering", missing: jump - 1, distance: round3(d) };
        gaps.push({ chain: q.chain, after: p.num, before: q.num, missing: jump - 1, distance: round3(d) });
      } else if (d > BREAK_DISTANCE) {
        q.gap = { kind: "distance", missing: null, distance: round3(d) };
        gaps.push({ chain: q.chain, after: p.num, before: q.num, missing: null, distance: round3(d) });
      }
    }
    const warnings = [];
    if (meta.models > 1) warnings.push({ code: "W_MULTIPLE_MODELS", message: `The file holds ${meta.models} models; only the first is read.` });
    if (altDropped > 0) warnings.push({ code: "W_ALTLOC_RESOLVED", message: `${altDropped} alternate-location C-alpha ${altDropped === 1 ? "entry was" : "entries were"} dropped by the stated rule (no indicator first, then highest occupancy, then first in the file).` });
    if (!anyConfidence) warnings.push({ code: "W_NO_CONFIDENCE_COLUMN", message: "The confidence column (B-factor or pLDDT) is empty in this file." });
    if (withoutCa > 0) warnings.push({ code: "W_RESIDUES_WITHOUT_CA", message: `${withoutCa} polymer ${withoutCa === 1 ? "residue has" : "residues have"} no C-alpha atom and ${withoutCa === 1 ? "is" : "are"} not drawn.` });
    if (bd.heteroOrder.length > 0) warnings.push({ code: "W_LIGANDS_NOT_DRAWN", message: `${bd.heteroOrder.length} hetero group${bd.heteroOrder.length === 1 ? " is" : "s are"} listed from HETATM records and not drawn.` });
    if (bd.overflowLigands > 0) warnings.push({ code: "W_LIGAND_LIST_TRUNCATED", message: `The hetero-group list stops at ${bd.limits.maxLigandGroups} groups; later HETATM atoms were counted only.` });
    if (gaps.length > 0) warnings.push({ code: "W_GAPS", message: `${gaps.length} ${gaps.length === 1 ? "break" : "breaks"} in the trace (numbering jumps or long C-alpha distances); drawn as dotted connectors.` });
    if (chains.some((c) => c.id === "")) warnings.push({ code: "W_BLANK_CHAIN_ID", message: "At least one chain has a blank identifier; it is shown as (blank)." });
    const structure = {
      format: meta.format, parser: `structview_parse ${PARSER_VERSION}`,
      title: meta.title, method: meta.method,
      numbering: meta.numbering,
      confidence_column: meta.confidenceColumn, // the file's column name; what it means (B-factor or pLDDT) is decided by the caller from metadata
      residues, chains: chains.map((c) => ({ id: c.id, count: c.count, first: c.first, last: c.last, indices: c.indices })), gaps,
      ligands: bd.heteroOrder.map((g) => ({ chain: g.chain, num: g.num, ins: g.ins, name: g.name, atoms: g.atoms })),
      counts: { atoms_read: bd.atomsRead, atoms_in_polymer: bd.atomsKept, ca: residues.length, residues_without_ca: withoutCa, chains: chains.length,
        hetero_groups: bd.heteroOrder.length, waters: bd.waters, models_in_file: meta.models, altloc_ca_dropped: altDropped, has_occupancy: anyOcc,
        has_confidence_column: anyConfidence },
    };
    return { ok: true, structure, warnings };
  }

  const round3 = (v) => Math.round(v * 1000) / 1000;

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // PDB fixed columns (1-based): 1-6 record, 7-11 serial, 13-16 atom name, 17 alternate location, 18-20 residue name, 22 chain, 23-26 residue number,
  // 27 insertion code, 31-38 x, 39-46 y, 47-54 z, 55-60 occupancy, 61-66 temperature factor, 77-78 element.

  function coord(field, name, lineNo) {
    const s = field.trim();
    if (!NUM.test(s)) throw fail("E_BAD_COORDINATE", `Line ${lineNo}: the ${name} coordinate "${clip(field.trim() || "(blank)", 12)}" is not a number.`, lineNo);
    const v = Number(s);
    if (!Number.isFinite(v) || Math.abs(v) > MAX_ABS_COORD) throw fail("E_BAD_COORDINATE", `Line ${lineNo}: the ${name} coordinate is outside the range of plus or minus ${MAX_ABS_COORD.toLocaleString("en-US")} angstroms.`, lineNo);
    return v;
  }

  function optNumber(field, what, lineNo) {
    const s = field.trim();
    if (s === "") return null;
    if (!NUM.test(s)) throw fail("E_BAD_NUMBER", `Line ${lineNo}: the ${what} "${clip(s, 12)}" is not a number.`, lineNo);
    const v = Number(s);
    if (!Number.isFinite(v)) throw fail("E_BAD_NUMBER", `Line ${lineNo}: the ${what} is not a finite number.`, lineNo);
    return v;
  }

  const clip = (s, n) => (s.length > n ? s.slice(0, n) + "..." : s);

  function parsePdbLines(lines, bd) {
    let models = 0, skipping = false, method = null;
    const title = [];
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i], rec = line.slice(0, 6), n = i + 1;
      if (rec === "ATOM  " || rec === "HETATM") {
        if (skipping) continue;
        if (line.length < 54) throw fail("E_PDB_LINE_TOO_SHORT", `Line ${n}: an ${rec.trim()} line has ${line.length} characters; the coordinates end at column 54.`, n);
        const x = coord(line.slice(30, 38), "x", n), y = coord(line.slice(38, 46), "y", n), z = coord(line.slice(46, 54), "z", n);
        const occ = optNumber(line.slice(54, 60), "occupancy", n), b = optNumber(line.slice(60, 66), "confidence (B-factor or pLDDT)", n);
        const numText = line.slice(22, 26).trim();
        if (!INT.test(numText)) throw fail("E_BAD_RESIDUE_NUMBER", `Line ${n}: the residue number "${clip(numText || "(blank)", 8)}" is not an integer.`, n);
        addAtom(bd, { group: rec === "ATOM  " ? "ATOM" : "HETATM", atomName: line.slice(12, 16).trim(), alt: line.slice(16, 17).trim(), resName: line.slice(17, 20).trim(),
          chain: line.slice(21, 22).trim(), num: parseInt(numText, 10), ins: line.slice(26, 27).trim(), x, y, z, occ, b, element: line.slice(76, 78).trim().toUpperCase() }, n);
      } else if (rec.startsWith("MODEL")) {
        models += 1; skipping = models > 1;
      } else if (rec.startsWith("EXPDTA") && method === null) {
        method = line.slice(10).trim() || null;
      } else if (rec.startsWith("TITLE")) {
        title.push(line.slice(10).trim());
      }
    }
    if (bd.atomsRead === 0) throw fail("E_NO_ATOMS", "No ATOM or HETATM records were found.", null);
    return { format: "pdb", models: Math.max(models, 1), title: cleanTitle(title.join(" ")), method: method === null ? null : clip(method, 120), numbering: "author (PDB columns 23 to 26)",
      confidenceColumn: "temperature factor (columns 61 to 66)" };
  }

  const cleanTitle = (s) => { const t = s.replace(/\s+/g, " ").trim(); return t === "" ? null : clip(t, LIMITS.maxTitleChars); };

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // mmCIF: a small tokenizer (comments, data_, loop_, items, single and double quotes, semicolon text blocks) and the atom_site loop.
  // Items read: group_PDB, type_symbol, label_atom_id (or auth_atom_id), label_alt_id, label_comp_id (or auth_comp_id), auth_asym_id (or label_asym_id),
  // auth_seq_id (or label_seq_id), pdbx_PDB_ins_code, Cartn_x, Cartn_y, Cartn_z, occupancy, B_iso_or_equiv, pdbx_PDB_model_num. Others are ignored.

  const QUOTED = "\u0001"; // marks a quoted token so that a quoted '_x' or 'loop_' is never taken for syntax

  function tokenizeLine(line, out, lineNo) {
    let i = 0;
    const n = line.length;
    while (i < n) {
      const ch = line.charCodeAt(i);
      if (ch === 32 || ch === 9) { i += 1; continue; }
      if (ch === 35) return; // '#' starts a comment when it begins a token
      if (ch === 39 || ch === 34) { // ' or "
        const q = line[i];
        let j = i + 1, found = -1;
        while (j < n) {
          if (line[j] === q && (j + 1 === n || line.charCodeAt(j + 1) === 32 || line.charCodeAt(j + 1) === 9)) { found = j; break; }
          j += 1;
        }
        if (found < 0) throw fail("E_CIF_SYNTAX", `Line ${lineNo}: a quoted value is not closed on its line.`, lineNo);
        out.push(QUOTED + line.slice(i + 1, found));
        i = found + 1;
        continue;
      }
      let j = i;
      while (j < n && line.charCodeAt(j) !== 32 && line.charCodeAt(j) !== 9) j += 1;
      out.push(line.slice(i, j));
      i = j;
    }
  }

  const cifNull = (v) => v === "." || v === "?";

  function parseCifLines(lines, bd) {
    let state = "idle", tags = [], row = [], pending = null, inText = false, text = [], loopKind = "other", exptlIdx = -1;
    let atomCols = null, atomRowsDone = false, blockStarted = false, models = 0, firstModel = null, method = null, titleText = null;
    const toks = [];

    const setAtomCols = (lineNo) => {
      const ix = (name) => tags.indexOf(`_atom_site.${name}`);
      const pick = (...names) => { for (const nm of names) { const k = ix(nm); if (k >= 0) return k; } return -1; };
      const cols = { x: ix("Cartn_x"), y: ix("Cartn_y"), z: ix("Cartn_z"), group: ix("group_PDB"), atom: pick("label_atom_id", "auth_atom_id"),
        alt: ix("label_alt_id"), comp: pick("auth_comp_id", "label_comp_id"), chain: pick("auth_asym_id", "label_asym_id"), seq: pick("auth_seq_id", "label_seq_id"),
        ins: ix("pdbx_PDB_ins_code"), occ: ix("occupancy"), b: ix("B_iso_or_equiv"), model: ix("pdbx_PDB_model_num"), type: ix("type_symbol") };
      const missing = [["Cartn_x", cols.x], ["Cartn_y", cols.y], ["Cartn_z", cols.z], ["label_atom_id or auth_atom_id", cols.atom], ["label_comp_id or auth_comp_id", cols.comp],
        ["auth_asym_id or label_asym_id", cols.chain], ["auth_seq_id or label_seq_id", cols.seq]].filter((m) => m[1] < 0).map((m) => m[0]);
      if (missing.length) throw fail("E_CIF_FIELDS", `Line ${lineNo}: the atom_site loop lacks ${missing.join(", ")}.`, lineNo);
      cols.numbering = tags.indexOf("_atom_site.auth_seq_id") >= 0 ? "author (auth_seq_id)" : "label (label_seq_id)";
      cols.chainName = tags.indexOf("_atom_site.auth_asym_id") >= 0 ? "auth_asym_id" : "label_asym_id";
      return cols;
    };

    const atomRow = (r, lineNo) => {
      const c = atomCols;
      if (c.model >= 0 && !cifNull(r[c.model])) {
        const m = r[c.model];
        if (firstModel === null) firstModel = m;
        if (m !== firstModel) { if (!bd.seenModels) bd.seenModels = new Set([firstModel]); bd.seenModels.add(m); return; }
      }
      const val = (k) => (k < 0 ? "" : cifNull(r[k]) ? "" : r[k]);
      const x = coord(r[c.x], "x", lineNo), y = coord(r[c.y], "y", lineNo), z = coord(r[c.z], "z", lineNo);
      const occ = c.occ < 0 || cifNull(r[c.occ]) ? null : optNumber(r[c.occ], "occupancy", lineNo);
      const b = c.b < 0 || cifNull(r[c.b]) ? null : optNumber(r[c.b], "confidence (B_iso_or_equiv)", lineNo);
      const seqText = val(c.seq);
      const group = c.group < 0 ? "ATOM" : val(c.group).toUpperCase() === "HETATM" ? "HETATM" : "ATOM";
      // a non-polymer atom may have no label_seq_id ('.'); its number is not used for anything but the group key
      if (!INT.test(seqText) && group === "ATOM") throw fail("E_BAD_RESIDUE_NUMBER", `Line ${lineNo}: the residue number "${clip(seqText || "(none)", 8)}" is not an integer.`, lineNo);
      addAtom(bd, { group, atomName: val(c.atom), alt: val(c.alt), resName: val(c.comp), chain: val(c.chain), num: INT.test(seqText) ? parseInt(seqText, 10) : 0,
        ins: val(c.ins), x, y, z, occ, b, element: val(c.type).toUpperCase() }, lineNo);
    };

    const endLoop = () => {
      if (state === "loopvals" && row.length !== 0) {
        if (loopKind === "atom") throw fail("E_CIF_LOOP", `The atom_site loop ends in the middle of a row (${row.length} of ${tags.length} values).`, null);
      }
      if (loopKind === "atom") atomRowsDone = true;
      state = "idle"; tags = []; row = []; loopKind = "other"; exptlIdx = -1;
    };

    const onToken = (tok, lineNo) => {
      const quoted = tok.charCodeAt(0) === 1;
      const raw = quoted ? tok.slice(1) : tok;
      if (!quoted) {
        if (raw.length >= 5 && raw.slice(0, 5).toLowerCase() === "data_") {
          if (state === "loopvals" || state === "looptags") endLoop();
          if (blockStarted && atomCols !== null) { atomRowsDone = true; }
          blockStarted = true; pending = null; return;
        }
        if (raw.toLowerCase() === "loop_") {
          if (state === "loopvals" || state === "looptags") endLoop();
          state = "looptags"; tags = []; row = []; pending = null; return;
        }
        if (raw.charCodeAt(0) === 95) { // '_' item name
          if (state === "looptags") { tags.push(raw); return; }
          if (state === "loopvals") endLoop();
          pending = raw; return;
        }
      }
      // a value
      if (state === "looptags") {
        state = "loopvals";
        const isAtom = tags.length > 0 && tags[0].startsWith("_atom_site.");
        loopKind = isAtom && !atomRowsDone && atomCols === null ? "atom" : "other";
        if (loopKind === "atom") atomCols = setAtomCols(lineNo);
        exptlIdx = tags.indexOf("_exptl.method");
        row = [];
      }
      if (state === "loopvals") {
        if (loopKind === "atom") {
          row.push(raw);
          if (row.length === tags.length) { atomRow(row, lineNo); row = []; }
        } else if (exptlIdx >= 0) {
          row.push(raw);
          if (row.length === tags.length) { if (method === null && !cifNull(row[exptlIdx])) method = row[exptlIdx]; row = []; }
        }
        return;
      }
      if (pending !== null) {
        if (pending === "_exptl.method" && method === null && !cifNull(raw)) method = raw;
        else if (pending === "_struct.title" && titleText === null && !cifNull(raw)) titleText = raw;
        pending = null;
      }
    };

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i], n = i + 1;
      if (inText) {
        if (line.charCodeAt(0) === 59) { inText = false; onToken(QUOTED + text.join(" "), n); text = []; } else if (text.length < 200) text.push(line);
        continue;
      }
      if (line.length === 0) continue;
      const c0 = line.charCodeAt(0);
      if (c0 === 59) { inText = true; text = [line.slice(1)]; continue; }
      if (c0 === 35) continue;
      if (loopFast(line, state, loopKind, tags, atomCols, row)) {
        // fast path: an atom_site row on one line with no quote characters
        const parts = line.trim().split(/\s+/);
        if (parts.length === tags.length) { atomRow(parts, n); continue; }
      }
      toks.length = 0;
      tokenizeLine(line, toks, n);
      for (let k = 0; k < toks.length; k++) onToken(toks[k], n);
    }
    if (inText) throw fail("E_CIF_SYNTAX", "A semicolon text block is not closed before the end of the file.", null);
    if (state === "loopvals" || state === "looptags") endLoop();
    if (atomCols === null) throw fail("E_NO_ATOMS", "No atom_site loop was found in the mmCIF text.", null);
    if (bd.atomsRead === 0) throw fail("E_NO_ATOMS", "The atom_site loop holds no atoms.", null);
    models = bd.seenModels ? bd.seenModels.size : 1;
    return { format: "mmcif", models, title: titleText === null ? null : cleanTitle(titleText), method: method === null ? null : clip(method, 120), numbering: atomCols.numbering,
      confidenceColumn: "B_iso_or_equiv" };
  }

  // A one-line atom_site row (no quotes) in the middle of a loop: skip the tokenizer.
  function loopFast(line, state, loopKind, tags, atomCols, row) {
    return state === "loopvals" && loopKind === "atom" && atomCols !== null && tags.length > 0 && row.length === 0 && line.indexOf("'") < 0 && line.indexOf('"') < 0 && line.charCodeAt(0) !== 95
      && line.charCodeAt(0) !== 108 && line.charCodeAt(0) !== 76 && line.charCodeAt(0) !== 100 && line.charCodeAt(0) !== 68;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------

  function detectFormat(text) {
    const head = text.slice(0, 200000);
    if (/^\s*[{[]/.test(head)) return "json";
    if (/^_atom_site\./m.test(head) || /^data_/m.test(head) || /^loop_/m.test(head)) return /_atom_site\./.test(text) ? "mmcif" : "cif-without-atoms";
    if (/^(ATOM  |HETATM)/m.test(head)) return "pdb";
    if (/^(HEADER|TITLE |REMARK|CRYST1|MODEL |EXPDTA|COMPND|SEQRES)/m.test(head)) return "pdb";
    return "unknown";
  }

  function parseStructure(text, options) {
    const opt = Object.assign({}, LIMITS, options || {});
    try {
      if (typeof text !== "string" || text.trim() === "") throw fail("E_EMPTY", "No coordinate text was given.", null);
      const bytes = typeof opt.byteLength === "number" ? opt.byteLength : text.length;
      if (bytes > opt.maxBytes) {
        throw fail("E_TOO_LARGE", `The file is ${(bytes / 1e6).toFixed(1)} MB; this viewer reads files up to ${(opt.maxBytes / 1e6).toFixed(0)} MB. Nothing was drawn.`, null);
      }
      if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
      if (text.slice(0, 4096).indexOf("\u0000") >= 0) throw fail("E_NOT_TEXT", "The file contains NUL bytes: it looks binary, not PDB or mmCIF text.", null);
      const kind = detectFormat(text);
      if (kind === "json") throw fail("E_FORMAT_UNKNOWN", "This looks like JSON, not coordinates. An S10 result goes in the S10 result box.", null);
      if (kind === "unknown") throw fail("E_FORMAT_UNKNOWN", "Neither PDB (ATOM lines) nor mmCIF (an atom_site loop) was recognised.", null);
      if (kind === "cif-without-atoms") throw fail("E_NO_ATOMS", "The mmCIF text has no atom_site loop.", null);
      const lines = text.split(/\r\n|\n|\r/);
      const bd = createBuilder({ maxAtoms: opt.maxAtoms, maxResidues: opt.maxResidues, maxLigandGroups: opt.maxLigandGroups });
      const meta = kind === "pdb" ? parsePdbLines(lines, bd) : parseCifLines(lines, bd);
      return finishBuilder(bd, meta);
    } catch (e) {
      if (e instanceof ParseError) return { ok: false, error: { code: e.code, message: e.message, line: e.line } };
      return { ok: false, error: { code: "E_INTERNAL", message: "An unexpected error occurred while reading the text. Nothing was drawn.", line: null } };
    }
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // S10 result reader. Closed vocabularies come from S10 sections 2, 4, 5, 7 and S10V sections 4 and 8; a value outside them is kept as text
  // and reported as unrecognised, never trusted. case_id and any other identifier of the S10 input are never read.

  const DETAIL_CODES = Object.freeze(["no_structure", "coverage_gap_unpredictable", "variant_residue_mismatch", "low_structural_confidence", "disordered_region",
    "no_site_above_threshold", "use_restricted_input", "input_out_of_domain"]);
  const STAGES = Object.freeze(["structure", "site"]);
  const TIERS = Object.freeze(["E1", "E2", "M", "P", "U"]);
  const SOURCES = Object.freeze(["pdb", "afdb", "esmfold", "user_upload"]);
  const BASES = Object.freeze(["observed_ligand", "uniprot_curated", "detector_consensus", "detector_single", "predicted_pose"]);
  const KNOWN_FLAGS = Object.freeze(["no_ligands_modelled", "low_plddt_band", "disordered_region", "pdb_revised_after_asof", "predictor_postdates_asof", "sifts_degraded",
    "isoform_numbering", "predicted_pose_from_file", "use_restricted_input"]);
  const DATE = /^\d{4}-\d{2}-\d{2}$/;

  const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
  const str = (v, max) => (typeof v === "string" ? clip(v.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, ""), max || 200) : null);
  const num = (v, lo, hi) => (typeof v === "number" && Number.isFinite(v) && v >= lo && v <= hi ? v : null);
  const date = (v) => (typeof v === "string" && DATE.test(v) ? v : null);

  function readS10Result(text, options) {
    const opt = Object.assign({}, LIMITS, options || {});
    const warnings = [];
    try {
      if (typeof text !== "string" || text.trim() === "") throw fail("E_EMPTY", "No S10 result text was given.", null);
      if (text.length > opt.maxJsonBytes) throw fail("E_TOO_LARGE", `The S10 result is larger than ${(opt.maxJsonBytes / 1e6).toFixed(0)} MB.`, null);
      let doc;
      try { doc = JSON.parse(text.charCodeAt(0) === 0xfeff ? text.slice(1) : text); } catch (e) { throw fail("E_JSON", "The S10 result is not valid JSON.", null); }
      if (!isObj(doc)) throw fail("E_S10_SHAPE", "The S10 result must be a JSON object.", null);
      const out = isObj(doc.output) ? doc.output : doc;
      const inp = isObj(doc.input) ? doc.input : null;
      if (!isObj(out.gate)) throw fail("E_S10_SHAPE", "There is no gate object: this does not look like an S10 result (S10Output has structure, sites, gate and provenance).", null);
      const warn = (code, message) => warnings.push({ code, message });
      const closed = (v, list, what) => {
        if (v === null || v === undefined) return null;
        if (typeof v === "string" && list.indexOf(v) >= 0) return v;
        warn("W_S10_UNRECOGNISED", `The ${what} "${clip(String(v), 40)}" is not in the S10 vocabulary and is shown as unrecognised.`);
        return null;
      };

      const g = out.gate;
      const message = g.message === null || g.message === undefined ? null : typeof g.message === "string" ? g.message : null;
      if (message !== null && message.length > opt.maxMessageChars) throw fail("E_S10_TOO_LONG", "The gate message is longer than the limit.", null);
      const gate = { answered: g.answered === true ? true : g.answered === false ? false : null, stopped_at: closed(g.stopped_at, STAGES, "stop stage"),
        reason: str(g.reason, 60), detail_code: closed(g.detail_code, DETAIL_CODES, "detail code"), message,
        next_evidence: Array.isArray(g.next_evidence) ? g.next_evidence.slice(0, 10).map((e) => (isObj(e) ? { kind: str(e.kind, 60), detail: str(e.detail, 300) } : { kind: null, detail: str(e, 300) })) : [] };
      if (gate.answered === null) warn("W_S10_UNRECOGNISED", "gate.answered is missing or not true/false; the result is treated as not answered.");

      let structure = null;
      const s = out.structure;
      if (isObj(s)) {
        const c = isObj(s.confidence) ? s.confidence : {};
        const flags = Array.isArray(c.flags) ? c.flags.filter((f) => typeof f === "string").map((f) => clip(f, 60)).slice(0, 20) : [];
        const range = Array.isArray(s.uniprot_range) && s.uniprot_range.length === 2 && s.uniprot_range.every((v) => Number.isInteger(v) && v >= 0 && v <= 100000) ? s.uniprot_range.slice() : null;
        structure = {
          source: closed(s.source, SOURCES, "structure source"), entry_id: str(s.entry_id, 80), tier: closed(s.tier, TIERS, "evidence tier"), method: str(s.method, 120),
          resolution_A: num(s.resolution_A, 0, 100), released: date(s.released), uniprot_range: range, observed_fraction: num(s.observed_fraction, 0, 1),
          confidence: { estimand: str(c.estimand, 60), tau: num(c.tau, 0, 1), p: num(c.p, 0, 1), p_lower: num(c.p_lower, 0, 1), calibration_id: str(c.calibration_id, 80), flags },
          residues: (Array.isArray(s.residues) ? s.residues : []).slice(0, opt.maxResiduesOfInterest).filter(isObj).map((r) => ({
            position: Number.isInteger(r.position) && r.position >= 0 && r.position <= 100000 ? r.position : null, ref_aa: oneLetter(r.ref_aa), model_aa: oneLetter(r.model_aa),
            ref_matches: r.ref_matches === true ? true : r.ref_matches === false ? false : null, observed: r.observed === true ? true : r.observed === false ? false : null,
            plddt: num(r.plddt, 0, 100), in_site_ranks: Array.isArray(r.in_site_ranks) ? r.in_site_ranks.filter((k) => Number.isInteger(k) && k > 0).slice(0, 20) : [] })),
        };
        if (c.p !== undefined && c.p !== null && structure.confidence.p === null) warn("W_S10_UNRECOGNISED", "confidence.p is not a number from 0 to 1 and is not shown.");
      } else if (s !== null && s !== undefined) {
        warn("W_S10_UNRECOGNISED", "structure is neither an object nor null and is ignored.");
      }

      const sites = [];
      if (Array.isArray(out.sites)) {
        for (const x of out.sites.slice(0, opt.maxSites)) {
          if (!isObj(x)) continue;
          const residues = Array.isArray(x.residues) ? x.residues.filter((v) => Number.isInteger(v) && v >= 0 && v <= 100000).slice(0, opt.maxSiteResidues) : [];
          sites.push({ rank: Number.isInteger(x.rank) && x.rank > 0 ? x.rank : sites.length + 1, basis: closed(x.basis, BASES, "site basis"), residues,
            p_site: num(x.p_site, 0, 1), p_site_lower: num(x.p_site_lower, 0, 1),
            contains_query: Array.isArray(x.contains_query) ? x.contains_query.filter((v) => Number.isInteger(v)).slice(0, 20) : [] });
        }
      }

      const pv = isObj(out.provenance) ? out.provenance : {};
      const provenance = { knowledge_asof: date(pv.knowledge_asof), asof_exact: pv.asof_exact === true ? true : pv.asof_exact === false ? false : null,
        pdb_snapshot: date(pv.pdb_snapshot), sifts_snapshot: date(pv.sifts_snapshot), afdb_version: Number.isInteger(pv.afdb_version) ? pv.afdb_version : null,
        afdb_model_created: date(pv.afdb_model_created), predictor: str(pv.predictor, 60), predictor_rev: str(pv.predictor_rev, 60),
        predictor_training_cutoff: date(pv.predictor_training_cutoff), licence_class: str(pv.licence_class, 4),
        use_restrictions: Array.isArray(pv.use_restrictions) ? pv.use_restrictions.filter((v) => typeof v === "string").map((v) => clip(v, 60)).slice(0, 10) : [],
        contamination_flags: Array.isArray(pv.contamination_flags) ? pv.contamination_flags.filter((v) => typeof v === "string").map((v) => clip(v, 60)).slice(0, 10) : [] };

      // residues of interest: the S10 input's residue queries first, else the structure's residue context. Position, reference and alternative residue only.
      const queries = [];
      const q = inp && Array.isArray(inp.residues) ? inp.residues : [];
      for (const r of q.slice(0, opt.maxResiduesOfInterest)) {
        if (isObj(r) && Number.isInteger(r.position) && r.position >= 0 && r.position <= 100000) queries.push({ position: r.position, ref_aa: oneLetter(r.ref_aa), alt_aa: oneLetter(r.alt_aa) });
      }
      if (queries.length === 0 && structure) {
        for (const r of structure.residues) if (r.position !== null) queries.push({ position: r.position, ref_aa: r.ref_aa, alt_aa: null });
      }

      const knownFlags = new Set([...(structure ? structure.confidence.flags : []), ...provenance.contamination_flags]);
      for (const f of knownFlags) if (KNOWN_FLAGS.indexOf(f) < 0) warn("W_S10_UNRECOGNISED", `The flag "${clip(f, 40)}" is not in the S10 or S10V flag list and is shown as unrecognised.`);

      return { ok: true, meta: { synthetic: doc.synthetic === true, gate, structure, sites, provenance, queries }, warnings };
    } catch (e) {
      if (e instanceof ParseError) return { ok: false, error: { code: e.code, message: e.message, line: null } };
      return { ok: false, error: { code: "E_INTERNAL", message: "An unexpected error occurred while reading the S10 result.", line: null } };
    }
  }

  const oneLetter = (v) => (typeof v === "string" && /^[A-Za-z]$/.test(v) ? v.toUpperCase() : null);

  return { PARSER_VERSION, LIMITS, BREAK_DISTANCE, ERROR_CODES, AA3, AA_NAME, DETAIL_CODES, STAGES, TIERS, SOURCES, BASES, KNOWN_FLAGS, parseStructure, readS10Result,
    chooseAlternate, detectFormat };
});
