/* Genoarch structure viewer, part 2: view model, text alternatives, camera maths, canvas renderer and page controller.
 *
 * Research use only. The viewer reads a structure. It does not dock, screen, rank compounds or design anything, and it computes no score:
 * every number it prints is a number in the file or in the S10 result it was given, or a count and a mean of those.
 *
 * No network code: this file contains no request of any kind (a test reads it to prove that), and the page that loads it forbids requests with a
 * Content-Security-Policy. Nothing is stored. The renderer sits behind a small interface (load, setView, highlight, describe, destroy), so that a
 * library renderer chosen later can replace createCanvasRenderer without changing the callers (docs/impl/IMP20/README.md).
 *
 * Pure functions (everything above createCanvasRenderer) run under Node for the tests. The page controller (initPage) needs a DOM.
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.StructView = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Fixed texts. One place, so that the scope sweep in the tests reads them all.

  const TEXT = Object.freeze({
    ruo: "Research use only; not clinical advice.",
    notDo: "This viewer reads a structure. It does not dock, screen, rank compounds or design anything.",
    privacy: "Nothing leaves your browser. The file you choose is read on this page. Once the page has loaded it makes no network request, and nothing is stored. File names are not shown. Do not put a patient name or identifier in a file; this page does not ask for one.",
    hypothesis: "A view is a hypothesis about geometry, not evidence of binding, mechanism or diagnosis.",
    markerNote: "The marker shows where the variant falls. No mutant structure is drawn or compared, and a predicted structure of a mutant would not be evidence of a variant effect.",
    siteNote: "A site is a prediction about geometry with a recall limit. A missing site is not a finding that there is no site.",
    poseNote: "A ligand position in a file is a predicted pose from the file. This viewer does not check whether the pose resembles training data or is physically valid, so the pose carries no ranking meaning and no score.",
    noLigands: "No ligands modelled: a prediction can differ from an experimental map and can leave out ligands and modifications.",
    notResolved: "Not resolved. No candidate site is listed for this result, and that is not a finding that there are no sites.",
    kindExperimental: "Experimental structure",
    kindPredicted: "Predicted model (a prediction, not an observation)",
    kindUser: "User-supplied prediction (class D, shown only)",
    kindUnknown: "Origin not stated (unknown): treated like a user-supplied file, shown only",
    kindNothing: "No structure loaded",
    kindNone: "No structure",
    canvasUnavailable: "The 2D drawing surface could not start in this browser. The description and tables contain the same information.",
    noStructureNoCanvas: "No view is drawn.",
    ligandsListed: "Hetero groups listed from the file (not drawn)",
    poseLabel: "predicted pose from the file; no ranking meaning, no score; similarity to training data and physical validity not assessed",
    ligandLabel: "hetero group in the file",
    noMessage: "S10 supplied no message text for this stop.",
    lowConfidenceStop: "The model is shown muted for reading only. No sites are drawn.",
    classD: "Class D, shown only: never cached, never passed to docking, screening or compound steps. In this page the file stays in your browser.",
    keyIntro: "These keys work when the view has keyboard focus. The buttons beside the view do the same and need no keys.",
  });

  const KEYMAP = Object.freeze([
    Object.freeze({ keys: Object.freeze(["ArrowLeft"]), action: "yaw-", label: "Left arrow", does: "Rotate left about the vertical axis (15 degrees; hold Shift for 5)" }),
    Object.freeze({ keys: Object.freeze(["ArrowRight"]), action: "yaw+", label: "Right arrow", does: "Rotate right about the vertical axis (15 degrees; hold Shift for 5)" }),
    Object.freeze({ keys: Object.freeze(["ArrowUp"]), action: "pitch-", label: "Up arrow", does: "Rotate up about the horizontal axis (15 degrees; hold Shift for 5)" }),
    Object.freeze({ keys: Object.freeze(["ArrowDown"]), action: "pitch+", label: "Down arrow", does: "Rotate down about the horizontal axis (15 degrees; hold Shift for 5)" }),
    Object.freeze({ keys: Object.freeze(["+", "="]), action: "zoom+", label: "Plus", does: "Zoom in (25 percent)" }),
    Object.freeze({ keys: Object.freeze(["-", "_"]), action: "zoom-", label: "Minus", does: "Zoom out (25 percent)" }),
    Object.freeze({ keys: Object.freeze(["0", "Home"]), action: "reset", label: "0 or Home", does: "Reset the view" }),
  ]);

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Confidence bands. Edges and the four colours of the standard palette are those given in S10V section 4 item 1, which read them from the Mol* source
  // (plddt-bands.ts); IMP20 did not re-read that source. Behaviour exactly at 90, 70 and 50 is not given there: this code uses "greater than" at each
  // edge (90 is Confident, 70 is Low, 50 is Very low), as the S10V mock does. UNVERIFIED against the AlphaFold DB legend.

  const BANDS = Object.freeze([
    Object.freeze({ key: "VH", name: "Very high", range: "above 90", dash: Object.freeze([]), width: 5, pattern: "solid line" }),
    Object.freeze({ key: "C", name: "Confident", range: "70 to 90", dash: Object.freeze([10, 5]), width: 4.4, pattern: "long dashes" }),
    Object.freeze({ key: "L", name: "Low", range: "50 to 70", dash: Object.freeze([5, 5]), width: 3.8, pattern: "short dashes" }),
    Object.freeze({ key: "VL", name: "Very low", range: "below 50", dash: Object.freeze([1.5, 6]), width: 3.2, pattern: "dots" }),
  ]);
  const BAND_EDGES = Object.freeze([90, 70, 50]);

  function bandIndex(value) {
    if (typeof value !== "number" || !Number.isFinite(value)) return -1;
    if (value > BAND_EDGES[0]) return 0;
    if (value > BAND_EDGES[1]) return 1;
    if (value > BAND_EDGES[2]) return 2;
    return 3;
  }

  const CHAIN_DASH = Object.freeze([[], [12, 5], [3, 4], [12, 4, 3, 4]]);
  // Palettes. "standard" bands are the S10V colours; every other value is IMP20's own choice, tested by tests/js/structview_check.mjs (contrast and
  // structure) and NOT validated for colour-vision deficiency: no claim of colour-blind safety is made. Meaning never rests on colour: each band also has
  // its own dash pattern, line width and letter code, and every fact is in the tables.
  const PALETTES = Object.freeze({
    standard: Object.freeze({ label: "Standard (AlphaFold DB band colours)", background: "#ffffff", casing: "#14171a", ink: "#14171a", labelBg: "#ffffff", uniform: "#1f4e79", gap: "#4a5159",
      bands: Object.freeze({ VH: "#0053D6", C: "#65CBF3", L: "#FFDB13", VL: "#FF7D45" }), chains: Object.freeze(["#1f4e79", "#8a4b00", "#2e7d32", "#6a1b9a", "#00695c", "#5d4037"]) }),
    contrast: Object.freeze({ label: "High contrast (dark background)", background: "#000000", casing: "#ffffff", ink: "#000000", labelBg: "#ffffff", uniform: "#ffffff", gap: "#d0d0d0",
      bands: Object.freeze({ VH: "#4da6ff", C: "#9be8ff", L: "#ffe14d", VL: "#ff9a52" }), chains: Object.freeze(["#4da6ff", "#ffb347", "#7ee08a", "#e0a8ff", "#5ee8d0", "#ffd0a0"]) }),
    grey: Object.freeze({ label: "Lightness only (grey ramp)", background: "#ffffff", casing: "#14171a", ink: "#14171a", labelBg: "#ffffff", uniform: "#6e6e6e", gap: "#4a5159",
      bands: Object.freeze({ VH: "#6e6e6e", C: "#9a9a9a", L: "#c2c2c2", VL: "#e8e8e8" }), chains: Object.freeze(["#6e6e6e", "#9a9a9a", "#c2c2c2", "#e8e8e8", "#8a8a8a", "#b0b0b0"]) }),
  });

  // WCAG 2.x relative luminance and contrast ratio (formulae as published in WCAG 2; used by the contrast script).
  function relativeLuminance(hex) {
    const m = /^#([0-9a-fA-F]{6})$/.exec(hex);
    if (!m) throw new Error(`not a #rrggbb colour: ${hex}`);
    const c = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)));
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  }
  function contrastRatio(a, b) {
    const la = relativeLuminance(a), lb = relativeLuminance(b);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Camera maths. Angles in degrees. Yaw turns the model about the vertical axis, pitch about the horizontal axis; +z points at the viewer.

  const DEFAULT_CAMERA = Object.freeze({ yaw: 30, pitch: 20, zoom: 1 });
  const CAMERA_LIMITS = Object.freeze({ zoomMin: 0.25, zoomMax: 8, pitchMin: -90, pitchMax: 90 });
  const STEP = Object.freeze({ rotate: 15, fine: 5, zoom: 1.25 });
  const EYE_DISTANCE = 3.5; // in units of the model radius; every point stays in front of the eye because the model is scaled to radius 1

  const r3 = (v) => Math.round(v * 1000) / 1000;

  function normaliseCamera(cam) {
    let yaw = Number.isFinite(cam && cam.yaw) ? cam.yaw : DEFAULT_CAMERA.yaw;
    let pitch = Number.isFinite(cam && cam.pitch) ? cam.pitch : DEFAULT_CAMERA.pitch;
    let zoom = Number.isFinite(cam && cam.zoom) ? cam.zoom : DEFAULT_CAMERA.zoom;
    yaw = ((((yaw + 180) % 360) + 360) % 360) - 180;
    if (yaw === -180) yaw = 180;
    pitch = Math.max(CAMERA_LIMITS.pitchMin, Math.min(CAMERA_LIMITS.pitchMax, pitch));
    zoom = Math.max(CAMERA_LIMITS.zoomMin, Math.min(CAMERA_LIMITS.zoomMax, zoom));
    return { yaw: r3(yaw), pitch: r3(pitch), zoom: r3(zoom) };
  }

  function applyAction(cam, action, fine) {
    const c = normaliseCamera(cam), d = fine ? STEP.fine : STEP.rotate;
    switch (action) {
      case "yaw-": return normaliseCamera({ yaw: c.yaw - d, pitch: c.pitch, zoom: c.zoom });
      case "yaw+": return normaliseCamera({ yaw: c.yaw + d, pitch: c.pitch, zoom: c.zoom });
      case "pitch-": return normaliseCamera({ yaw: c.yaw, pitch: c.pitch - d, zoom: c.zoom });
      case "pitch+": return normaliseCamera({ yaw: c.yaw, pitch: c.pitch + d, zoom: c.zoom });
      case "zoom+": return normaliseCamera({ yaw: c.yaw, pitch: c.pitch, zoom: c.zoom * STEP.zoom });
      case "zoom-": return normaliseCamera({ yaw: c.yaw, pitch: c.pitch, zoom: c.zoom / STEP.zoom });
      case "reset": return normaliseCamera(DEFAULT_CAMERA);
      default: return c;
    }
  }

  // Which action a keyboard event asks for, or null. Events with Ctrl, Alt or Meta are never taken (browser zoom and shortcuts keep working), and Tab
  // is never handled, so focus can always leave the view.
  function keyAction(ev) {
    if (!ev || ev.ctrlKey || ev.altKey || ev.metaKey) return null;
    const k = ev.key;
    for (const row of KEYMAP) if (row.keys.indexOf(k) >= 0) return { action: row.action, fine: !!ev.shiftKey && row.action.indexOf("zoom") < 0 };
    return null;
  }

  function rotationMatrix(yawDeg, pitchDeg) {
    const y = (yawDeg * Math.PI) / 180, p = (pitchDeg * Math.PI) / 180;
    const cy = Math.cos(y), sy = Math.sin(y), cp = Math.cos(p), sp = Math.sin(p);
    // Rx(pitch) * Ry(yaw), row-major
    return [[cy, 0, sy], [sp * sy, cp, -sp * cy], [-cp * sy, sp, cp * cy]];
  }

  function modelFrame(xs, ys, zs) {
    const n = xs.length;
    let cx = 0, cy = 0, cz = 0;
    for (let i = 0; i < n; i++) { cx += xs[i]; cy += ys[i]; cz += zs[i]; }
    if (n > 0) { cx /= n; cy /= n; cz /= n; }
    let radius = 0;
    for (let i = 0; i < n; i++) radius = Math.max(radius, Math.hypot(xs[i] - cx, ys[i] - cy, zs[i] - cz));
    return { cx, cy, cz, radius: radius > 1e-9 ? radius : 1 };
  }

  // Perspective projection of model coordinates to canvas pixels. Returns typed arrays px, py (pixels), pz (depth, larger is nearer) and ps (scale).
  function projectPoints(frame, xs, ys, zs, cam, width, height) {
    const n = xs.length, c = normaliseCamera(cam), M = rotationMatrix(c.yaw, c.pitch);
    const px = new Float64Array(n), py = new Float64Array(n), pz = new Float64Array(n), ps = new Float64Array(n);
    const unit = 0.33 * Math.min(width, height) * c.zoom;
    for (let i = 0; i < n; i++) {
      const x = (xs[i] - frame.cx) / frame.radius, y = (ys[i] - frame.cy) / frame.radius, z = (zs[i] - frame.cz) / frame.radius;
      const rx = M[0][0] * x + M[0][1] * y + M[0][2] * z, ry = M[1][0] * x + M[1][1] * y + M[1][2] * z, rz = M[2][0] * x + M[2][1] * y + M[2][2] * z;
      const s = EYE_DISTANCE / (EYE_DISTANCE - rz);
      px[i] = width / 2 + rx * unit * s; py[i] = height / 2 - ry * unit * s; pz[i] = rz; ps[i] = s;
    }
    return { px, py, pz, ps };
  }

  // The nearest residue to a pointer position, within maxDist pixels; ties go to the nearer residue. -1 when none.
  function pickNearest(proj, x, y, maxDist) {
    let best = -1, bd = maxDist * maxDist, bz = -Infinity;
    for (let i = 0; i < proj.px.length; i++) {
      const dx = proj.px[i] - x, dy = proj.py[i] - y, d = dx * dx + dy * dy;
      if (d < bd || (d === bd && proj.pz[i] > bz && best >= 0)) { best = i; bd = d; bz = proj.pz[i]; }
    }
    return best;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // View model: everything the page and the text alternatives say, from a parsed structure, an S10 result (either may be missing) and the user's choices.

  const AA_NAME = { A: "Ala", R: "Arg", N: "Asn", D: "Asp", C: "Cys", Q: "Gln", E: "Glu", G: "Gly", H: "His", I: "Ile", L: "Leu", K: "Lys", M: "Met", F: "Phe", P: "Pro", S: "Ser",
    T: "Thr", W: "Trp", Y: "Tyr", V: "Val", U: "Sec", O: "Pyl", X: "unknown residue" };
  const BASIS_TEXT = { observed_ligand: "ligand seen in an experimental entry", uniprot_curated: "curated annotation in UniProt", detector_consensus: "predicted by more than one detector",
    detector_single: "predicted by one detector", predicted_pose: "predicted pose from a co-folding model (not ranked)" };
  const FLAG_TEXT = { no_ligands_modelled: TEXT.noLigands, low_plddt_band: "Low confidence band at the residue of interest.", disordered_region: "Likely disordered region (window confidence under 50).",
    pdb_revised_after_asof: "An entry was revised after the as-of date; its coordinates may differ from the entry at that date.",
    predictor_postdates_asof: "The predictor saw structures released after the as-of date.", sifts_degraded: "The residue mapping fell back to a degraded source.",
    isoform_numbering: "Numbering may follow an isoform: residue lookup and highlights are off until the numbering is checked.",
    predicted_pose_from_file: "A ligand position in the file is a predicted pose.", use_restricted_input: "Site detection and compound steps are not run on this input." };
  const DETAIL_TEXT = { no_structure: "no_structure", coverage_gap_unpredictable: "coverage_gap_unpredictable", variant_residue_mismatch: "variant_residue_mismatch",
    low_structural_confidence: "low_structural_confidence", disordered_region: "disordered_region", no_site_above_threshold: "no_site_above_threshold",
    use_restricted_input: "use_restricted_input", input_out_of_domain: "input_out_of_domain" };

  const f1 = (v) => (Math.round(v * 10) / 10).toFixed(1);
  const f2 = (v) => (Math.round(v * 100) / 100).toFixed(2);
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many || one + "s"}`;
  const chainName = (id) => (id === "" ? "(blank)" : id);
  const resLabel = (r) => `${chainName(r.chain)}:${r.num}${r.ins || ""}`;
  const EXPERIMENTAL_METHODS = ["X-RAY DIFFRACTION", "ELECTRON MICROSCOPY", "SOLUTION NMR", "SOLID-STATE NMR", "ELECTRON CRYSTALLOGRAPHY", "NEUTRON DIFFRACTION", "FIBER DIFFRACTION",
    "POWDER DIFFRACTION", "SOLUTION SCATTERING"]; // the usual wwPDB method names, from the implementer's knowledge: UNVERIFIED against the wwPDB list
  const PREDICTED_METHODS = ["THEORETICAL MODEL"]; // likewise UNVERIFIED

  // kind: how the origin is labelled and where the label came from. Priority: the S10 result, then the user's choice, then the file's method field, else unknown.
  function decideKind(structure, meta, choice) {
    if (!structure && !meta) return { key: "empty", label: TEXT.kindNothing, source: "" };
    const s = meta && meta.structure;
    if (s && (s.source || s.tier)) {
      const src = s.source, tier = s.tier;
      if (src === "user_upload" || tier === "U") return { key: "user_supplied", label: TEXT.kindUser, source: "the S10 result (source or tier)" };
      if (src === "pdb" || tier === "E1" || tier === "E2") return { key: "experimental", label: TEXT.kindExperimental, source: "the S10 result (source or tier)" };
      if (src === "afdb" || src === "esmfold" || tier === "M" || tier === "P") return { key: "predicted", label: TEXT.kindPredicted, source: "the S10 result (source or tier)" };
    }
    const c = choice && choice.kind;
    if (c === "experimental") return { key: "experimental", label: TEXT.kindExperimental, source: "your choice on this page" };
    if (c === "predicted") return { key: "predicted", label: TEXT.kindPredicted, source: "your choice on this page" };
    if (c === "user_supplied") return { key: "user_supplied", label: TEXT.kindUser, source: "your choice on this page" };
    const m = structure && structure.method ? structure.method.toUpperCase() : "";
    if (m && EXPERIMENTAL_METHODS.some((x) => m.indexOf(x) >= 0)) return { key: "experimental", label: TEXT.kindExperimental, source: "the method field of the file (not checked)" };
    if (m && PREDICTED_METHODS.some((x) => m.indexOf(x) >= 0)) return { key: "predicted", label: TEXT.kindPredicted, source: "the method field of the file (not checked)" };
    if (!structure && meta) return { key: "none", label: TEXT.kindNone, source: "the S10 result" };
    return { key: "unknown", label: TEXT.kindUnknown, source: "no origin is stated in the input" };
  }

  function findResidue(structure, position) {
    const hits = [];
    for (let i = 0; i < structure.residues.length; i++) if (structure.residues[i].num === position && !structure.residues[i].ins) hits.push(i);
    return hits;
  }

  function buildViewModel(input) {
    const structure = input.structure || null, meta = input.meta || null, choice = input.choice || {};
    const kind = decideKind(structure, meta, choice);
    const gate = meta ? meta.gate : null;
    const flags = [];
    const addFlag = (key, text) => { if (!flags.some((f) => f.key === key)) flags.push({ key, text: text || FLAG_TEXT[key] || `Unrecognised flag: ${key}` }); };
    if (meta && meta.structure) for (const f of meta.structure.confidence.flags) addFlag(f);
    if (meta) for (const f of meta.provenance.contamination_flags) addFlag(f);
    const tier = meta && meta.structure ? meta.structure.tier : null;
    if (kind.key === "predicted" || kind.key === "user_supplied" || tier === "M" || tier === "P" || tier === "U") addFlag("no_ligands_modelled");
    if (kind.key === "unknown" && structure) addFlag("use_restricted_input", "Origin not stated: the file is treated as user-supplied and shown only.");
    if (meta && meta.provenance.asof_exact === false) addFlag("asof_not_exact", "The as-of date is not exact for this result.");
    const isoform = flags.some((f) => f.key === "isoform_numbering");

    // state
    let state = "coordinates_only";
    if (meta) {
      const dc = gate.detail_code;
      if (dc === "no_structure" || (!meta.structure && gate.answered !== true)) state = "no_structure";
      else if (gate.answered === true) state = "answered";
      else if (gate.stopped_at === "structure") state = "structure_stop";
      else if (gate.stopped_at === "site") state = "site_stop";
      else state = "stopped";
    } else if (!structure) state = "empty";
    const drawModel = !!structure && state !== "no_structure" && state !== "empty";
    const muted = state === "structure_stop";
    const confidenceMeaning = kind.key === "predicted" || kind.key === "user_supplied" ? "plddt" : kind.key === "experimental" ? "bfactor" : "unknown";

    const vm = { state, drawModel, muted, kind, flags, isoform, structure, meta, gate, confidenceMeaning, choice: Object.assign({ colour: "confidence", palette: "standard" }, choice) };
    if (!structure) {
      vm.counts = null; vm.confidence = null; vm.variants = []; vm.sites = []; vm.runs = []; vm.chainsTable = []; vm.gaps = []; vm.ligands = []; vm.selected = null;
      vm.bandIdx = null; vm.provenanceRows = provenanceRows(vm); vm.banner = bannerFor(vm); vm.stateCodes = stateCodes(vm);
      return vm;
    }

    // per-residue band index (only when the column is read as pLDDT)
    const n = structure.residues.length, bandIdx = new Int8Array(n).fill(-1);
    const counts = [0, 0, 0, 0];
    let sum = 0, nb = 0, mn = Infinity, mx = -Infinity;
    for (let i = 0; i < n; i++) {
      const b = structure.residues[i].b;
      if (b !== null) { sum += b; nb += 1; mn = Math.min(mn, b); mx = Math.max(mx, b); }
      if (confidenceMeaning === "plddt" && b !== null) { const k = bandIndex(b); bandIdx[i] = k; counts[k] += 1; }
    }
    vm.bandIdx = bandIdx;
    vm.confidence = { meaning: confidenceMeaning, column: structure.confidence_column, n: nb, mean: nb ? sum / nb : null, min: nb ? mn : null, max: nb ? mx : null,
      bands: BANDS.map((b, k) => ({ key: b.key, name: b.name, range: b.range, count: counts[k] })) };
    vm.counts = structure.counts;
    vm.gaps = structure.gaps;
    vm.ligands = structure.ligands;
    vm.chainsTable = structure.chains.map((c) => ({ id: c.id, count: c.count, first: c.first, last: c.last }));
    vm.runs = confidenceRuns(structure, confidenceMeaning === "plddt" ? bandIdx : null);

    // residues of interest
    const wantHighlight = !isoform && !(gate && gate.detail_code === "variant_residue_mismatch");
    vm.variants = ((meta && meta.queries) || []).map((q) => {
      const hits = findResidue(structure, q.position);
      const v = { position: q.position, ref_aa: q.ref_aa, alt_aa: q.alt_aa, index: hits.length ? hits[0] : -1, chains: hits.map((h) => chainName(structure.residues[h].chain)) };
      if (v.index < 0) { v.status = "absent"; v.highlight = false; return v; }
      const r = structure.residues[v.index];
      v.fileAa = r.aa; v.chain = chainName(r.chain); v.conf = r.b; v.band = bandIdx[v.index];
      const mismatch = q.ref_aa !== null && r.aa !== "X" && q.ref_aa !== r.aa;
      v.status = mismatch ? "mismatch" : "found";
      v.highlight = wantHighlight && !mismatch;
      return v;
    });
    vm.selected = null;
    if (typeof choice.residue === "number" && !isoform) {
      const hits = findResidue(structure, choice.residue);
      if (hits.length) { const r = structure.residues[hits[0]]; vm.selected = { num: choice.residue, index: hits[0], chain: chainName(r.chain), aa: r.aa, b: r.b, band: bandIdx[hits[0]], chains: hits.map((h) => chainName(structure.residues[h].chain)) }; }
      else vm.selected = { num: choice.residue, index: -1 };
    }

    // sites: shown as S10 gave them; drawn solid when answered, dashed when only the site stage stopped, not drawn when the structure gate stopped
    vm.sites = [];
    if (meta && (state === "answered" || state === "site_stop")) {
      for (const s of meta.sites) {
        const present = [];
        for (const pos of s.residues) { const h = findResidue(structure, pos); if (h.length) present.push(h[0]); }
        vm.sites.push({ rank: s.rank, basis: s.basis, basisText: s.basis ? BASIS_TEXT[s.basis] : "unrecognised basis", p_site: s.p_site, p_site_lower: s.p_site_lower, residues: s.residues,
          indices: isoform ? [] : present, missing: s.residues.length - present.length, dashed: state === "site_stop", containsQuery: s.contains_query });
      }
    }
    vm.provenanceRows = provenanceRows(vm);
    vm.banner = bannerFor(vm);
    vm.stateCodes = stateCodes(vm);
    return vm;
  }

  function confidenceRuns(structure, bandIdx) {
    const runs = [];
    let cur = null;
    structure.residues.forEach((r, i) => {
      const state = bandIdx ? (bandIdx[i] >= 0 ? BANDS[bandIdx[i]].key : "NA") : "OBS";
      const brk = r.gap && (r.gap.kind === "chain");
      if (!cur || cur.state !== state || cur.chain !== r.chain || brk) { cur = { chain: r.chain, state, from: r.num, fromIns: r.ins, to: r.num, count: 0 }; runs.push(cur); }
      cur.to = r.num; cur.count += 1;
    });
    return runs;
  }

  function stateCodes(vm) {
    const g = vm.gate;
    if (!g) return null;
    return { answered: g.answered, stopped_at: g.stopped_at, reason: g.reason, detail_code: g.detail_code };
  }

  // SCOPE02-001: an S10 probability is printed as a reported probability. The word "calibrated" appears only when the loaded S10 file names
  // a calibration id (confidence.calibration_id); with none, the word is "uncalibrated". No S10 calibration evidence exists yet, so the
  // default is "uncalibrated". The only calibration id an S10 file carries is the one on its structure confidence block.
  function calibrationWord(vm) {
    const m = vm && vm.meta, c = m && m.structure && m.structure.confidence;
    return c && typeof c.calibration_id === "string" && c.calibration_id.trim() !== "" ? "calibrated" : "uncalibrated";
  }

  function provenanceRows(vm) {
    const rows = [], m = vm.meta, s = m && m.structure, pv = m && m.provenance;
    rows.push(["What this is", vm.kind.label]);
    rows.push(["Where that label comes from", vm.kind.source]);
    if (s) {
      if (s.entry_id) rows.push(["Entry or model", s.entry_id]);
      if (s.tier) rows.push(["Evidence tier", s.tier]);
      if (s.method) rows.push(["Method", s.method + (s.resolution_A !== null ? `, ${f1(s.resolution_A)} angstroms` : "")]);
      if (s.released) rows.push(["Released", s.released]);
      if (s.uniprot_range) rows.push(["UniProt range of the entry", `${s.uniprot_range[0]} to ${s.uniprot_range[1]}`]);
      if (s.observed_fraction !== null) rows.push(["Observed fraction (S10)", f2(s.observed_fraction)]);
      const c = s.confidence;
      if (c.p !== null) rows.push([`S10 reported probability that the local backbone is right (${calibrationWord(vm)})`, `${f2(c.p)}${c.p_lower !== null ? ` (conservative bound ${f2(c.p_lower)})` : ""}${c.tau !== null ? `, threshold tau ${f2(c.tau)}` : ""}`]);
      if (c.calibration_id) rows.push(["Calibration id", c.calibration_id]);
    }
    if (vm.structure) {
      if (vm.structure.method && !(s && s.method)) rows.push(["Method field of the file", vm.structure.method]);
      if (vm.structure.title) rows.push(["Title in the file", vm.structure.title]);
      rows.push(["Coordinate format", vm.structure.format === "pdb" ? "PDB text" : "mmCIF text"]);
      rows.push(["Residue numbering", vm.structure.numbering]);
      rows.push(["Confidence column", `${vm.structure.confidence_column}; read as ${vm.confidenceMeaning === "plddt" ? "pLDDT (a prediction's per-residue confidence)" : vm.confidenceMeaning === "bfactor" ? "B-factor (atomic displacement, not a confidence)" : "unknown (set what the file is to read it as pLDDT)"}`]);
    }
    if (pv) {
      if (pv.knowledge_asof) rows.push(["Analysis as of", pv.knowledge_asof + (pv.asof_exact === false ? " (not exact)" : pv.asof_exact === true ? " (exact)" : "")]);
      if (pv.pdb_snapshot || pv.sifts_snapshot) rows.push(["PDB and SIFTS snapshots", `${pv.pdb_snapshot || "not given"} and ${pv.sifts_snapshot || "not given"}`]);
      if (pv.afdb_version !== null) rows.push(["AlphaFold DB version", String(pv.afdb_version)]);
      if (pv.afdb_model_created) rows.push(["Model created", pv.afdb_model_created]);
      if (pv.predictor) rows.push(["Predictor", pv.predictor + (pv.predictor_rev ? ` (${pv.predictor_rev})` : "")]);
      if (pv.predictor_training_cutoff) rows.push(["Predictor training cutoff", pv.predictor_training_cutoff]);
      if (pv.licence_class) rows.push(["Licence class (S10)", pv.licence_class]);
      if (pv.use_restrictions.length) rows.push(["Use restrictions (S10)", pv.use_restrictions.join(", ")]);
    }
    return rows;
  }

  // The banner for a stop: the S10 message is first and verbatim; the viewer writes no message of its own. When S10 gave none, only the codes are printed.
  function bannerFor(vm) {
    const g = vm.gate;
    if (!g) return null;
    const st = vm.state;
    if (st === "answered") return null;
    const restricted = g.detail_code === "use_restricted_input";
    const title = restricted ? "Use restricted: this input is shown only" : st === "no_structure" ? "No structure available" : st === "structure_stop" ? "Structure-based analysis stopped" :
      st === "site_stop" ? "Site stage stopped: candidates only, not passed on" : "Analysis stopped";
    const paragraphs = [];
    paragraphs.push(g.message !== null ? g.message : TEXT.noMessage);
    const extra = [];
    if (st === "structure_stop") extra.push(TEXT.lowConfidenceStop);
    if (st === "no_structure") extra.push(TEXT.noStructureNoCanvas);
    if (st === "site_stop" && vm.meta && vm.meta.sites.length) extra.push("Candidate sites are drawn with dashed outlines and are not passed on.");
    if (g.detail_code === "use_restricted_input" || vm.kind.key === "user_supplied") extra.push(TEXT.classD);
    return { title, state: st, paragraphs, extra, codes: stateCodes(vm), nextEvidence: g.next_evidence || [] };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Text alternatives. describeView is the aria-live description: counts, chains, highlighted residue, mean confidence, sites, state and the camera.

  function cameraSentence(cam) {
    const c = normaliseCamera(cam);
    return `The view is turned ${Math.round(c.yaw)} degrees about the vertical axis and ${Math.round(c.pitch)} degrees about the horizontal axis, at ${Math.round(c.zoom * 100)} percent zoom.`;
  }

  function describeConfidence(vm) {
    const c = vm.confidence;
    if (!c || c.n === 0) return "The confidence column is empty in this file.";
    if (c.meaning === "plddt") {
      const parts = c.bands.map((b) => `${b.count} ${b.name.toLowerCase()} (${b.range})`);
      return `Mean confidence (pLDDT, read from the file's ${c.column}) is ${f1(c.mean)}, from ${f1(c.min)} to ${f1(c.max)}. Residues by band: ${parts.join("; ")}.`;
    }
    if (c.meaning === "bfactor") return `The file's ${c.column} holds B-factors, a measure of atomic displacement and not a confidence: mean ${f1(c.mean)}, from ${f1(c.min)} to ${f1(c.max)}.`;
    return `The file has a confidence column (${c.column}) with mean ${f1(c.mean)}, from ${f1(c.min)} to ${f1(c.max)}; its meaning is unknown, so no band is applied.`;
  }

  function describeVariant(v, vm) {
    const aa = (x) => (x ? AA_NAME[x] || x : "not stated");
    if (v.status === "absent") return `Residue ${v.position} of the metadata is not present in this file, so nothing is highlighted for it.`;
    const where = `residue ${v.position} (${AA_NAME[v.fileAa] || v.fileAa}), chain ${v.chain}`;
    let t = `Variant position: ${where}`;
    if (v.alt_aa || v.ref_aa) t += `; the metadata gives reference ${aa(v.ref_aa)} and alternative ${aa(v.alt_aa)}`;
    if (v.status === "mismatch") return `${t}. The residue in this file at that number is ${AA_NAME[v.fileAa] || v.fileAa}, which differs from the reference residue in the metadata, so it is not highlighted. Numbering may differ (isoform, tag or author numbering).`;
    if (vm.confidenceMeaning === "plddt" && v.conf !== null) t += `; pLDDT ${f1(v.conf)}, ${BANDS[v.band].name.toLowerCase()} band`;
    else if (vm.confidenceMeaning === "bfactor" && v.conf !== null) t += `; B-factor ${f1(v.conf)}`;
    return `${t}. The marker shows position only; no effect is implied.`;
  }

  function describeView(vm, cam) {
    if (vm.state === "empty") return "No coordinates are loaded. Load a file, paste text or choose a synthetic example to see a view.";
    const out = [];
    out.push(`${vm.kind.label}.`);
    if (vm.banner) out.push(`${vm.banner.title}.`);
    if (!vm.structure) {
      out.push(vm.state === "no_structure" ? `${TEXT.noStructureNoCanvas} No coordinates are shown for this result, and that is not a finding about the protein.` : "No coordinates are loaded.");
      return out.join(" ");
    }
    const st = vm.structure, c = st.counts;
    out.push(`${plural(c.chains, "chain")}: ${vm.chainsTable.map((k) => `${chainName(k.id)} with ${plural(k.count, "residue")} from ${k.first} to ${k.last}`).join("; ")}.`);
    out.push(`${plural(c.ca, "residue")} with a C-alpha atom are drawn as a trace.`);
    if (vm.gaps.length) out.push(`${plural(vm.gaps.length, "break")} in the trace: ${vm.gaps.slice(0, 6).map((g) => (g.missing !== null ? `chain ${chainName(g.chain)} after ${g.after} (${plural(g.missing, "residue")} without coordinates)` : `chain ${chainName(g.chain)} after ${g.after} (long distance)`)).join("; ")}${vm.gaps.length > 6 ? "; and more in the table" : ""}.`);
    out.push(describeConfidence(vm));
    for (const v of vm.variants) out.push(describeVariant(v, vm));
    if (vm.selected) {
      if (vm.selected.index < 0) out.push(`Residue ${vm.selected.num} is not in this file.`);
      else out.push(`Selected residue: ${vm.selected.num} (${AA_NAME[vm.selected.aa] || vm.selected.aa}), chain ${vm.selected.chain}${vm.selected.b !== null ? `, ${vm.confidenceMeaning === "plddt" ? "pLDDT" : "value"} ${f1(vm.selected.b)}${vm.selected.band >= 0 ? `, ${BANDS[vm.selected.band].name.toLowerCase()} band` : ""}` : ""}.`);
    }
    if (vm.sites.length) {
      for (const s of vm.sites) out.push(`Candidate site S${s.rank} (a prediction; ${s.basisText}${s.p_site !== null ? `; reported probability ${f2(s.p_site)} (${calibrationWord(vm)})${s.p_site_lower !== null ? `, lower bound ${f2(s.p_site_lower)}` : ""}` : ""}) has ${plural(s.residues.length, "residue")}: ${s.residues.slice(0, 12).join(", ")}${s.residues.length > 12 ? ", and more" : ""}${s.dashed ? "; shown dashed, candidate only, not passed on" : ""}.`);
    } else if (vm.state === "structure_stop" || vm.state === "site_stop" || vm.state === "stopped") out.push("No sites are shown: the analysis stopped, which is not a finding of no site.");
    else if (vm.meta) out.push(TEXT.notResolved);
    if (vm.ligands.length) out.push(`${plural(vm.ligands.length, "hetero group")} in the file ${vm.ligands.length === 1 ? "is" : "are"} listed in a table and not drawn.`);
    for (const f of vm.flags) if (f.key === "no_ligands_modelled") out.push(f.text);
    if (vm.muted) out.push("The model is shown muted because the analysis stopped.");
    out.push(cameraSentence(cam || DEFAULT_CAMERA));
    return out.join(" ");
  }

  // Tables that carry the same facts as the picture.
  function residueTable(vm, limit) {
    if (!vm.structure) return { rows: [], truncated: false, total: 0 };
    const cap = limit || 1000, rows = [], st = vm.structure;
    const inSite = new Map();
    for (const s of vm.sites) for (const i of s.indices) { if (!inSite.has(i)) inSite.set(i, []); inSite.get(i).push(`S${s.rank}`); }
    const variantAt = new Map(vm.variants.filter((v) => v.index >= 0).map((v) => [v.index, v]));
    for (let i = 0; i < st.residues.length && rows.length < cap; i++) {
      const r = st.residues[i], b = vm.bandIdx ? vm.bandIdx[i] : -1;
      rows.push({ chain: chainName(r.chain), num: `${r.num}${r.ins || ""}`, name: AA_NAME[r.aa] ? `${r.name} (${r.aa})` : r.name, value: r.b === null ? "" : f1(r.b),
        band: b >= 0 ? `${BANDS[b].key} ${BANDS[b].name}` : "", note: [variantAt.has(i) ? "variant position" : "", inSite.has(i) ? `in ${inSite.get(i).join(", ")}` : "", r.alt ? `alternate location ${r.alt} kept` : ""].filter(Boolean).join("; ") });
    }
    return { rows, truncated: st.residues.length > cap, total: st.residues.length };
  }

  function interestingResidues(vm) {
    const rows = [];
    if (!vm.structure) return rows;
    const seen = new Map();
    const add = (i, why) => {
      if (i < 0) return;
      if (seen.has(i)) { const row = seen.get(i); if (!row.why.split("; ").includes(why)) row.why += `; ${why}`; return; } // one row per residue, every reason kept
      const r = vm.structure.residues[i], b = vm.bandIdx ? vm.bandIdx[i] : -1;
      const row = { chain: chainName(r.chain), num: `${r.num}${r.ins || ""}`, name: `${r.name} (${r.aa})`, value: r.b === null ? "" : f1(r.b), band: b >= 0 ? `${BANDS[b].key} ${BANDS[b].name}` : "", why };
      seen.set(i, row); rows.push(row);
    };
    for (const v of vm.variants) if (v.highlight) add(v.index, "variant position (position only)");
    if (vm.selected && vm.selected.index >= 0) add(vm.selected.index, "selected by you");
    for (const s of vm.sites) for (const i of s.indices) add(i, `candidate site S${s.rank} (predicted)`);
    return rows;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Render model: typed arrays for the renderer, from a view model.

  function buildRenderModel(vm) {
    const st = vm.structure, n = st.residues.length;
    const xs = new Float64Array(n), ys = new Float64Array(n), zs = new Float64Array(n), chain = new Int16Array(n), gap = new Uint8Array(n), band = new Int8Array(n);
    const chainIndex = new Map(st.chains.map((c, k) => [c.id, k]));
    st.residues.forEach((r, i) => {
      xs[i] = r.x; ys[i] = r.y; zs[i] = r.z; chain[i] = chainIndex.get(r.chain);
      gap[i] = r.gap ? (r.gap.kind === "chain" ? 1 : 2) : 0;
      band[i] = vm.bandIdx ? vm.bandIdx[i] : -1;
    });
    return { n, xs, ys, zs, chain, gap, band, chains: st.chains.map((c) => ({ id: c.id, count: c.count, first: st.residues[c.indices[0]], firstIndex: c.indices[0] })), frame: modelFrame(xs, ys, zs) };
  }

  // Segments between consecutive residues of one chain, far to near (painter's order): the depth is the mean of the two ends; ties go to the lower index.
  function buildDrawList(model, proj) {
    const segs = [];
    for (let i = 1; i < model.n; i++) {
      if (model.gap[i] === 1) continue;
      segs.push({ i: i - 1, j: i, z: (proj.pz[i - 1] + proj.pz[i]) / 2, broken: model.gap[i] === 2 });
    }
    segs.sort((a, b) => a.z - b.z || a.j - b.j);
    return segs;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Canvas renderer behind the small interface: load(model), setView(cam), highlight(spec), describe(), destroy(), plus setColourMode, setPalette, resize,
  // pick, getView. highlight spec: { variants: [{index, label}], selected: {index, label}|null, sites: [{rank, indices, dashed}], muted, showVariant, showSites }.
  // No animation, no timers, no automatic motion; a redraw happens only when something changed.

  function createCanvasRenderer(canvas, options) {
    const opt = Object.assign({ palette: "standard", colour: "confidence", onView: null, onPick: null, devicePixelRatio: null }, options || {});
    let ctx = null;
    try { ctx = canvas.getContext("2d"); } catch (e) { ctx = null; }
    let model = null, cam = normaliseCamera(DEFAULT_CAMERA), palette = PALETTES[opt.palette] || PALETTES.standard, colour = opt.colour, destroyed = false;
    let hl = { variants: [], selected: null, sites: [], muted: false, showVariant: true, showSites: true, kindLabel: "" };
    let cssW = 480, cssH = 340, dpr = 1, proj = null;
    const listeners = [];
    const on = (target, type, fn, o) => { target.addEventListener(type, fn, o); listeners.push([target, type, fn, o]); };

    function ratio() { const d = opt.devicePixelRatio || (typeof root.devicePixelRatio === "number" ? root.devicePixelRatio : 1); return Math.max(1, Math.min(3, d)); }

    function resize(w, h) {
      if (destroyed) return;
      cssW = Math.max(120, Math.floor(w || cssW)); cssH = Math.max(120, Math.floor(h || cssH)); dpr = ratio();
      canvas.width = Math.round(cssW * dpr); canvas.height = Math.round(cssH * dpr);
      if (canvas.style) { canvas.style.width = `${cssW}px`; canvas.style.height = `${cssH}px`; }
      draw();
    }

    function fillFor(i) {
      if (colour === "confidence" && model.band[i] >= 0) return palette.bands[BANDS[model.band[i]].key];
      if (colour === "chain") return palette.chains[model.chain[i] % palette.chains.length];
      return palette.uniform;
    }
    function dashFor(i) {
      if (colour === "confidence" && model.band[i] >= 0) return BANDS[model.band[i]].dash;
      if (colour === "chain") return CHAIN_DASH[model.chain[i] % CHAIN_DASH.length];
      return [];
    }
    function widthFor(i) { return colour === "confidence" && model.band[i] >= 0 ? BANDS[model.band[i]].width : 4; }

    // Labels: a box with text. Each is moved up or down in steps of its own height until it overlaps no earlier label, so two close sites never hide each other.
    let placed = [];
    const LABEL_H = 18;
    const overlaps = (a, b) => a.x < b.x + b.w + 2 && a.x + a.w + 2 > b.x && a.y < b.y + b.h + 2 && a.y + a.h + 2 > b.y;
    function labelBox(text, x, y, align) {
      ctx.font = "12px system-ui, sans-serif";
      const w = Math.ceil(ctx.measureText(text).width) + 10;
      return { x: align === "right" ? x - w : x, y: y - 14, w, h: LABEL_H };
    }
    function label(text, x, y, align, fixed) {
      let box = labelBox(text, x, y, align);
      if (!fixed) {
        if (cssW > box.w + 4) box.x = Math.min(Math.max(box.x, 2), cssW - box.w - 2);
        if (cssH > LABEL_H + 4) box.y = Math.min(Math.max(box.y, 2), cssH - LABEL_H - 2);
        const base = box.y;
        for (let k = 0; k < 16 && placed.some((p) => overlaps(box, p)); k++) {
          const off = (k % 2 === 0 ? 1 : -1) * (Math.floor(k / 2) + 1) * (LABEL_H + 2);
          const cand = { x: box.x, y: base + off, w: box.w, h: LABEL_H };
          if (cand.y >= 2 && cand.y + LABEL_H <= cssH - 2 && !placed.some((p) => overlaps(cand, p))) { box = cand; break; }
        }
      }
      placed.push(box);
      ctx.fillStyle = palette.labelBg; ctx.strokeStyle = palette.casing === "#ffffff" ? "#ffffff" : palette.ink; ctx.lineWidth = 1.5;
      ctx.fillRect(box.x, box.y, box.w, box.h); ctx.strokeRect(box.x, box.y, box.w, box.h);
      ctx.fillStyle = palette.ink; ctx.textBaseline = "alphabetic"; ctx.fillText(text, box.x + 5, box.y + 14);
    }

    function draw() {
      if (destroyed || !ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;
      ctx.fillStyle = palette.background; ctx.fillRect(0, 0, cssW, cssH);
      if (!model) { proj = null; return; }
      placed = hl.kindLabel ? [labelBox(hl.kindLabel, 6, 22)] : []; // the origin label keeps its corner
      proj = projectPoints(model.frame, model.xs, model.ys, model.zs, cam, cssW, cssH);
      const list = buildDrawList(model, proj);
      ctx.globalAlpha = hl.muted ? 0.5 : 1;
      ctx.lineCap = "round"; ctx.lineJoin = "round";
      for (const g of list) {
        const x1 = proj.px[g.i], y1 = proj.py[g.i], x2 = proj.px[g.j], y2 = proj.py[g.j], s = (proj.ps[g.i] + proj.ps[g.j]) / 2;
        ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2);
        if (g.broken) { ctx.setLineDash([2, 4]); ctx.strokeStyle = palette.gap; ctx.lineWidth = 1.5; ctx.stroke(); ctx.setLineDash([]); continue; }
        const w = widthFor(g.j) * s;
        ctx.setLineDash([]); ctx.strokeStyle = palette.casing; ctx.lineWidth = w + 3; ctx.stroke();
        ctx.setLineDash(dashFor(g.j).map((d) => d * s)); ctx.strokeStyle = fillFor(g.j); ctx.lineWidth = w; ctx.lineCap = "butt"; ctx.stroke(); ctx.lineCap = "round";
      }
      ctx.setLineDash([]);
      for (let k = 0; k < model.chains.length; k++) { // chain letters at the first residue
        const c = model.chains[k];
        if (c.count === 1) { ctx.beginPath(); ctx.arc(proj.px[c.firstIndex], proj.py[c.firstIndex], 4, 0, 2 * Math.PI); ctx.fillStyle = fillFor(c.firstIndex); ctx.fill(); }
        if (model.chains.length > 1 || colour === "chain") label(`Chain ${chainName(c.id)} start`, proj.px[c.firstIndex] + 6, proj.py[c.firstIndex] - 6);
      }
      ctx.globalAlpha = 1;
      if (hl.showSites) {
        for (const s of hl.sites) {
          if (!s.indices.length) continue;
          let cx = 0, cy = 0;
          for (const i of s.indices) { cx += proj.px[i]; cy += proj.py[i]; }
          cx /= s.indices.length; cy /= s.indices.length;
          for (const i of s.indices) { ctx.fillStyle = "#ffffff"; ctx.strokeStyle = palette.casing === "#ffffff" ? "#ffffff" : "#14171a"; ctx.lineWidth = 1.5; ctx.fillRect(proj.px[i] - 4, proj.py[i] - 4, 8, 8); ctx.strokeRect(proj.px[i] - 4, proj.py[i] - 4, 8, 8); }
          ctx.setLineDash(s.dashed ? [3, 5] : [7, 4]); ctx.strokeStyle = palette.casing === "#ffffff" ? "#ffffff" : "#1f4e79"; ctx.lineWidth = 2.5;
          ctx.beginPath(); ctx.arc(cx, cy, 30, 0, 2 * Math.PI); ctx.stroke(); ctx.setLineDash([]);
          label(`S${s.rank} predicted${s.dashed ? ", candidate only" : ""}`, cx - 30, cy - 36);
        }
      }
      const mark = (i, text) => {
        const x = proj.px[i], y = proj.py[i];
        ctx.beginPath(); ctx.arc(x, y, 11, 0, 2 * Math.PI); ctx.strokeStyle = palette.casing === "#ffffff" ? "#ffffff" : "#14171a"; ctx.lineWidth = 3; ctx.stroke();
        ctx.beginPath(); ctx.arc(x, y, 7.5, 0, 2 * Math.PI); ctx.strokeStyle = palette.casing === "#ffffff" ? "#000000" : "#ffffff"; ctx.lineWidth = 2; ctx.stroke();
        label(text, x + 14, y + 4);
      };
      if (hl.showVariant) for (const v of hl.variants) mark(v.index, v.label);
      if (hl.selected && hl.selected.index >= 0) mark(hl.selected.index, hl.selected.label);
      if (hl.kindLabel) { placed = placed.slice(1); label(hl.kindLabel, 6, 22, undefined, true); }
    }

    function setView(next) {
      cam = normaliseCamera(next);
      draw();
      return Object.assign({}, cam);
    }

    // pointer drag rotates (mouse: both axes; touch: horizontal only, because the page keeps vertical panning)
    let drag = null;
    function down(ev) {
      if (destroyed || !model) return;
      drag = { id: ev.pointerId, x: ev.clientX, y: ev.clientY, moved: 0, type: ev.pointerType };
      if (canvas.setPointerCapture) { try { canvas.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ } }
    }
    function move(ev) {
      if (!drag || ev.pointerId !== drag.id) return;
      const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
      drag.moved += Math.abs(dx) + Math.abs(dy); drag.x = ev.clientX; drag.y = ev.clientY;
      cam = normaliseCamera({ yaw: cam.yaw + dx * 0.5, pitch: drag.type === "touch" ? cam.pitch : cam.pitch + dy * 0.5, zoom: cam.zoom });
      draw();
    }
    function up(ev) {
      if (!drag || ev.pointerId !== drag.id) return;
      const was = drag; drag = null;
      if (was.moved < 4 && proj && opt.onPick) {
        const r = canvas.getBoundingClientRect ? canvas.getBoundingClientRect() : { left: 0, top: 0 };
        const i = pickNearest(proj, ev.clientX - r.left, ev.clientY - r.top, 14);
        if (i >= 0) opt.onPick(i);
      } else if (opt.onView) opt.onView(Object.assign({}, cam), "drag");
    }
    if (canvas.addEventListener) {
      on(canvas, "pointerdown", down); on(canvas, "pointermove", move); on(canvas, "pointerup", up); on(canvas, "pointercancel", () => { drag = null; });
    }

    return {
      available: !!ctx,
      load(m, camera) { model = m; if (camera) cam = normaliseCamera(camera); draw(); },
      setView,
      getView() { return Object.assign({}, cam); },
      highlight(spec) { hl = Object.assign({}, hl, spec || {}); draw(); },
      setColourMode(mode) { colour = mode; draw(); },
      setPalette(key) { palette = PALETTES[key] || PALETTES.standard; draw(); },
      resize,
      redraw: draw,
      pick(x, y) { return proj ? pickNearest(proj, x, y, 14) : -1; },
      project() { return proj; },
      describe() {
        if (!model) return "No structure is loaded in the view.";
        return `Trace of ${plural(model.n, "residue")} in ${plural(model.chains.length, "chain")}. ${cameraSentence(cam)}`;
      },
      destroy() {
        destroyed = true;
        for (const [t, ty, fn, o] of listeners) t.removeEventListener(ty, fn, o);
        listeners.length = 0; model = null; proj = null;
      },
    };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Page controller. All text from files and from S10 results is inserted with textContent only. Nothing is stored; nothing is sent.

  function initPage(env) {
    const doc = env.document, win = env.window || root, Parse = env.Parse, examples = env.examples || [];
    const $ = (id) => doc.getElementById(id);
    const el = (tag, attrs, kids) => {
      const e = doc.createElement(tag);
      if (attrs) for (const k of Object.keys(attrs)) { if (k === "text") e.textContent = attrs[k]; else e.setAttribute(k, attrs[k]); }
      for (const kid of kids || []) e.appendChild(typeof kid === "string" ? doc.createTextNode(kid) : kid);
      return e;
    };
    const clear = (n) => { while (n.firstChild) n.removeChild(n.firstChild); };
    const state = { structure: null, meta: null, kind: "auto", residue: null, colour: "uniform", colourAuto: true, palette: "standard", showVariant: true, showSites: {}, vm: null,
      cam: normaliseCamera(DEFAULT_CAMERA), pendingTimer: null, renderer: null, stageFocus: false, warnings: null, metaWarnings: null };

    const status = $("sv-status");
    const say = (t) => { status.textContent = t; };
    for (const row of KEYMAP) $("sv-keymap").appendChild(el("tr", null, [el("td", { text: row.label }), el("td", { text: row.does })]));
    $("sv-keyintro").textContent = TEXT.keyIntro;

    function table(caption, heads, rows, cls) {
      const t = el("table", cls ? { class: cls } : null);
      t.appendChild(el("caption", { text: caption }));
      const th = el("tr");
      for (const h of heads) th.appendChild(el("th", { scope: "col", text: h }));
      t.appendChild(el("thead", null, [th]));
      const tb = el("tbody");
      for (const r of rows) { const tr = el("tr"); r.forEach((c) => tr.appendChild(el("td", { text: String(c) }))); tb.appendChild(tr); }
      t.appendChild(tb);
      return t;
    }

    // A legend sample drawn like the canvas draws a bond: casing under a fill, on the palette's background. It is cloned from the page's own template, so
    // no namespace string is needed here.
    function swatch(color, dash, width, pal) {
      const tpl = $("sv-swatch-template"), proto = tpl && tpl.content ? tpl.content.firstElementChild : null;
      if (!proto) return doc.createTextNode("");
      const svg = proto.cloneNode(true), parts = svg.querySelectorAll("rect, line");
      parts[0].setAttribute("fill", pal.background);
      parts[1].setAttribute("stroke", pal.casing); parts[1].setAttribute("stroke-width", String(width + 3));
      parts[2].setAttribute("stroke", color); parts[2].setAttribute("stroke-width", String(width));
      if (dash && dash.length) parts[2].setAttribute("stroke-dasharray", dash.join(" "));
      return svg;
    }

    function ensureRenderer() {
      if (state.renderer) return state.renderer;
      const canvas = $("sv-canvas");
      state.renderer = createCanvasRenderer(canvas, { palette: state.palette, colour: state.colour, devicePixelRatio: win.devicePixelRatio,
        onView: (cam) => { state.cam = cam; updateDescription(true); }, onPick: (i) => { selectIndex(i); } });
      return state.renderer;
    }

    function stageSize() {
      const stage = $("sv-stage"), w = Math.max(240, Math.floor(stage.clientWidth || 480));
      return { w, h: Math.max(240, Math.min(Math.round(w * 0.72), 520)) };
    }

    function updateDescription(debounce) {
      const run = () => {
        state.pendingTimer = null;
        if (!state.vm) return;
        $("sv-desc").textContent = describeView(state.vm, state.cam);
        $("sv-cam").textContent = `${cameraSentence(state.cam)}`;
        const cv = $("sv-canvas");
        cv.setAttribute("aria-label", `${state.vm.kind.label}. Drawing of the C-alpha trace. ${ensureRenderer().describe()}`);
      };
      if (debounce && win.setTimeout) { if (state.pendingTimer) win.clearTimeout(state.pendingTimer); state.pendingTimer = win.setTimeout(run, 250); } else run();
    }

    function highlightSpec() {
      const vm = state.vm, st = vm.structure;
      return { variants: vm.variants.filter((v) => v.highlight).map((v) => ({ index: v.index, label: `${AA_NAME[v.fileAa] ? v.fileAa : "?"}${v.position} variant position` })),
        selected: vm.selected && vm.selected.index >= 0 ? { index: vm.selected.index, label: `${vm.selected.chain}:${vm.selected.num}` } : null,
        sites: vm.sites.filter((s) => state.showSites[s.rank] !== false).map((s) => ({ rank: s.rank, indices: s.indices, dashed: s.dashed })), muted: vm.muted, showVariant: state.showVariant, showSites: true,
        kindLabel: st ? vm.kind.label : "" };
    }

    function render() {
      const vm = buildViewModel({ structure: state.structure, meta: state.meta, choice: { kind: state.kind, residue: state.residue, colour: state.colour, palette: state.palette } });
      state.vm = vm;
      $("sv-kindline").textContent = vm.kind.label;
      $("sv-kindline").setAttribute("data-kind", vm.kind.key);
      // banner
      const bn = $("sv-banner"); clear(bn); bn.hidden = !vm.banner;
      if (vm.banner) {
        bn.appendChild(el("h2", { id: "sv-banner-title", text: vm.banner.title }));
        for (const p of vm.banner.paragraphs) bn.appendChild(el("p", { text: p }));
        for (const p of vm.banner.extra) bn.appendChild(el("p", { text: p }));
        const c = vm.banner.codes;
        bn.appendChild(el("p", { class: "sv-codes", text: `Gate: answered ${c.answered === null ? "not stated" : c.answered}; stopped at ${c.stopped_at || "not stated"}; reason ${c.reason || "not stated"}; detail code ${c.detail_code || "not stated"}.` }));
        if (vm.banner.nextEvidence.length) bn.appendChild(el("ul", null, vm.banner.nextEvidence.map((e) => el("li", { text: `${e.kind ? e.kind + ": " : ""}${e.detail || ""}` }))));
      }
      // colouring: decided first, because the renderer is told about it below
      const canConf = vm.confidenceMeaning === "plddt";
      if (state.colourAuto) state.colour = canConf ? "confidence" : "uniform";
      else if (!canConf && state.colour === "confidence") state.colour = "uniform";
      // stage
      const stageWrap = $("sv-stage-wrap"), nograph = $("sv-nograph");
      const canDraw = vm.drawModel;
      stageWrap.hidden = !canDraw; $("sv-controls").hidden = !canDraw; $("sv-options").hidden = !vm.structure; $("sv-cam").hidden = !canDraw;
      nograph.hidden = true;
      if (canDraw) {
        const r = ensureRenderer();
        if (!r.available) { stageWrap.hidden = true; nograph.hidden = false; nograph.textContent = TEXT.canvasUnavailable; }
        else {
          const sz = stageSize(); r.resize(sz.w, sz.h);
          r.setColourMode(vm.confidenceMeaning === "plddt" ? state.colour : state.colour === "confidence" ? "uniform" : state.colour);
          r.setPalette(state.palette);
          r.load(buildRenderModel(vm), state.cam);
          r.highlight(highlightSpec());
        }
      } else if (state.renderer) state.renderer.load(null);
      // options
      const cg = $("sv-colour-confidence"); cg.disabled = !canConf;
      $("sv-colour-" + state.colour).checked = true;
      $("sv-colour-note").textContent = canConf ? "" : "Confidence colouring needs a predicted model: choose what the file is, or give an S10 result that says so.";
      // legend
      renderLegend(vm);
      // tables
      const runs = $("sv-runs"); clear(runs);
      if (vm.structure) {
        const rn = vm.runs.map((u) => [chainName(u.chain), `${u.from}${u.fromIns || ""} to ${u.to}`, u.state === "OBS" ? "observed" : u.state === "NA" ? "no value" : `${u.state} ${BANDS.find((b) => b.key === u.state).name}`, u.count]);
        runs.appendChild(table(canConf ? "Confidence runs along the sequence" : "Runs along the sequence (residues with a C-alpha atom)", ["Chain", "Residues", canConf ? "Confidence band" : "State", "Count"], rn));
        if (vm.gaps.length) runs.appendChild(table("Breaks in the trace", ["Chain", "After residue", "Before residue", "Residues without coordinates", "C-alpha distance (angstroms)"],
          vm.gaps.map((g) => [chainName(g.chain), g.after, g.before, g.missing === null ? "not a numbering jump" : g.missing, g.distance === null ? "" : f1(g.distance)])));
        runs.appendChild(table("Chains", ["Chain", "Residues drawn", "First", "Last"], vm.chainsTable.map((c) => [chainName(c.id), c.count, c.first, c.last])));
      }
      $("sv-runs-details").hidden = !vm.structure;
      renderInterest(vm);
      renderAllResidues(vm);
      renderProv(vm);
      renderSites(vm);
      renderLigands(vm);
      renderSiteToggles(vm);
      // residue lookup
      const rn = $("sv-resnum"); rn.disabled = !vm.structure || vm.isoform;
      if (vm.structure) { const first = vm.structure.residues[0].num, last = vm.structure.residues[vm.structure.residues.length - 1].num; $("sv-resrange").textContent = `(file numbers ${Math.min(first, last)} to ${Math.max(first, last)})`; } else $("sv-resrange").textContent = "";
      $("sv-resbtn").disabled = rn.disabled;
      updateDescription(false);
      $("sv-warnings").textContent = [].concat(state.warnings || [], state.metaWarnings || []).map((w) => w.message).join(" ");
    }

    function renderLegend(vm) {
      const lg = $("sv-legend"); clear(lg);
      if (!vm.structure) return;
      const pal = PALETTES[state.palette] || PALETTES.standard;
      const items = [];
      const mode = vm.confidenceMeaning === "plddt" ? state.colour : state.colour === "confidence" ? "uniform" : state.colour;
      if (mode === "confidence") for (const b of BANDS) items.push([swatch(pal.bands[b.key], b.dash, b.width, pal), `${b.key}: ${b.name}, pLDDT ${b.range} (${b.pattern})`]);
      else if (mode === "chain") vm.chainsTable.forEach((c, k) => items.push([swatch(pal.chains[k % pal.chains.length], CHAIN_DASH[k % CHAIN_DASH.length], 4, pal), `Chain ${chainName(c.id)}: ${plural(c.count, "residue")}, ${c.first} to ${c.last}`]));
      else items.push([swatch(pal.uniform, [], 4, pal), "One colour for every residue: no confidence is shown"]);
      items.push([swatch(pal.gap, [2, 4], 1.5, pal), "Dotted connector: a break in the trace (residues without coordinates)"]);
      const ul = el("ul", { class: "sv-legend-list", "aria-label": "Legend" });
      for (const [sw, txt] of items) ul.appendChild(el("li", null, [sw, doc.createTextNode(" " + txt)]));
      lg.appendChild(ul);
    }

    function renderInterest(vm) {
      const box = $("sv-interest"); clear(box);
      const rows = interestingResidues(vm);
      if (!rows.length) { box.appendChild(el("p", { class: "meta", text: "No residue is highlighted yet. Enter a residue number, click the view, or load an S10 result that names a variant position." })); return; }
      box.appendChild(table("Highlighted residues", ["Chain", "Residue", "Name", vm.confidenceMeaning === "plddt" ? "pLDDT" : "Column value", "Band", "Why"], rows.map((r) => [r.chain, r.num, r.name, r.value, r.band, r.why])));
    }

    function renderAllResidues(vm) {
      const box = $("sv-allres"); clear(box);
      const det = $("sv-allres-details"); det.hidden = !vm.structure;
      if (!vm.structure) return;
      const t = residueTable(vm, 1000);
      box.appendChild(table(`Residues with a C-alpha atom${t.truncated ? ` (first ${t.rows.length} of ${t.total}; use the residue field for others)` : ""}`, ["Chain", "Residue", "Name", vm.confidenceMeaning === "plddt" ? "pLDDT" : "Column value", "Band", "Notes"], t.rows.map((r) => [r.chain, r.num, r.name, r.value, r.band, r.note])));
    }

    function renderProv(vm) {
      const dl = $("sv-prov"); clear(dl);
      for (const [k, v] of vm.provenanceRows) { dl.appendChild(el("dt", { text: k })); dl.appendChild(el("dd", { text: v })); }
      const fl = $("sv-flags"); clear(fl);
      for (const f of vm.flags) fl.appendChild(el("li", { class: "sv-flag", text: f.text }));
      fl.hidden = vm.flags.length === 0;
    }

    function renderSites(vm) {
      const box = $("sv-sites"); clear(box);
      if (vm.sites.length) {
        box.appendChild(table("Candidate ligand-binding sites (predicted), in the order S10 ranked them", ["Site", "Basis", `Reported probability, ${calibrationWord(vm)} (lower bound)`, "Residues in the S10 list", "Found in this file"],
          vm.sites.map((s) => [`S${s.rank}`, s.basisText, s.p_site === null ? "not applicable" : `${f2(s.p_site)}${s.p_site_lower !== null ? ` (${f2(s.p_site_lower)})` : ""}`, s.residues.join(", "), `${s.indices.length} of ${s.residues.length}${s.dashed ? "; candidate only, not passed on" : ""}`])));
        box.appendChild(el("p", { class: "meta", text: TEXT.siteNote }));
      } else box.appendChild(el("p", { text: vm.meta ? TEXT.notResolved : "No S10 result is loaded, so no sites are shown." }));
    }

    function renderLigands(vm) {
      const box = $("sv-ligands"); clear(box);
      const det = $("sv-ligands-details"); det.hidden = !(vm.ligands && vm.ligands.length);
      if (!vm.ligands || !vm.ligands.length) return;
      const lab = vm.kind.key === "predicted" || vm.kind.key === "user_supplied" ? TEXT.poseLabel : TEXT.ligandLabel;
      box.appendChild(table(TEXT.ligandsListed, ["Chain", "Number", "Name", "Atoms", "Label"], vm.ligands.map((l) => [chainName(l.chain), `${l.num}${l.ins || ""}`, l.name, l.atoms, lab])));
      if (vm.kind.key === "predicted" || vm.kind.key === "user_supplied") box.appendChild(el("p", { class: "meta", text: TEXT.poseNote }));
    }

    function renderSiteToggles(vm) {
      const box = $("sv-sitetoggles"); clear(box);
      for (const s of vm.sites) {
        const id = `sv-site-${s.rank}`;
        const cb = el("input", { type: "checkbox", id, "data-site": String(s.rank) });
        cb.checked = state.showSites[s.rank] !== false;
        box.appendChild(el("div", { class: "sv-opt" }, [cb, el("label", { for: id, text: `Show candidate site S${s.rank} (predicted)` })]));
      }
    }

    // inputs ---------------------------------------------------------------------------------------------------------------------------------
    // A read that fails leaves nothing of the earlier file on screen, so that an old picture is never taken for the new file.
    function failCoordinates(code, message) {
      state.structure = null; state.warnings = null; state.residue = null;
      say(`Could not read the coordinates (${code}): ${message}`);
      $("sv-error").textContent = `${code}: ${message}`;
      render();
      return false;
    }

    function failMeta(code, message) {
      state.meta = null; state.metaWarnings = null; state.showSites = {};
      say(`Could not read the S10 result (${code}): ${message}`);
      $("sv-error").textContent = `${code}: ${message}`;
      render();
      return false;
    }

    function resetOrigin() { state.kind = "auto"; state.colourAuto = true; $("sv-kind").value = "auto"; }

    function loadCoordinates(text, byteLength) {
      const res = Parse.parseStructure(text, byteLength ? { byteLength } : undefined);
      if (!res.ok) return failCoordinates(res.error.code, res.error.message);
      $("sv-error").textContent = "";
      state.structure = res.structure; state.warnings = res.warnings; state.residue = null; state.cam = normaliseCamera(DEFAULT_CAMERA);
      resetOrigin(); // an origin chosen for one file is never carried over to another
      render();
      const c = res.structure.counts;
      say(`Read ${plural(c.ca, "residue")} with a C-alpha atom in ${plural(c.chains, "chain")} from ${res.structure.format === "pdb" ? "PDB" : "mmCIF"} text. ${state.vm.kind.label}.`);
      return true;
    }

    function loadMeta(text) {
      const res = Parse.readS10Result(text);
      if (!res.ok) return failMeta(res.error.code, res.error.message);
      $("sv-error").textContent = "";
      state.meta = res.meta; state.metaWarnings = res.warnings; state.showSites = {};
      render();
      say(`Read an S10 result: ${state.vm.kind.label}${state.vm.banner ? `. ${state.vm.banner.title}` : ""}.`);
      return true;
    }

    function clearAll() {
      state.structure = null; state.meta = null; state.warnings = null; state.metaWarnings = null; state.residue = null; state.cam = normaliseCamera(DEFAULT_CAMERA); state.showSites = {};
      resetOrigin(); $("sv-error").textContent = "";
      for (const id of ["sv-paste", "sv-s10-paste"]) $(id).value = "";
      render();
      say("Cleared. Nothing is loaded.");
    }

    function readFile(file, then, limit, fail) {
      if (file.size > limit) { fail("E_TOO_LARGE", `The file is ${(file.size / 1e6).toFixed(1)} MB; this viewer reads files up to ${limit >= 1e6 ? (limit / 1e6).toFixed(0) + " MB" : (limit / 1e3).toFixed(0) + " KB"}. The file was not read.`); return; }
      const done = (text) => then(text, file.size);
      if (typeof file.text === "function") file.text().then(done, () => say("The file could not be read."));
      else { const fr = new win.FileReader(); fr.onload = () => done(String(fr.result)); fr.onerror = () => say("The file could not be read."); fr.readAsText(file); }
    }

    function selectIndex(i) {
      if (!state.vm || !state.vm.structure) return;
      const r = state.vm.structure.residues[i];
      state.residue = r.num;
      render();
      const s = state.vm.selected;
      say(`Selected residue ${s.num} (${AA_NAME[s.aa] || s.aa}), chain ${s.chain}${s.b !== null ? `, ${state.vm.confidenceMeaning === "plddt" ? "pLDDT" : "value"} ${f1(s.b)}${s.band >= 0 ? `, ${BANDS[s.band].name.toLowerCase()} band` : ""}` : ""}.`);
    }

    function act(action, fine) {
      state.cam = applyAction(state.cam, action, fine);
      if (state.renderer) state.renderer.setView(state.cam);
      say(`${action === "reset" ? "View reset. " : ""}${cameraSentence(state.cam)}`);
      updateDescription(true);
    }

    // wiring ----------------------------------------------------------------------------------------------------------------------------------
    $("sv-file").addEventListener("change", (e) => { const f = e.target.files && e.target.files[0]; if (f) readFile(f, loadCoordinates, Parse.LIMITS.maxBytes, failCoordinates); });
    $("sv-s10-file").addEventListener("change", (e) => { const f = e.target.files && e.target.files[0]; if (f) readFile(f, (t) => loadMeta(t), Parse.LIMITS.maxJsonBytes, failMeta); });
    $("sv-paste-go").addEventListener("click", () => loadCoordinates($("sv-paste").value));
    $("sv-s10-go").addEventListener("click", () => loadMeta($("sv-s10-paste").value));
    $("sv-clear").addEventListener("click", clearAll);
    $("sv-kind").addEventListener("change", (e) => { state.kind = e.target.value; render(); say(`Origin set to: ${state.vm.kind.label}.`); });
    $("sv-controls").addEventListener("click", (e) => { const b = e.target.closest ? e.target.closest("button[data-act]") : null; if (b) act(b.getAttribute("data-act"), false); });
    const stage = $("sv-stage");
    stage.addEventListener("keydown", (e) => { const k = keyAction(e); if (!k) return; e.preventDefault(); act(k.action, k.fine); });
    stage.addEventListener("focus", () => { state.stageFocus = true; });
    stage.addEventListener("blur", () => { state.stageFocus = false; });
    stage.addEventListener("pointerdown", () => { if (stage.focus) stage.focus(); });
    stage.addEventListener("wheel", (e) => {
      if (!state.stageFocus || !state.vm || !state.vm.drawModel) return; // the wheel scrolls the page unless the view has focus
      e.preventDefault();
      const unit = e.deltaMode === 1 ? 16 : 1, f = Math.exp(-(e.deltaY * unit) * 0.0015);
      state.cam = normaliseCamera({ yaw: state.cam.yaw, pitch: state.cam.pitch, zoom: state.cam.zoom * f });
      if (state.renderer) state.renderer.setView(state.cam);
      say(cameraSentence(state.cam)); updateDescription(true);
    }, { passive: false });
    for (const r of doc.querySelectorAll("input[name='sv-colour']")) r.addEventListener("change", (e) => { state.colour = e.target.value; state.colourAuto = false; render(); say(`Colouring by ${e.target.value}.`); });
    $("sv-palette").addEventListener("change", (e) => { state.palette = e.target.value; render(); say(`Palette: ${(PALETTES[state.palette] || PALETTES.standard).label}.`); });
    $("sv-showvar").addEventListener("change", (e) => { state.showVariant = e.target.checked; if (state.renderer && state.vm) state.renderer.highlight(highlightSpec()); say(e.target.checked ? "Variant position marker on." : "Variant position marker off."); });
    $("sv-sitetoggles").addEventListener("change", (e) => { const k = e.target.getAttribute("data-site"); if (!k) return; state.showSites[k] = e.target.checked; if (state.renderer && state.vm) state.renderer.highlight(highlightSpec()); say(`Candidate site S${k} ${e.target.checked ? "shown" : "hidden"}.`); });
    $("sv-resform").addEventListener("submit", (e) => {
      e.preventDefault();
      const v = $("sv-resnum").value.trim();
      if (!/^-?\d+$/.test(v)) { $("sv-resout").textContent = "Enter a whole residue number."; return; }
      state.residue = parseInt(v, 10); render();
      const s = state.vm.selected;
      $("sv-resout").textContent = s && s.index >= 0 ? `Residue ${s.num} (${AA_NAME[s.aa] || s.aa}), chain ${s.chain}${s.chains.length > 1 ? ` (also in chains ${s.chains.slice(1).join(", ")}; the first is shown)` : ""}${s.b !== null ? `, ${state.vm.confidenceMeaning === "plddt" ? "pLDDT" : "value"} ${f1(s.b)}${s.band >= 0 ? `, ${BANDS[s.band].name.toLowerCase()} band` : ""}` : ""}.` : `Residue ${state.residue} is not in this file.`;
      say($("sv-resout").textContent);
    });
    const exBox = $("sv-examples");
    for (const ex of examples) {
      const b = el("button", { type: "button", class: "sv-btn", "data-example": ex.id, text: ex.title });
      exBox.appendChild(el("li", null, [b]));
    }
    exBox.addEventListener("click", (e) => {
      const b = e.target.closest ? e.target.closest("button[data-example]") : null; if (!b) return;
      const ex = examples.find((x) => x.id === b.getAttribute("data-example")); if (!ex) return;
      state.structure = null; state.meta = null; state.warnings = null; state.metaWarnings = null; state.showSites = {}; state.residue = null; state.colourAuto = true;
      $("sv-error").textContent = ""; resetOrigin();
      let ok = true;
      if (ex.coordinates) ok = loadCoordinates(ex.coordinates, ex.coordinates.length);
      else render();
      if (ok && ex.s10) loadMeta(ex.s10);
      say(`Loaded the synthetic example: ${ex.title}. ${state.vm.kind.label}${state.vm.banner ? `. ${state.vm.banner.title}` : ""}.`);
    });
    if (win.addEventListener) win.addEventListener("resize", () => { if (state.vm && state.vm.drawModel && state.renderer && state.renderer.available) { const sz = stageSize(); state.renderer.resize(sz.w, sz.h); } });

    render();
    return { state, render, loadCoordinates, loadMeta, clearAll, act, selectIndex, flush() { if (state.pendingTimer) { win.clearTimeout(state.pendingTimer); updateDescription(false); } }, renderer: () => state.renderer,
      destroy() { if (state.pendingTimer) win.clearTimeout(state.pendingTimer); if (state.renderer) state.renderer.destroy(); } };
  }

  // Start by itself on the viewer page (a script at the end of the body; the page's policy forbids inline scripts). Not on any other page, not under Node.
  if (typeof document !== "undefined" && document.getElementById && document.getElementById("sv-stage") && root.StructViewParse) {
    initPage({ document, window: root, Parse: root.StructViewParse, examples: root.StructViewExamples || [] });
  }

  return { TEXT, KEYMAP, BANDS, BAND_EDGES, PALETTES, CHAIN_DASH, DEFAULT_CAMERA, CAMERA_LIMITS, STEP, EYE_DISTANCE, AA_NAME, BASIS_TEXT, FLAG_TEXT, DETAIL_TEXT,
    bandIndex, relativeLuminance, contrastRatio, normaliseCamera, applyAction, keyAction, rotationMatrix, modelFrame, projectPoints, pickNearest, decideKind,
    buildViewModel, describeView, cameraSentence, residueTable, interestingResidues, buildRenderModel, buildDrawList, createCanvasRenderer, initPage };
});
