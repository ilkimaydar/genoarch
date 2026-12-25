// Checks of the structure viewer's pure code under Node: parsers, camera maths, key map, text alternatives, renderer (with a fake canvas), contrast.
// Usage: node tests/js/structview_check.mjs            prints one PASS or FAIL line per check, then a SUMMARY line; exit code 1 on any failure
//        node tests/js/structview_check.mjs --json     prints the results as JSON (used by tests/js/test_structview.py)
//        node tests/js/structview_check.mjs --list     prints the check ids
// Inputs are the SYNTHETIC fixtures in web/data/structure_fixtures and strings written here. No network, no clock, no randomness (a seeded generator
// drives the fuzz check). The checks assert invariants, not only shapes.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const ROOT = join(here, "..", "..");
const require = createRequire(import.meta.url);
const P = require(join(ROOT, "web", "js", "structview_parse.js"));
const V = require(join(ROOT, "web", "js", "structview.js"));
const FX = join(ROOT, "web", "data", "structure_fixtures");
const fx = (name) => readFileSync(join(FX, name), "utf8");
const read = (p) => readFileSync(join(ROOT, p), "utf8");
const near = (a, b, tol, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg || "values"}: ${a} vs ${b} (tolerance ${tol})`);

function lcg(seed) { let s = seed >>> 0; return () => { s = (Math.imul(1103515245, s) + 12345) >>> 0; return (s & 0x7fffffff) / 0x80000000; }; }
const parseOk = (text, opt) => { const r = P.parseStructure(text, opt); assert.equal(r.ok, true, r.ok ? "" : `${r.error.code}: ${r.error.message}`); return r; };
const parseErr = (text, code, opt) => { const r = P.parseStructure(text, opt); assert.equal(r.ok, false, "expected a refusal"); assert.equal(r.error.code, code, r.error.message); assert.equal(r.structure, undefined, "no partial structure"); assert.ok(P.ERROR_CODES[r.error.code]); assert.ok(r.error.message.length > 10); return r; };
const metaOf = (name) => { const r = P.readS10Result(fx(name)); assert.equal(r.ok, true, JSON.stringify(r.error)); return r.meta; };
const vmOf = (pdb, s10, choice) => V.buildViewModel({ structure: pdb ? parseOk(fx(pdb)).structure : null, meta: s10 ? metaOf(s10) : null, choice: choice || {} });

// one PDB ATOM line in the fixed-column layout, for hand-made cases
function atom(serial, name, alt, res, chain, seq, x, y, z, occ, b, el, rec) {
  const f = (v, w, d) => v.toFixed(d).padStart(w);
  return `${(rec || "ATOM").padEnd(6)}${String(serial).padStart(5)} ${name.padEnd(4)}${alt}${res.padStart(3)} ${chain}${String(seq).padStart(4)}    ${f(x, 8, 3)}${f(y, 8, 3)}${f(z, 8, 3)}${f(occ, 6, 2)}${f(b, 6, 2)}          ${el.padStart(2)}`;
}
const caLine = (n, seq, x, o) => atom(n, " CA ", (o && o.alt) || " ", (o && o.res) || "ALA", (o && o.chain) || "A", seq, x, 0, 0, (o && o.occ) ?? 1, (o && o.b) ?? 50, "C");

function fakeCanvas(opts) {
  const calls = [], listeners = {}, o = opts || {};
  const FUNCS = new Set(["setTransform", "setLineDash", "fillRect", "strokeRect", "clearRect", "beginPath", "moveTo", "lineTo", "arc", "stroke", "fill", "fillText"]);
  const ctx = new Proxy({}, { get(t, k) { if (k === "measureText") return (s) => ({ width: String(s).length * 6 }); if (FUNCS.has(k)) return (...a) => { calls.push([k, ...a]); }; return t[k]; },
    set(t, k, v) { calls.push([`set:${k}`, v]); t[k] = v; return true; } });
  const canvas = { width: 0, height: 0, style: {}, getContext: () => (o.noContext ? null : ctx), setPointerCapture() {}, getBoundingClientRect: () => ({ left: 0, top: 0 }),
    addEventListener(t, fn) { (listeners[t] = listeners[t] || []).push(fn); }, removeEventListener(t, fn) { listeners[t] = (listeners[t] || []).filter((f) => f !== fn); } };
  return { canvas, calls, listeners, fire(type, ev) { for (const fn of listeners[type] || []) fn(ev); }, count() { return Object.values(listeners).reduce((n, l) => n + l.length, 0); } };
}

const CHECKS = [];
const check = (id, name, fn) => CHECKS.push({ id, name, fn });

// ----------------------------------------------------------------------------------------------------------------------------------------------
// Parsers: valid input

// Text outside angle brackets, by a plain scan: no pattern, so no nesting of tags can leave a "<" behind.
const visibleText = (markup) => { let out = "", inside = false; for (const ch of markup) { if (ch === "<") inside = true; else if (ch === ">") inside = false; else if (!inside) out += ch; } return out; };

check("P01", "PDB helix: counts, C-alpha coordinates and the confidence column match the generator's own formulae", () => {
  const { structure: s, warnings } = parseOk(fx("helix.synthetic.pdb"));
  assert.deepEqual([s.counts.atoms_read, s.counts.ca, s.counts.chains, s.counts.hetero_groups, s.counts.waters], [160, 40, 1, 0, 0]);
  assert.equal(s.format, "pdb"); assert.deepEqual(warnings, []);
  s.residues.forEach((r, i) => {
    const a = (100 * Math.PI / 180) * i;
    near(r.x, 2.3 * Math.cos(a), 0.0006, "x"); near(r.y, 2.3 * Math.sin(a), 0.0006, "y"); near(r.z, 1.5 * i, 0.0006, "z");
    near(r.b, 20 + 10 * Math.sin(i / 6), 0.0051, "b"); assert.equal(r.occ, 1); assert.equal(r.num, i + 1); assert.equal(r.alt, "");
  });
  assert.match(s.title, /SYNTHETIC IDEAL HELIX/); assert.match(s.method, /SYNTHETIC TOY/);
});

check("P02", "PDB sheet: two chains, waters counted, one hetero group listed and not among the residues", () => {
  const { structure: s, warnings } = parseOk(fx("sheet.synthetic.pdb"));
  assert.deepEqual(s.chains.map((c) => [c.id, c.count]), [["A", 12], ["B", 12]]);
  assert.equal(s.counts.waters, 3); assert.equal(s.ligands.length, 1);
  assert.deepEqual([s.ligands[0].name, s.ligands[0].atoms, s.ligands[0].chain, s.ligands[0].num], ["SYL", 5, "A", 201]);
  assert.ok(!s.residues.some((r) => r.name === "SYL" || r.name === "HOH"));
  assert.ok(warnings.some((w) => w.code === "W_LIGANDS_NOT_DRAWN"));
  // chain B runs the other way along x: its first residue sits at the far end of the strand
  assert.ok(s.residues[12].x > s.residues[23].x);
});

check("P03", "PDB complex: alternate-location rule, insertion code, numbering gap", () => {
  const { structure: s, warnings } = parseOk(fx("complex.synthetic.pdb"));
  assert.equal(s.counts.ca, 52); assert.equal(s.counts.altloc_ca_dropped, 2);
  const a5 = s.residues.find((r) => r.chain === "A" && r.num === 5), a12 = s.residues.find((r) => r.chain === "A" && r.num === 12);
  assert.equal(a5.alt, "B"); near(a5.occ, 0.6, 1e-9); // the higher occupancy wins
  assert.equal(a12.alt, "A"); near(a12.occ, 0.5, 1e-9); // equal occupancy: the first listed wins
  const i20 = s.residues.findIndex((r) => r.chain === "A" && r.num === 20 && r.ins === "");
  assert.equal(s.residues[i20 + 1].ins, "A"); assert.equal(s.residues[i20 + 1].num, 20);
  assert.deepEqual(s.gaps.map((g) => [g.chain, g.after, g.before, g.missing]), [["A", 13, 17, 3]]);
  assert.equal(s.residues.find((r) => r.num === 17).gap.kind, "numbering");
  assert.ok(warnings.some((w) => w.code === "W_ALTLOC_RESOLVED") && warnings.some((w) => w.code === "W_GAPS"));
  assert.equal(s.chains.length, 2); assert.equal(s.residues.find((r) => r.num === 101).gap.kind, "chain");
});

check("P04", "mmCIF complex reads the same residues as the PDB text; unknown items, quotes and text blocks are skipped", () => {
  const a = parseOk(fx("complex.synthetic.pdb")).structure, b = parseOk(fx("complex.synthetic.cif")).structure;
  assert.equal(b.format, "mmcif"); assert.equal(b.residues.length, a.residues.length);
  a.residues.forEach((r, i) => {
    const q = b.residues[i];
    assert.deepEqual([q.chain, q.num, q.ins, q.name, q.alt], [r.chain, r.num, r.ins, r.name, r.alt], `residue ${i}`);
    near(q.x, r.x, 1e-9); near(q.y, r.y, 1e-9); near(q.z, r.z, 1e-9); near(q.b, r.b, 1e-9); near(q.occ, r.occ, 1e-9);
  });
  assert.deepEqual(b.gaps, a.gaps); assert.equal(b.counts.hetero_groups, 1); assert.equal(b.ligands[0].name, "SYL");
  assert.match(b.title, /SYNTHETIC TOY COMPLEX OF TWO CHAINS/); assert.match(b.method, /SYNTHETIC TOY/); assert.match(b.numbering, /auth_seq_id/);
});

check("P05", "chooseAlternate: no indicator wins, then occupancy, then file order; a missing occupancy is lowest", () => {
  const c = (alt, occ, order) => ({ alt, occ, order });
  assert.equal(P.chooseAlternate([c("A", 0.9, 1), c("", 0.1, 2)]).alt, "");
  assert.equal(P.chooseAlternate([c("A", 0.4, 1), c("B", 0.6, 2)]).alt, "B");
  assert.equal(P.chooseAlternate([c("A", 0.5, 1), c("B", 0.5, 2)]).alt, "A");
  assert.equal(P.chooseAlternate([c("A", null, 1), c("B", 0.1, 2)]).alt, "B");
  assert.equal(P.chooseAlternate([c("A", null, 1), c("B", null, 2)]).alt, "A");
});

check("P06", "PDB variants: CRLF endings, a byte-order mark and a blank chain read the same", () => {
  const text = [caLine(1, 1, 0, { chain: " " }), caLine(2, 2, 3.8, { chain: " " }), caLine(3, 3, 7.6, { chain: " " })].join("\n") + "\n";
  const base = parseOk(text).structure;
  for (const t of [text.replace(/\n/g, "\r\n"), "\ufeff" + text, text.replace(/\n/g, "\r")]) {
    const s = parseOk(t).structure;
    assert.deepEqual(s.residues.map((r) => [r.num, r.x]), base.residues.map((r) => [r.num, r.x]));
  }
  assert.equal(base.chains[0].id, ""); assert.ok(parseOk(text).warnings.some((w) => w.code === "W_BLANK_CHAIN_ID"));
});

check("P07", "PDB with several models: only the first is read and a warning says so", () => {
  const text = ["MODEL        1", caLine(1, 1, 0), caLine(2, 2, 3.8), "ENDMDL", "MODEL        2", caLine(3, 1, 9), caLine(4, 2, 12.8), "ENDMDL"].join("\n");
  const r = parseOk(text);
  assert.equal(r.structure.counts.ca, 2); assert.equal(r.structure.counts.models_in_file, 2); near(r.structure.residues[0].x, 0, 1e-9);
  assert.ok(r.warnings.some((w) => w.code === "W_MULTIPLE_MODELS"));
});

// ----------------------------------------------------------------------------------------------------------------------------------------------
// Parsers: malformed input and limits (every refusal has a stable code and leaves no partial structure)

check("P08", "malformed PDB lines are refused with stable codes and line numbers", () => {
  const good = [caLine(1, 1, 0), caLine(2, 2, 3.8)];
  const bad = (i, fn) => good.map((l, k) => (k === i ? fn(l) : l)).join("\n");
  let r = parseErr(bad(1, (l) => l.slice(0, 30) + "     abc" + l.slice(38)), "E_BAD_COORDINATE"); assert.equal(r.error.line, 2); assert.match(r.error.message, /Line 2/);
  parseErr(bad(1, (l) => l.slice(0, 30) + "     NaN" + l.slice(38)), "E_BAD_COORDINATE");
  parseErr(bad(0, (l) => l.slice(0, 30) + "1.0e9999" + l.slice(38)), "E_BAD_COORDINATE");
  parseErr(bad(0, (l) => l.slice(0, 30) + "99999999" + l.slice(38)), "E_BAD_COORDINATE");
  parseErr(bad(1, (l) => l.slice(0, 40)), "E_PDB_LINE_TOO_SHORT");
  parseErr(bad(0, (l) => l.slice(0, 22) + "  1x" + l.slice(26)), "E_BAD_RESIDUE_NUMBER");
  parseErr(bad(0, (l) => l.slice(0, 54) + "  x.xx" + l.slice(60)), "E_BAD_NUMBER");
  parseErr(bad(0, (l) => l.slice(0, 60) + "  1.2.3" + l.slice(67)), "E_BAD_NUMBER");
});

check("P09", "inputs that are not coordinates are refused: empty, binary, JSON, prose, no ATOM lines, no C-alpha", () => {
  parseErr("", "E_EMPTY"); parseErr("   \n  ", "E_EMPTY"); parseErr(null, "E_EMPTY");
  parseErr(`${caLine(1, 1, 0)}\u0000\u0001`, "E_NOT_TEXT");
  parseErr('{"output": {"gate": {}}}', "E_FORMAT_UNKNOWN"); parseErr("hello, this is a note about a structure", "E_FORMAT_UNKNOWN");
  parseErr("HEADER    SYNTHETIC\nREMARK nothing else\n", "E_NO_ATOMS");
  parseErr(["data_x", "_entry.id x"].join("\n"), "E_NO_ATOMS"); // recognised as mmCIF, but it holds no atom_site loop
  parseErr(atom(1, " N  ", " ", "ALA", "A", 1, 0, 0, 0, 1, 10, "N"), "E_NO_CALPHA");
  parseErr(atom(1, "CA  ", " ", "CA ", "A", 301, 0, 0, 0, 1, 10, "CA", "HETATM"), "E_NO_CALPHA"); // a calcium ion is not a C-alpha atom
});

check("P10", "malformed mmCIF: missing item, short row, open quote, open text block, no loop", () => {
  const head = ["data_t", "loop_", "_atom_site.group_PDB", "_atom_site.label_atom_id", "_atom_site.label_comp_id", "_atom_site.auth_asym_id", "_atom_site.auth_seq_id", "_atom_site.Cartn_x",
    "_atom_site.Cartn_y", "_atom_site.Cartn_z", "_atom_site.B_iso_or_equiv"];
  const row = (x) => `ATOM CA ALA A 1 ${x} 0.0 0.0 50.0`;
  parseOk([...head, row("1.0"), row("2.0").replace("A 1", "A 2")].join("\n"));
  parseErr([...head.filter((l) => !l.endsWith("Cartn_z")), row("1.0")].join("\n"), "E_CIF_FIELDS");
  parseErr([...head, row("1.0"), "ATOM CA ALA A 2 3.0 0.0"].join("\n"), "E_CIF_LOOP");
  parseErr([...head, row("1.0"), "ATOM CA 'ALA A 2 3.0 0.0 0.0 5.0"].join("\n"), "E_CIF_SYNTAX");
  parseErr([...head, row("1.0"), ";open text block", "never closed"].join("\n"), "E_CIF_SYNTAX");
  parseErr([...head, row("abc")].join("\n"), "E_BAD_COORDINATE");
  parseErr(["data_t", "_entry.id x", "loop_", "_foo.a", "_foo.b", "1 2"].join("\n"), "E_NO_ATOMS");
});

check("P11", "limits: bytes (text length or the file size given), atoms and residues are refused with clear messages; defaults are the documented ones", () => {
  assert.equal(P.LIMITS.maxBytes, 10000000); assert.equal(P.LIMITS.maxAtoms, 300000);
  const text = fx("helix.synthetic.pdb");
  let r = parseErr(text, "E_TOO_LARGE", { maxBytes: 1000 }); assert.match(r.error.message, /MB/);
  parseErr("ATOM", "E_TOO_LARGE", { byteLength: 10000001 });
  r = parseErr(text, "E_TOO_MANY_ATOMS", { maxAtoms: 100 }); assert.match(r.error.message, /Nothing was drawn/);
  parseErr(text, "E_TOO_MANY_RESIDUES", { maxResidues: 10 });
  parseOk(text, { maxAtoms: 160, maxResidues: 40 }); // exactly at the limits is allowed
  assert.ok(parseOk(text, { byteLength: 10000000 }));
});

check("P12", "every refusal code is documented, messages stay short and do not echo the input", () => {
  assert.ok(Object.keys(P.ERROR_CODES).every((c) => /^E_[A-Z0-9_]+$/.test(c)));
  const secret = ["PATIENT", "SYNTHETIC", "0001"].join("-"); // joined at run time: no key-shaped literal next to the word secret (SEC01-006)
  const r = P.parseStructure(`${secret} is not a structure ${secret}`, {});
  assert.equal(r.ok, false); assert.ok(!r.error.message.includes(secret));
  const r2 = P.parseStructure(caLine(1, 1, 0).slice(0, 30) + secret.slice(0, 8).padStart(8) + caLine(1, 1, 0).slice(38), {});
  assert.equal(r2.ok, false); assert.ok(r2.error.message.length < 200);
});

check("P13", "fuzz: 400 seeded mutations of the fixtures never throw and are either read or refused with a documented code", () => {
  const rnd = lcg(20261223), bases = [fx("complex.synthetic.pdb"), fx("complex.synthetic.cif"), fx("sheet.synthetic.pdb")];
  let ok = 0, refused = 0;
  for (let k = 0; k < 400; k++) {
    let t = bases[k % 3];
    const edits = 1 + Math.floor(rnd() * 4);
    for (let e = 0; e < edits; e++) {
      const at = Math.floor(rnd() * t.length), kind = Math.floor(rnd() * 4);
      if (kind === 0) t = t.slice(0, at) + t.slice(at + 1 + Math.floor(rnd() * 20));
      else if (kind === 1) t = t.slice(0, at) + String.fromCharCode(32 + Math.floor(rnd() * 95)) + t.slice(at);
      else if (kind === 2) t = t.slice(0, at);
      else t = t.slice(0, at) + "\n" + t.slice(at);
    }
    const r = P.parseStructure(t, {});
    if (r.ok) { ok += 1; assert.ok(r.structure.residues.every((q) => Number.isFinite(q.x + q.y + q.z))); } else { refused += 1; assert.ok(P.ERROR_CODES[r.error.code], r.error.code); assert.notEqual(r.error.code, "E_INTERNAL", `mutation ${k}`); }
  }
  assert.ok(ok > 20 && refused > 20, `ok ${ok}, refused ${refused}`);
});

check("P14", "S10 reader: the four fixtures read; case ids, ligand names and detector scores are never carried; closed vocabularies are enforced", () => {
  for (const n of ["s10_answered", "s10_abstained", "s10_no_structure", "s10_class_d"]) { const m = metaOf(`${n}.synthetic.json`); assert.ok(!JSON.stringify(m).includes("SYN-S10")); assert.equal(m.synthetic, true); }
  const a = metaOf("s10_answered.synthetic.json");
  assert.deepEqual(a.queries, [{ position: 212, ref_aa: "R", alt_aa: "W" }]); assert.equal(a.sites.length, 2); assert.equal(a.gate.answered, true); assert.equal(a.structure.tier, "E1");
  const doc = JSON.parse(fx("s10_answered.synthetic.json"));
  doc.output.sites[0].ligands_seen = ["LIGNAME-X"]; doc.output.sites[0].detectors = { p2rank: 98765.4321 }; doc.output.gate.detail_code = "made_up_code"; doc.output.structure.tier = "Z9";
  const r = P.readS10Result(JSON.stringify(doc)); assert.equal(r.ok, true);
  assert.ok(!JSON.stringify(r.meta).includes("LIGNAME-X") && !JSON.stringify(r.meta).includes("98765"));
  assert.equal(r.meta.gate.detail_code, null); assert.equal(r.meta.structure.tier, null); assert.ok(r.warnings.filter((w) => w.code === "W_S10_UNRECOGNISED").length >= 2);
  const bare = P.readS10Result(JSON.stringify(JSON.parse(fx("s10_abstained.synthetic.json")).output)); assert.equal(bare.ok, true); assert.equal(bare.meta.queries[0].position, 88);
});

check("P15", "S10 reader refusals: not JSON, not an object, no gate, message over the limit, empty", () => {
  const e = (t, code) => { const r = P.readS10Result(t); assert.equal(r.ok, false); assert.equal(r.error.code, code); assert.ok(P.ERROR_CODES[code]); };
  e("not json", "E_JSON"); e("[1,2]", "E_S10_SHAPE"); e("{}", "E_S10_SHAPE"); e('{"output": {"structure": null}}', "E_S10_SHAPE"); e("", "E_EMPTY");
  e(JSON.stringify({ gate: { answered: false, message: "x".repeat(P.LIMITS.maxMessageChars + 1) } }), "E_S10_TOO_LONG");
  e(`{"gate": {"answered": true, "message": "${"x".repeat(P.LIMITS.maxJsonBytes + 1)}"}}`, "E_TOO_LARGE");
});

// ----------------------------------------------------------------------------------------------------------------------------------------------
// Camera maths, key map, bands

check("C01", "rotation matrices are orthonormal with determinant 1, and (0, 0) is the identity", () => {
  for (const [y, p] of [[0, 0], [30, 20], [-135, 60], [90, -90], [179.5, 12.25]]) {
    const M = V.rotationMatrix(y, p);
    for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) near(M[i][0] * M[j][0] + M[i][1] * M[j][1] + M[i][2] * M[j][2], i === j ? 1 : 0, 1e-12, `row ${i}.${j}`);
    const det = M[0][0] * (M[1][1] * M[2][2] - M[1][2] * M[2][1]) - M[0][1] * (M[1][0] * M[2][2] - M[1][2] * M[2][0]) + M[0][2] * (M[1][0] * M[2][1] - M[1][1] * M[2][0]);
    near(det, 1, 1e-12, "determinant");
  }
  assert.deepEqual(V.rotationMatrix(0, 0).map((r) => r.map((v) => Math.round(v) + 0)), [[1, 0, 0], [0, 1, 0], [0, 0, 1]]);
});

check("C02", "projection: the centroid is at the canvas centre; zoom scales offsets exactly; perspective enlarges what is nearer", () => {
  const xs = [0, 10, -10, 0], ys = [0, 0, 0, 10], zs = [0, 0, 0, 0], f = V.modelFrame(xs, ys, zs);
  near(f.cx, 0, 1e-12); near(f.cy, 2.5, 1e-12); near(f.radius, Math.sqrt(106.25), 1e-9, "radius is the largest distance from the centroid");
  for (const cam of [{ yaw: 0, pitch: 0, zoom: 1 }, { yaw: 77, pitch: -33, zoom: 2.5 }]) {
    const c = V.projectPoints({ cx: 2.5, cy: 2.5, cz: 0, radius: 1 }, [2.5], [2.5], [0], cam, 600, 400);
    near(c.px[0], 300, 1e-9); near(c.py[0], 200, 1e-9);
  }
  const p1 = V.projectPoints(f, xs, ys, zs, { yaw: 0, pitch: 0, zoom: 1 }, 600, 400), p2 = V.projectPoints(f, xs, ys, zs, { yaw: 0, pitch: 0, zoom: 2 }, 600, 400);
  near(p2.px[1] - 300, 2 * (p1.px[1] - 300), 1e-9); near(p2.py[3] - 200, 2 * (p1.py[3] - 200), 1e-9);
  const q = V.projectPoints({ cx: 0, cy: 0, cz: 0, radius: 1 }, [0, 0], [0, 0], [1, -1], { yaw: 0, pitch: 0, zoom: 1 }, 400, 400);
  near(q.ps[0], 3.5 / 2.5, 1e-12); near(q.ps[1], 3.5 / 4.5, 1e-12); assert.ok(q.pz[0] > q.pz[1]);
  const m = V.projectPoints(f, xs, ys, zs, { yaw: 180, pitch: 0, zoom: 1 }, 600, 400); near(m.px[1] - 300, -(p1.px[1] - 300), 1e-9);
});

check("C03", "depth sort: segments are drawn far to near, deterministically, and chain changes are not joined", () => {
  const s = parseOk(fx("complex.synthetic.pdb")).structure, vm = V.buildViewModel({ structure: s, meta: null, choice: {} }), model = V.buildRenderModel(vm);
  for (const cam of [{ yaw: 0, pitch: 0, zoom: 1 }, { yaw: 123, pitch: -40, zoom: 1.7 }]) {
    const proj = V.projectPoints(model.frame, model.xs, model.ys, model.zs, cam, 480, 340), list = V.buildDrawList(model, proj), again = V.buildDrawList(model, proj);
    assert.deepEqual(list, again);
    for (let k = 1; k < list.length; k++) assert.ok(list[k - 1].z <= list[k].z, `order at ${k}`);
    assert.ok(!list.some((g) => model.gap[g.j] === 1), "no segment across a chain change");
    assert.equal(list.length, model.n - 1 - model.gap.filter((g) => g === 1).length);
    assert.ok(list.filter((g) => g.broken).length === 1, "the numbering gap is drawn as a dotted connector");
  }
});

check("C04", "camera: wrap, clamp, defaults, actions, fine steps, zoom round trip, reset", () => {
  assert.deepEqual(V.normaliseCamera({ yaw: 370, pitch: 0, zoom: 1 }), { yaw: 10, pitch: 0, zoom: 1 });
  assert.equal(V.normaliseCamera({ yaw: -190, pitch: 0, zoom: 1 }).yaw, 170); assert.equal(V.normaliseCamera({ yaw: 180 }).yaw, 180); assert.equal(V.normaliseCamera({ yaw: -180 }).yaw, 180);
  assert.equal(V.normaliseCamera({ yaw: 0, pitch: 500, zoom: 1 }).pitch, 90); assert.equal(V.normaliseCamera({ yaw: 0, pitch: -500, zoom: 1 }).pitch, -90);
  assert.equal(V.normaliseCamera({ zoom: 99 }).zoom, 8); assert.equal(V.normaliseCamera({ zoom: 0 }).zoom, 0.25);
  assert.deepEqual(V.normaliseCamera({ yaw: NaN, pitch: undefined, zoom: "x" }), V.DEFAULT_CAMERA); assert.deepEqual(V.normaliseCamera(null), V.DEFAULT_CAMERA);
  const c = V.DEFAULT_CAMERA;
  assert.equal(V.applyAction(c, "yaw+").yaw, 45); assert.equal(V.applyAction(c, "yaw-", true).yaw, 25); assert.equal(V.applyAction(c, "pitch+").pitch, 35); assert.equal(V.applyAction(c, "pitch-", true).pitch, 15);
  near(V.applyAction(V.applyAction(c, "zoom+"), "zoom-").zoom, 1, 0.002);
  let z = c; for (let i = 0; i < 40; i++) z = V.applyAction(z, "zoom+"); assert.equal(z.zoom, 8);
  for (let i = 0; i < 40; i++) z = V.applyAction(z, "zoom-"); assert.equal(z.zoom, 0.25);
  assert.deepEqual(V.applyAction({ yaw: 100, pitch: -50, zoom: 3 }, "reset"), V.DEFAULT_CAMERA);
  assert.deepEqual(V.applyAction(c, "no-such-action"), c);
});

check("C05", "key map: every documented key does its action; browser shortcuts, Tab and other keys are never taken", () => {
  assert.equal(V.KEYMAP.length, 7); assert.equal(new Set(V.KEYMAP.map((r) => r.action)).size, 7);
  for (const row of V.KEYMAP) for (const k of row.keys) { const a = V.keyAction({ key: k }); assert.equal(a.action, row.action, k); assert.equal(a.fine, false); assert.ok(row.label && row.does); }
  assert.equal(V.keyAction({ key: "ArrowLeft", shiftKey: true }).fine, true); assert.equal(V.keyAction({ key: "+", shiftKey: true }).fine, false);
  for (const k of ["+", "-", "0", "ArrowUp", "Home"]) for (const m of ["ctrlKey", "altKey", "metaKey"]) assert.equal(V.keyAction({ key: k, [m]: true }), null, `${m}+${k}`);
  for (const k of ["Tab", "Enter", " ", "Escape", "a", "ArrowLeftX", "PageUp", ""]) assert.equal(V.keyAction({ key: k }), null, k);
  assert.equal(V.keyAction(null), null);
});

check("C06", "confidence bands: edges use greater-than, none for a missing value", () => {
  const f = (v) => V.bandIndex(v);
  assert.deepEqual([100, 90.01, 90, 70.01, 70, 50.01, 50, 49.99, 0].map(f), [0, 0, 1, 1, 2, 2, 3, 3, 3]);
  assert.deepEqual([null, undefined, NaN, "90", Infinity].map(f), [-1, -1, -1, -1, -1]);
  assert.deepEqual(V.BANDS.map((b) => b.key), ["VH", "C", "L", "VL"]); assert.deepEqual(V.BAND_EDGES, [90, 70, 50]);
  assert.deepEqual(Object.values(V.PALETTES.standard.bands), ["#0053D6", "#65CBF3", "#FFDB13", "#FF7D45"]);
});

check("C07", "picking: the nearest projected residue within the radius, else none", () => {
  const proj = { px: Float64Array.of(10, 50, 52), py: Float64Array.of(10, 50, 50), pz: Float64Array.of(0, -1, 1) };
  assert.equal(V.pickNearest(proj, 11, 11, 14), 0); assert.equal(V.pickNearest(proj, 100, 100, 14), -1); assert.equal(V.pickNearest(proj, 50.4, 50, 14), 1);
  assert.equal(V.pickNearest(proj, 51, 50, 14), 2, "on a tie the residue nearer the viewer is taken"); assert.equal(V.pickNearest(proj, 51, 50, 0.5), -1);
});

// ----------------------------------------------------------------------------------------------------------------------------------------------
// Renderer behind its interface, with a fake canvas

check("R01", "renderer interface: load, setView, highlight, describe, destroy exist; a missing 2D context is reported, not thrown", () => {
  const { canvas } = fakeCanvas(), r = V.createCanvasRenderer(canvas);
  for (const m of ["load", "setView", "highlight", "describe", "destroy"]) assert.equal(typeof r[m], "function", m);
  assert.equal(r.available, true); assert.match(r.describe(), /No structure is loaded/);
  const none = V.createCanvasRenderer(fakeCanvas({ noContext: true }).canvas); assert.equal(none.available, false);
  none.load(null); none.setView({ yaw: 5 }); none.highlight({}); none.resize(300, 200); none.destroy();
});

check("R02", "renderer: pixel ratio scales the backing store, resize redraws, bonds get a casing and a fill, breaks one dotted line", () => {
  const vm = vmOf("complex.synthetic.pdb", null), model = V.buildRenderModel(vm);
  const { canvas, calls } = fakeCanvas(), r = V.createCanvasRenderer(canvas, { devicePixelRatio: 2 });
  r.resize(480, 340); assert.deepEqual([canvas.width, canvas.height, canvas.style.width, canvas.style.height], [960, 680, "480px", "340px"]);
  r.setColourMode("uniform"); calls.length = 0; r.load(model);
  const strokes = calls.filter((c) => c[0] === "stroke").length, bonds = model.n - 1 - model.gap.filter((g) => g === 1).length - model.gap.filter((g) => g === 2).length, breaks = model.gap.filter((g) => g === 2).length;
  const chainLabelBoxes = model.chains.length > 1 ? model.chains.length : 0;
  assert.equal(strokes, bonds * 2 + breaks + chainLabelBoxes * 0 + 0, "casing and fill per bond, one stroke per break (labels use strokeRect)");
  assert.ok(calls.some((c) => c[0] === "setTransform" && c[1] === 2));
  r.resize(300, 200); assert.equal(canvas.width, 600); assert.equal(canvas.style.width, "300px");
  const dpr1 = fakeCanvas(), r1 = V.createCanvasRenderer(dpr1.canvas, { devicePixelRatio: 0.5 }); r1.resize(200, 150); assert.equal(dpr1.canvas.width, 200);
  const big = fakeCanvas(), r3 = V.createCanvasRenderer(big.canvas, { devicePixelRatio: 9 }); r3.resize(200, 150); assert.equal(big.canvas.width, 600);
});

check("R03", "renderer: no timers, no animation frames, no automatic motion; destroy removes every listener and stops drawing", () => {
  const spied = { setTimeout: 0, setInterval: 0, requestAnimationFrame: 0 }, saved = {};
  for (const k of Object.keys(spied)) { saved[k] = globalThis[k]; globalThis[k] = (...a) => { spied[k] += 1; return 0; }; }
  try {
    const vm = vmOf("p0syn1_trace.synthetic.pdb", "s10_answered.synthetic.json"), model = V.buildRenderModel(vm);
    const fc = fakeCanvas(), r = V.createCanvasRenderer(fc.canvas);
    assert.ok(fc.count() >= 4, "pointer listeners attached");
    r.resize(400, 300); r.load(model); r.setView({ yaw: 90 }); r.highlight({ variants: [{ index: 3, label: "x" }], sites: [{ rank: 1, indices: [1, 2], dashed: false }] }); r.setPalette("grey"); r.setColourMode("chain");
    const n = fc.calls.length; r.destroy(); assert.equal(fc.count(), 0, "listeners removed"); r.setView({ yaw: 10 }); r.highlight({}); r.resize(200, 200); assert.equal(fc.calls.length, n, "no drawing after destroy");
  } finally { for (const k of Object.keys(spied)) globalThis[k] = saved[k]; }
  assert.deepEqual(spied, { setTimeout: 0, setInterval: 0, requestAnimationFrame: 0 });
});

check("R04", "renderer: a stopped result is drawn muted, sites dashed or hidden by state, labels say predicted", () => {
  const stop = vmOf("p0syn2_model.synthetic.pdb", "s10_abstained.synthetic.json"), fc = fakeCanvas(), r = V.createCanvasRenderer(fc.canvas);
  r.resize(480, 340); r.load(V.buildRenderModel(stop)); r.highlight({ muted: stop.muted, sites: [] });
  const alphas = fc.calls.filter((c) => c[0] === "set:globalAlpha").map((c) => c[1]);
  assert.ok(alphas.includes(0.5), "muted drawing uses half opacity"); assert.equal(stop.muted, true); assert.equal(stop.sites.length, 0);
  const ans = vmOf("p0syn1_trace.synthetic.pdb", "s10_answered.synthetic.json"); assert.equal(ans.muted, false); assert.ok(ans.sites.every((s) => s.dashed === false));
  const cd = vmOf("complex.synthetic.pdb", "s10_class_d.synthetic.json"); assert.equal(cd.state, "site_stop");
  fc.calls.length = 0; r.load(V.buildRenderModel(ans)); r.highlight({ sites: ans.sites.map((s) => ({ rank: s.rank, indices: s.indices, dashed: s.dashed })), variants: [{ index: ans.variants[0].index, label: "R212 variant position" }] });
  const texts = fc.calls.filter((c) => c[0] === "fillText").map((c) => c[1]); assert.ok(texts.some((t) => /^S1 predicted/.test(t)) && texts.some((t) => /variant position/.test(t)));
});

check("R06", "renderer: labels never overlap one another, stay inside the canvas, and the origin label keeps its corner", () => {
  const vm = vmOf("p0syn1_trace.synthetic.pdb", "s10_answered.synthetic.json"), fc = fakeCanvas(), r = V.createCanvasRenderer(fc.canvas);
  r.resize(480, 340); r.load(V.buildRenderModel(vm), { yaw: 30, pitch: 20, zoom: 1 });
  r.highlight({ variants: [{ index: vm.variants[0].index, label: "R212 variant position" }], sites: vm.sites.map((s) => ({ rank: s.rank, indices: s.indices, dashed: s.dashed })), kindLabel: vm.kind.label, showVariant: true, showSites: true });
  for (const cam of [{ yaw: 30, pitch: 20, zoom: 1 }, { yaw: 0, pitch: 0, zoom: 3 }, { yaw: 200, pitch: -60, zoom: 0.5 }]) {
    fc.calls.length = 0; r.setView(cam);
    const boxes = fc.calls.filter((c) => c[0] === "fillRect" && c[4] === 18).map((c) => ({ x: c[1], y: c[2], w: c[3], h: c[4] }));
    assert.ok(boxes.length >= 4, `labels drawn: ${boxes.length}`); // two sites, the variant and the origin label
    for (let i = 0; i < boxes.length; i++) {
      const a = boxes[i]; assert.ok(a.x >= 0 && a.y >= 0 && a.x + a.w <= 480 && a.y + a.h <= 340, `label ${i} inside the canvas: ${JSON.stringify(a)}`);
      for (let j = i + 1; j < boxes.length; j++) { const b = boxes[j]; assert.ok(!(a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y), `labels ${i} and ${j} overlap at ${JSON.stringify(cam)}`); }
    }
    assert.deepEqual([boxes[boxes.length - 1].x, boxes[boxes.length - 1].y], [6, 8], "the origin label is drawn last, in its corner");
  }
});

check("R05", "renderer: dragging rotates (touch: sideways only), a click picks the nearest residue, onView reports the drag", () => {
  const vm = vmOf("helix.synthetic.pdb", null), picks = [], views = [], fc = fakeCanvas(), r = V.createCanvasRenderer(fc.canvas, { onPick: (i) => picks.push(i), onView: (c) => views.push(c) });
  r.resize(480, 340); r.load(V.buildRenderModel(vm));
  const v0 = r.getView();
  fc.fire("pointerdown", { pointerId: 1, clientX: 100, clientY: 100, pointerType: "mouse" }); fc.fire("pointermove", { pointerId: 1, clientX: 140, clientY: 120 }); fc.fire("pointerup", { pointerId: 1, clientX: 140, clientY: 120 });
  const v1 = r.getView(); near(v1.yaw - v0.yaw, 20, 1e-9); near(v1.pitch - v0.pitch, 10, 1e-9); assert.equal(views.length, 1); assert.equal(picks.length, 0);
  fc.fire("pointerdown", { pointerId: 2, clientX: 100, clientY: 100, pointerType: "touch" }); fc.fire("pointermove", { pointerId: 2, clientX: 120, clientY: 160 }); fc.fire("pointerup", { pointerId: 2, clientX: 120, clientY: 160 });
  const v2 = r.getView(); near(v2.yaw - v1.yaw, 10, 1e-9); assert.equal(v2.pitch, v1.pitch);
  const p = r.project(), target = 7;
  fc.fire("pointerdown", { pointerId: 3, clientX: p.px[target], clientY: p.py[target], pointerType: "mouse" }); fc.fire("pointerup", { pointerId: 3, clientX: p.px[target], clientY: p.py[target] });
  assert.equal(picks.length, 1); assert.ok(Math.hypot(p.px[picks[0]] - p.px[target], p.py[picks[0]] - p.py[target]) < 1e-6);
  fc.fire("pointerdown", { pointerId: 4, clientX: 1, clientY: 1, pointerType: "mouse" }); fc.fire("pointerup", { pointerId: 4, clientX: 1, clientY: 1 }); assert.equal(picks.length, 1, "a click far from every residue picks nothing");
});

// ----------------------------------------------------------------------------------------------------------------------------------------------
// View model and text alternatives

check("T01", "answered experimental result: description gives counts, chains, breaks, the variant residue, sites as predictions and the camera; B-factors are not called confidence", () => {
  const vm = vmOf("p0syn1_trace.synthetic.pdb", "s10_answered.synthetic.json"), t = V.describeView(vm, { yaw: 30, pitch: 20, zoom: 1 });
  for (const part of ["Experimental structure", "1 chain: A with 299 residues from 20 to 340", "299 residues with a C-alpha atom", "2 breaks", "12 residues without coordinates", "10 residues without coordinates",
    "not a confidence", "Variant position: residue 212 (Arg), chain A", "position only; no effect is implied", "Candidate site S1 (a prediction;", "reported probability 0.41 (uncalibrated), lower bound 0.30", "Candidate site S2",
    "turned 30 degrees about the vertical axis and 20 degrees about the horizontal axis, at 100 percent zoom"]) assert.ok(t.includes(part), `missing: ${part}`);
  assert.ok(!t.includes("pLDDT"), "no pLDDT for an experimental file"); assert.equal(vm.state, "answered"); assert.equal(vm.banner, null);
  assert.equal(vm.variants[0].highlight, true); assert.deepEqual(vm.sites.map((s) => [s.rank, s.indices.length, s.missing]), [[1, 6, 0], [2, 3, 2]]); // site S2 names residues 99 and 100, which lie in the file's numbering gap
  assert.equal(V.describeView(vm, { yaw: 30, pitch: 20, zoom: 1 }), t, "deterministic");
});

check("T02", "predicted model stopped at the structure gate: pLDDT mean and band counts agree with the file; muted; sites not resolved; no-ligands flag", () => {
  const s = parseOk(fx("p0syn2_model.synthetic.pdb")).structure, vm = vmOf("p0syn2_model.synthetic.pdb", "s10_abstained.synthetic.json");
  const mean = s.residues.reduce((a, r) => a + r.b, 0) / s.residues.length; near(vm.confidence.mean, mean, 1e-9);
  assert.equal(vm.confidence.bands.reduce((a, b) => a + b.count, 0), 410); assert.equal(vm.confidence.meaning, "plddt");
  for (const b of vm.confidence.bands) assert.equal(b.count, s.residues.filter((r) => V.BANDS[V.BANDS.findIndex((x) => x.key === b.key)] && V.bandIndex(r.b) === V.BANDS.findIndex((x) => x.key === b.key)).length);
  const t = V.describeView(vm, V.DEFAULT_CAMERA);
  for (const part of ["Predicted model (a prediction, not an observation)", "Structure-based analysis stopped", `${mean.toFixed(1)}`, "No sites are shown: the analysis stopped, which is not a finding of no site",
    "No ligands modelled", "shown muted", "Variant position: residue 88 (Gly), chain A", "pLDDT 38.5, very low band"]) assert.ok(t.includes(part), `missing: ${part}`);
  assert.equal(vm.state, "structure_stop"); assert.equal(vm.muted, true); assert.deepEqual(vm.sites, []); assert.ok(vm.flags.some((f) => f.key === "no_ligands_modelled"));
});

check("T03", "the S10 message is printed first and verbatim; with none, only the codes are printed and no message is invented", () => {
  const m = metaOf("s10_abstained.synthetic.json"), vm = V.buildViewModel({ structure: parseOk(fx("p0syn2_model.synthetic.pdb")).structure, meta: m, choice: {} });
  assert.equal(vm.banner.paragraphs[0], m.gate.message); assert.equal(vm.banner.paragraphs.length, 1);
  assert.deepEqual(vm.banner.codes, { answered: false, stopped_at: "structure", reason: "below_threshold", detail_code: "low_structural_confidence" });
  const ns = vmOf(null, "s10_no_structure.synthetic.json"); assert.deepEqual(ns.banner.paragraphs, [V.TEXT.noMessage]); assert.equal(ns.banner.codes.detail_code, "no_structure");
  assert.ok(ns.banner.nextEvidence.length === 1);
});

check("T04", "no_structure: no picture even when coordinates are also loaded; the words say it is not a finding about the protein", () => {
  const ns = vmOf(null, "s10_no_structure.synthetic.json"); assert.equal(ns.drawModel, false); assert.equal(ns.kind.key, "none");
  const t = V.describeView(ns, V.DEFAULT_CAMERA); assert.match(t, /No view is drawn/); assert.match(t, /not a finding about the protein/);
  const both = vmOf("helix.synthetic.pdb", "s10_no_structure.synthetic.json"); assert.equal(both.drawModel, false); assert.equal(both.state, "no_structure");
  const none = V.buildViewModel({ structure: null, meta: null, choice: {} }); assert.equal(none.state, "empty"); assert.equal(none.drawModel, false); assert.match(V.describeView(none, V.DEFAULT_CAMERA), /No coordinates are loaded/);
});

check("T05", "class D: labelled user-supplied, shown only, restricted, no sites, no-ligands flag", () => {
  const vm = vmOf("complex.synthetic.pdb", "s10_class_d.synthetic.json");
  assert.equal(vm.kind.key, "user_supplied"); assert.equal(vm.banner.title, "Use restricted: this input is shown only"); assert.ok(vm.banner.extra.includes(V.TEXT.classD));
  assert.deepEqual(vm.sites, []); assert.ok(vm.flags.some((f) => f.key === "no_ligands_modelled")); assert.ok(vm.provenanceRows.some((r) => r[0] === "Use restrictions (S10)" && r[1] === "no_docking_screening"));
  assert.ok(vm.provenanceRows.some((r) => r[0] === "Licence class (S10)" && r[1] === "D"));
});

check("T06", "origin label: S10 beats the user's choice, which beats the file's method field, which beats nothing; unknown never reads the column as pLDDT", () => {
  const text = (method) => ["HEADER    X", ...(method ? [`EXPDTA    ${method}`] : []), caLine(1, 1, 0, { b: 91 }), caLine(2, 2, 3.8, { b: 60 })].join("\n");
  const kind = (t, meta, choice) => V.buildViewModel({ structure: parseOk(t).structure, meta, choice: choice || {} });
  let vm = kind(text(null), null); assert.equal(vm.kind.key, "unknown"); assert.equal(vm.confidenceMeaning, "unknown"); assert.equal(vm.confidence.bands.reduce((a, b) => a + b.count, 0), 0);
  assert.match(V.describeView(vm, V.DEFAULT_CAMERA), /its meaning is unknown, so no band is applied/);
  vm = kind(text("X-RAY DIFFRACTION"), null); assert.equal(vm.kind.key, "experimental"); assert.match(vm.kind.source, /method field/); assert.equal(vm.confidenceMeaning, "bfactor");
  vm = kind(text("THEORETICAL MODEL"), null); assert.equal(vm.kind.key, "predicted"); assert.equal(vm.confidenceMeaning, "plddt");
  vm = kind(text("X-RAY DIFFRACTION"), null, { kind: "predicted" }); assert.equal(vm.kind.key, "predicted"); assert.match(vm.kind.source, /your choice/);
  vm = kind(text(null), metaOf("s10_abstained.synthetic.json"), { kind: "experimental" }); assert.equal(vm.kind.key, "predicted"); assert.match(vm.kind.source, /S10/);
  vm = kind(text("SOMETHING ELSE"), null); assert.equal(vm.kind.key, "unknown");
});

check("T07", "a residue that differs from the reference, an S10 mismatch stop or an isoform flag switch the highlight off", () => {
  const s = parseOk(fx("p0syn1_trace.synthetic.pdb")).structure, m = metaOf("s10_answered.synthetic.json");
  m.queries = [{ position: 212, ref_aa: "W", alt_aa: "R" }];
  let vm = V.buildViewModel({ structure: s, meta: m, choice: {} }); assert.equal(vm.variants[0].status, "mismatch"); assert.equal(vm.variants[0].highlight, false);
  assert.match(V.describeView(vm, V.DEFAULT_CAMERA), /differs from the reference residue in the metadata, so it is not highlighted/);
  const m2 = metaOf("s10_answered.synthetic.json"); m2.gate.detail_code = "variant_residue_mismatch"; vm = V.buildViewModel({ structure: s, meta: m2, choice: {} }); assert.equal(vm.variants[0].highlight, false);
  const m3 = metaOf("s10_answered.synthetic.json"); m3.structure.confidence.flags.push("isoform_numbering"); vm = V.buildViewModel({ structure: s, meta: m3, choice: { residue: 212 } });
  assert.equal(vm.isoform, true); assert.equal(vm.variants[0].highlight, false); assert.ok(vm.sites.every((x) => x.indices.length === 0)); assert.equal(vm.selected, null);
  const m4 = metaOf("s10_answered.synthetic.json"); m4.queries = [{ position: 5000, ref_aa: "R", alt_aa: "W" }]; vm = V.buildViewModel({ structure: s, meta: m4, choice: {} });
  assert.equal(vm.variants[0].status, "absent"); assert.match(V.describeView(vm, V.DEFAULT_CAMERA), /not present in this file, so nothing is highlighted/);
});

check("T08", "tables carry the facts of the picture: one row per residue, the file's own values, highlighted residues with their reasons", () => {
  const vm = vmOf("p0syn2_model.synthetic.pdb", "s10_abstained.synthetic.json"), t = V.residueTable(vm, 1000), s = vm.structure;
  assert.equal(t.rows.length, 410); assert.equal(t.truncated, false); assert.equal(V.residueTable(vm, 100).rows.length, 100); assert.equal(V.residueTable(vm, 100).truncated, true);
  t.rows.forEach((r, i) => { near(parseFloat(r.value), s.residues[i].b, 0.051); assert.equal(r.num, String(s.residues[i].num)); });
  assert.equal(t.rows[87].note, "variant position"); assert.match(t.rows[87].band, /^VL Very low/);
  const i = V.interestingResidues(vm); assert.equal(i.length, 1); assert.equal(i[0].num, "88"); assert.match(i[0].why, /variant position \(position only\)/);
  const a = vmOf("p0syn1_trace.synthetic.pdb", "s10_answered.synthetic.json"), ia = V.interestingResidues(a); assert.equal(ia.length, 6 + 3, "variant 212 is also in site S1 and is listed once; residues 99 and 100 of S2 have no coordinates");
  assert.equal(ia.filter((r) => /candidate site S\d \(predicted\)/.test(r.why)).length, 9); assert.ok(/variant position/.test(ia.find((r) => r.num === "212").why) && /site S1/.test(ia.find((r) => r.num === "212").why));
});

check("T09", "canary: ligand names, detector scores, case ids and rejected-entry text in an S10 result change nothing the page says", () => {
  const base = JSON.parse(fx("s10_answered.synthetic.json")), alt = JSON.parse(JSON.stringify(base));
  alt.output.sites[0].ligands_seen = ["ZZZ-A", "ZZZ-B"]; alt.output.sites[1].detectors = { p2rank: 1234.5, fpocket: -4 }; alt.input.case_id = "SYN-OTHER-9999"; alt.output.structure.rejected = ["other text"];
  const s = parseOk(fx("p0syn1_trace.synthetic.pdb")).structure;
  const say = (doc) => { const m = P.readS10Result(JSON.stringify(doc)).meta, vm = V.buildViewModel({ structure: s, meta: m, choice: { residue: 100 } });
    return JSON.stringify([V.describeView(vm, V.DEFAULT_CAMERA), V.residueTable(vm), V.interestingResidues(vm), vm.provenanceRows, vm.sites, vm.flags, vm.banner]); };
  assert.equal(say(base), say(alt));
});

check("T10", "structure_stop shows no sites, site_stop shows them dashed, answered shows them solid", () => {
  const s = parseOk(fx("p0syn1_trace.synthetic.pdb")).structure, mk = (patch) => { const m = metaOf("s10_answered.synthetic.json"); Object.assign(m.gate, patch); return V.buildViewModel({ structure: s, meta: m, choice: {} }); };
  assert.equal(mk({}).sites.length, 2); assert.equal(mk({ answered: false, stopped_at: "structure", detail_code: "low_structural_confidence" }).sites.length, 0);
  const site = mk({ answered: false, stopped_at: "site", detail_code: "no_site_above_threshold" }); assert.ok(site.sites.length === 2 && site.sites.every((x) => x.dashed)); assert.match(V.describeView(site, V.DEFAULT_CAMERA), /candidate only, not passed on/);
  assert.equal(site.banner.title, "Site stage stopped: candidates only, not passed on");
});

check("T14", "an S10 result with an empty site list reads 'not resolved' (S10V 4.5), never 'no site'; the no-ligands flag does not claim more than S10V does", () => {
  const s = parseOk(fx("p0syn1_trace.synthetic.pdb")).structure, m = metaOf("s10_answered.synthetic.json"); m.sites = [];
  const vm = V.buildViewModel({ structure: s, meta: m, choice: {} }), t = V.describeView(vm, V.DEFAULT_CAMERA);
  assert.equal(vm.state, "answered"); assert.deepEqual(vm.sites, []);
  assert.ok(t.includes("Not resolved. No candidate site is listed for this result, and that is not a finding that there are no sites."), t);
  assert.ok(!/\bno site\b/i.test(t.replace(/not a finding that there are no sites/g, "")), "no bare 'no site' claim");
  assert.match(V.TEXT.noLigands, /^No ligands modelled: a prediction can differ from an experimental map and can leave out ligands and modifications\.$/);
});

check("T11", "no information by colour alone: every band and chain style differs by pattern, width or letter in every palette, and the legend text names them", () => {
  const sig = V.BANDS.map((b) => `${b.dash.join(",")}|${b.width}`); assert.equal(new Set(sig).size, 4); assert.equal(new Set(V.BANDS.map((b) => b.key)).size, 4); assert.equal(new Set(V.BANDS.map((b) => b.pattern)).size, 4);
  assert.equal(new Set(V.CHAIN_DASH.map((d) => d.join(","))).size, V.CHAIN_DASH.length);
  for (const p of Object.values(V.PALETTES)) { assert.equal(new Set(Object.values(p.bands)).size, 4); assert.equal(new Set(p.chains).size, p.chains.length); }
  assert.ok(V.BANDS.every((b) => b.range && b.name && b.pattern));
});

check("T12", "text of the page and of every fixed string stays inside the scope: no docking, screening, affinity, ranking of compounds or design, except in the one prohibition", () => {
  const stems = /\b(dock\w*|affinit\w*|druggab\w*|virtual screen\w*|lead compound\w*|rank(?:ing)? (?:of )?compounds?|compound rank\w*|design(?:s|ed|ing)? (?:a |the |new )?(?:compound|molecule|ligand|drug|binder)\w*)\b|\bscreen(?:ing)?\b(?! reader)/gi;
  const allowedSentences = ["This viewer reads a structure. It does not dock, screen, rank compounds or design anything.", "No docking, affinity or compound ranking is part of this viewer, and this page links to no such output.",
    "Class D, shown only: never cached, never passed to docking, screening or compound steps. In this page the file stays in your browser."];
  const html = read("web/structure.html").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
  const strings = [html, ...Object.values(V.TEXT)];
  const bad = [];
  for (const s of strings) for (const sentence of s.split(/(?<=\.)\s+/)) {
    if (stems.test(sentence) && !allowedSentences.some((a) => sentence.includes(a.replace(/\.$/, "")) || a.includes(sentence.replace(/\.$/, "")))) bad.push(sentence.slice(0, 100));
    stems.lastIndex = 0;
  }
  assert.deepEqual(bad, []);
  assert.ok(html.includes("It does not dock, screen, rank compounds or design anything"), "the prohibition is on the page");
  assert.ok(/Research use only; not clinical advice/.test(html) && V.TEXT.ruo === "Research use only; not clinical advice.");
});

check("T13", "source files hold no network, storage, animation, code-evaluation or HTML-injection API", () => {
  const banned = [/\bfetch\s*\(/, /XMLHttpRequest/, /WebSocket/, /EventSource/, /sendBeacon/, /importScripts/, /\bimport\s*\(/, /\blocalStorage\b/, /\bsessionStorage\b/, /\bindexedDB\b/, /document\s*\.\s*cookie/,
    /createElement\(\s*["'](?:script|link|img|iframe|object|embed)["']/, /\beval\s*\(/, /new\s+Function\s*\(/, /\binnerHTML\b/, /\bouterHTML\b/, /insertAdjacentHTML/, /document\s*\.\s*write/,
    /requestAnimationFrame/, /setInterval/, /\bnavigator\b/, /\bBroadcastChannel\b/, /\bpostMessage\b/, /\bWorker\s*\(/, /\bwindow\.open\b/, /\blocation\s*[.=]/, /URL\.createObjectURL/, /\bhttps?:\/\//];
  for (const f of ["web/js/structview.js", "web/js/structview_parse.js"]) {
    const code = read(f).replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
    for (const rx of banned) assert.ok(!rx.test(code), `${f} matches ${rx}`);
    assert.ok((code.match(/setTimeout/g) || []).length <= 3, "timers only for the debounced description");
  }
  assert.ok(!/transition|animation/.test(read("web/css/structview.css").replace(/\/\*[\s\S]*?\*\//g, "").replace(/@media \(prefers-reduced-motion[^}]*\{[^}]*\}[^}]*\}/, "")), "no CSS motion outside the reduced-motion rule");
});

// ----------------------------------------------------------------------------------------------------------------------------------------------
// Fixtures

check("F01", "fixtures: the examples embedded in fixtures.js are exactly the files beside it; every file says it is synthetic; all of them parse", async () => {
  const sandbox = {}; vm.runInNewContext(read("web/data/structure_fixtures/fixtures.js"), sandbox, { timeout: 5000 });
  const ex = sandbox.StructViewExamples; assert.ok(Array.isArray(ex) && ex.length === 8, "eight examples"); assert.ok(Object.isFrozen(ex));
  assert.deepEqual(Array.from(ex, (e) => e.id), ["helix", "sheet", "complex_pdb", "complex_cif", "p0syn1", "p0syn2", "no_structure", "class_d"]);
  for (const e of ex) {
    if (e.coordinates_name) { assert.equal(e.coordinates, fx(e.coordinates_name), e.id); assert.match(e.coordinates_name, /\.synthetic\./); parseOk(e.coordinates); }
    else assert.equal(e.coordinates ?? null, null);
    if (e.s10_name) { assert.equal(e.s10, fx(e.s10_name), e.id); assert.equal(P.readS10Result(e.s10).ok, true); } else assert.equal(e.s10 ?? null, null);
    assert.ok(e.title.length > 10);
  }
  for (const name of ["helix", "sheet", "complex", "p0syn1_trace", "p0syn2_model"].flatMap((b) => (b === "complex" ? [`${b}.synthetic.pdb`, `${b}.synthetic.cif`] : [`${b}.synthetic.pdb`]))) assert.match(fx(name).slice(0, 400), /SYNTHETIC/, name);
  for (const name of ["s10_answered", "s10_abstained", "s10_no_structure", "s10_class_d"]) { const d = JSON.parse(fx(`${name}.synthetic.json`)); assert.equal(d.synthetic, true, name); assert.match(d.input.case_id, /^SYN-/); }
  // The only accession-shaped names are the three invented ones (P0SYN1, P0SYN2, P0SYN3); they were not looked up in UniProt (UNVERIFIED that no entry has that name).
  const shaped = (s) => (s.match(/(?<![A-Za-z0-9])(?:[A-NR-Z][0-9][A-Z][A-Z0-9]{2}[0-9]|[OPQ][0-9][A-Z0-9]{3}[0-9])(?![A-Za-z0-9])/g) || []);
  assert.deepEqual([...new Set(ex.flatMap((e) => shaped(`${e.s10 || ""}\n${e.coordinates || ""}`)))].sort(), ["P0SYN1", "P0SYN2", "P0SYN3"]);
});

// ----------------------------------------------------------------------------------------------------------------------------------------------
// Static page structure and contrast

function cssVars(css) { const root = /:root\s*\{([\s\S]*?)\}/.exec(css)[1], out = {}; for (const m of root.matchAll(/--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})/g)) out[m[1]] = m[2]; return out; }

check("A01", "contrast script: every text pair of the page is at least 4.5:1; palette casings and fills are visible; the grey ramp steps are distinct", () => {
  const vars = cssVars(read("web/css/app.css")), c = (a, b) => V.contrastRatio(vars[a], vars[b]);
  const pairs = [["ink", "bg"], ["ink", "surface"], ["ink", "accent-tint"], ["ink", "warn-tint"], ["ink-2", "bg"], ["ink-2", "surface"], ["accent", "bg"], ["accent", "surface"], ["accent", "accent-tint"],
    ["warn", "warn-tint"], ["warn", "bg"], ["bg", "accent"]];
  const low = pairs.filter(([a, b]) => c(a, b) < 4.5).map(([a, b]) => `${a} on ${b} ${c(a, b).toFixed(2)}`); assert.deepEqual(low, [], "text pairs under 4.5:1");
  const used = new Set([...read("web/css/structview.css").replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/(?:^|[;{\s])(?:color|background|border(?:-[a-z]+)?|outline|accent-color)\s*:[^;}]*/g)].flatMap((m) => [...m[0].matchAll(/var\(--([a-z0-9-]+)\)/g)].map((x) => x[1])));
  for (const u of used) assert.ok(vars[u], `structview.css uses --${u}, which app.css does not define`);
  const noRaw = read("web/css/structview.css").replace(/\/\*[\s\S]*?\*\//g, "").match(/#[0-9a-fA-F]{3,8}\b/g); assert.equal(noRaw, null, `raw colours in structview.css: ${noRaw}`);
  for (const [name, p] of Object.entries(V.PALETTES)) {
    assert.ok(V.contrastRatio(p.casing, p.background) >= 3, `${name}: casing against background`);
    assert.ok(V.contrastRatio(p.ink, p.labelBg) >= 4.5, `${name}: label text`);
    assert.ok(V.contrastRatio(p.gap, p.background) >= 3, `${name}: break connector`);
    for (const [k, fill] of Object.entries(p.bands)) assert.ok(Math.max(V.contrastRatio(fill, p.background), V.contrastRatio(fill, p.casing)) >= 3, `${name}: ${k} is visible against the background or its casing`);
    for (const fill of [p.uniform, ...p.chains]) assert.ok(Math.max(V.contrastRatio(fill, p.background), V.contrastRatio(fill, p.casing)) >= 3, `${name}: ${fill}`);
  }
  const g = V.PALETTES.grey, L = ["VH", "C", "L", "VL"].map((k) => V.relativeLuminance(g.bands[k]));
  for (let i = 1; i < 4; i++) assert.ok((L[i] + 0.05) / (L[i - 1] + 0.05) >= 1.3, `grey step ${i}`);
  const pale = V.contrastRatio(V.PALETTES.standard.bands.C, "#ffffff"); assert.ok(pale < 3 && V.contrastRatio(V.PALETTES.standard.casing, "#ffffff") >= 3, "the pale band relies on its casing, as S10V section 6 says");
  near(V.contrastRatio("#000000", "#ffffff"), 21, 1e-9, "reference pair"); near(V.contrastRatio("#777777", "#ffffff"), 4.48, 0.01, "reference pair 2");
});

check("A02", "page source: language, landmarks, headings, labels, skip links, live regions, no inline code, no positive tabindex, policy forbids requests", () => {
  const html = read("web/structure.html");
  assert.match(html, /<html lang="en">/); assert.equal((html.match(/<h1[ >]/g) || []).length, 1);
  const heads = [...html.matchAll(/<h([1-6])[ >]/g)].map((m) => +m[1]); let prev = 0; for (const h of heads) { assert.ok(h <= prev + 1, `heading level jumps to ${h} after ${prev}`); prev = h; }
  for (const tag of ["<header", "<nav", "<main", "<footer"]) assert.ok(html.includes(tag), tag);
  const skips = [...html.matchAll(/<a class="skip[^"]*" href="#([^"]+)"/g)].map((m) => m[1]); assert.deepEqual(skips, ["main", "sv-view-h"]); for (const id of skips) assert.ok(html.includes(`id="${id}"`), id);
  const controls = [...html.matchAll(/<(input|select|textarea)\b([^>]*)>/g)];
  for (const [, , attrs] of controls) { const id = /id="([^"]+)"/.exec(attrs); assert.ok(id, `control without id: ${attrs}`); assert.ok(new RegExp(`for="${id[1]}"`).test(html) || /aria-label=/.test(attrs), `no label for ${id[1]}`); }
  assert.match(html, /id="sv-status"[^>]*role="status"[^>]*aria-live="polite"/); assert.match(html, /id="sv-desc"[^>]*aria-live="polite"/); assert.match(html, /id="sv-error"[^>]*role="alert"/);
  assert.match(html, /<canvas[^>]*role="img"[^>]*aria-label=/); assert.match(html, /id="sv-stage"[^>]*tabindex="0"[^>]*aria-label=/);
  assert.ok(!/tabindex="[1-9]/.test(html) && !/autofocus/.test(html)); assert.ok(!/\sstyle=/.test(html) && !/\son[a-z]+=/.test(html) && !/<script(?![^>]*\bsrc=)/.test(html), "inline code or style would be blocked by the policy");
  const csp = /Content-Security-Policy" content="([^"]+)"/.exec(html)[1]; for (const d of ["default-src 'none'", "connect-src 'none'", "script-src 'self'", "form-action 'none'", "base-uri 'none'"]) assert.ok(csp.includes(d), d);
  assert.ok(!/unsafe-inline|unsafe-eval|https?:/.test(csp)); assert.match(html, /<meta name="referrer" content="no-referrer">/);
  assert.ok(!/(href|src)="https?:/.test(html), "no absolute address in a resource or link");
  assert.ok(/prefers-reduced-motion:\s*reduce/.test(read("web/css/structview.css")));
  const btns = [...html.matchAll(/<button\b[^>]*>([\s\S]*?)<\/button>/g)]; assert.ok(btns.length >= 10 && btns.every((b) => visibleText(b[1]).trim().length > 2));
});

check("T15", "SCOPE02-001: an S10 probability is a reported probability; 'calibrated' is printed only when the loaded file carries a calibration id, otherwise 'uncalibrated'", () => {
  const s = parseOk(fx("p0syn1_trace.synthetic.pdb")).structure;
  const mk = (id) => { const m = metaOf("s10_answered.synthetic.json"), c = m.structure.confidence; Object.assign(c, { p: 0.62, p_lower: 0.5, tau: 0.7 }); if (id === "absent") delete c.calibration_id; else c.calibration_id = id; return V.buildViewModel({ structure: s, meta: m, choice: {} }); };
  const labelOf = (vm) => { const row = vm.provenanceRows.find(([k]) => /^S10 reported probability/.test(k)); assert.ok(row, "the S10 probability row is present"); return row[0]; };
  const defaultCard = mk("absent"), emptyId = mk(""), blankId = mk("   "), withId = mk("SYN-CAL-TEST-1");
  for (const vm of [defaultCard, emptyId, blankId]) {   // no calibration id: the default, and nothing prints the word "calibrated" as a claim
    const text = V.describeView(vm, V.DEFAULT_CAMERA);
    assert.equal(labelOf(vm), "S10 reported probability that the local backbone is right (uncalibrated)");
    assert.ok(text.includes("reported probability 0.41 (uncalibrated), lower bound 0.30"), "the site text says reported probability, uncalibrated");
    assert.ok(!/(^|[^n])calibrated/i.test(text.replace(/uncalibrated/gi, "")), "no bare 'calibrated' in the description");
    assert.ok(!vm.provenanceRows.some(([k]) => /(^|[^n])calibrated/i.test(k.replace(/uncalibrated/gi, ""))), "no bare 'calibrated' in a provenance label");
  }
  assert.equal(labelOf(withId), "S10 reported probability that the local backbone is right (calibrated)");   // a calibration id in the file is the only way to print the word
  assert.ok(V.describeView(withId, V.DEFAULT_CAMERA).includes("reported probability 0.41 (calibrated), lower bound 0.30"));
  assert.ok(withId.provenanceRows.some(([k, v]) => k === "Calibration id" && v === "SYN-CAL-TEST-1"), "the id is shown beside the number");
  assert.ok(!defaultCard.provenanceRows.some(([k]) => k === "Calibration id"), "no id is invented");
  const src = read("web/js/structview.js");   // no fixed string states a calibration the file does not carry
  assert.ok(!/["'`][^"'`\n]*\b[Cc]alibrated (?:chance|probability)/.test(src), "no fixed 'calibrated chance' or 'calibrated probability' label remains");
});

// ----------------------------------------------------------------------------------------------------------------------------------------------

async function run() {
  const results = [];
  for (const c of CHECKS) {
    try { await c.fn(); results.push({ id: c.id, name: c.name, ok: true, detail: "" }); } catch (e) { results.push({ id: c.id, name: c.name, ok: false, detail: String(e && e.message ? e.message : e).slice(0, 1500) }); }
  }
  return results;
}

const arg = process.argv[2];
if (arg === "--list") { console.log(CHECKS.map((c) => c.id).join("\n")); process.exit(0); }
const results = await run();
if (arg === "--json") { console.log(JSON.stringify(results)); process.exit(0); }
for (const r of results) console.log(`${r.ok ? "PASS" : "FAIL"} ${r.id}: ${r.name}${r.ok ? "" : `\n     ${r.detail}`}`);
const failed = results.filter((r) => !r.ok).length;
console.log(`SUMMARY: ${results.length - failed} passed, ${failed} failed, ${results.length} checks`);
process.exit(failed ? 1 : 0);
