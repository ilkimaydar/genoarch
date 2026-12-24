/* Genoarch engine (JavaScript port of core/genoarch_core/engine.py).
 * Runs fully in the browser (or Node) on the compact index. Every reduction that
 * feeds a ranking runs in the same order as the Python engine, so disease scores
 * and null statistics are bit-identical; see scripts/parity_check.mjs.
 * Research use only: not a medical device, not for diagnosis. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchEngine = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";
  const ENGINE_VERSION = "0.1.0";
  const MODES = ["asymmetric", "blended", "symmetric"];
  const UNIVERSES = { omim: ["OMIM", "DECIPHER"], all: ["OMIM", "DECIPHER", "ORPHA"] };
  const RESEARCH_USE_ONLY = "Research use only. Genoarch is not a medical device and must not be used for diagnosis, " +
    "treatment or any clinical decision.";
  const DEFAULTS = { mode: "blended", universe: "omim", T: 1.0, beta: 0.0, w: 0.1, alpha: 0.05, null_samples: 100,
    ic_bins: 10, eps: 0.05, q_max: 0.99, eig_top_k: 50, eig_min_ic: 1.0, hyp_top_diseases: 10, hyp_min_ic: 3.0,
    hyp_min_terms: 2 };
  const IC_SCALE = 1000000, FREQ_SCALE = 10000, UNKNOWN_FREQUENCY = 0.5;
  const PHENOTYPIC_ABNORMALITY = "HP:0000118";

  // ---------------------------------------------------------------- PRNG
  function fnv1a32(text) {
    let h = 0x811c9dc5 >>> 0;
    const bytes = new TextEncoder().encode(text);
    for (let i = 0; i < bytes.length; i++) h = Math.imul(h ^ bytes[i], 0x01000193) >>> 0;
    return h >>> 0;
  }
  function mulberry32(seed) {
    let a = seed | 0;
    return function () {
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // ------------------------------------------------------------- helpers
  const pad7 = (n) => "HP:" + String(n).padStart(7, "0");
  function undelta(arr) { const out = new Int32Array(arr.length); let acc = 0; for (let i = 0; i < arr.length; i++) { acc += arr[i]; out[i] = acc; } return out; }
  function bsearch(arr, v) { let lo = 0, hi = arr.length - 1; while (lo <= hi) { const m = (lo + hi) >> 1; const x = arr[m]; if (x === v) return true; if (x < v) lo = m + 1; else hi = m - 1; } return false; }
  function seqSum(arr) { let s = 0; for (let i = 0; i < arr.length; i++) s += arr[i]; return s; }
  function fixed4(x) { return Number(x).toFixed(4); }
  function h2(q) { return q > 0 && q < 1 ? -(q * Math.log2(q) + (1.0 - q) * Math.log2(1.0 - q)) : 0; }
  function normalizeHpoId(raw) {
    if (raw === null || raw === undefined) return null;
    let s = String(raw).trim();
    if (!s) return null;
    if (s.toLowerCase().startsWith("http")) { const m = s.match(/\/obo\/([A-Za-z]+)_(\d+)$/); if (m) s = m[1] + ":" + m[2]; }
    const m = s.toUpperCase().match(/^(?:HP)[:_]?(\d{1,7})$/);
    return m ? "HP:" + m[1].padStart(7, "0") : null;
  }
  class QueryError extends Error {}

  // ------------------------------------------------------- knowledge base
  function buildKB(doc) {
    if (!doc || doc.format !== "genoarch-index") throw new Error("not a genoarch-index document");
    const T = doc.terms, nT = T.hp.length;
    const kb = { meta: doc.meta || {}, nT };
    kb.termIds = T.hp.map(pad7);
    kb.termIndex = new Map(kb.termIds.map((t, i) => [t, i]));
    kb.names = T.name; kb.synonyms = T.syn;
    kb.parents = T.par.map((p) => Int32Array.from(p).sort());
    kb.ic = new Float64Array(nT); kb.cnt = new Int32Array(nT);
    for (let i = 0; i < nT; i++) { kb.ic[i] = T.ic6[i] / IC_SCALE; kb.cnt[i] = T.cnt[i]; }
    kb.children = Array.from({ length: nT }, () => []);
    for (let i = 0; i < nT; i++) for (const p of kb.parents[i]) kb.children[p].push(i);
    kb.children = kb.children.map((c) => Int32Array.from(c).sort());
    if (T.anc) kb.ancestors = T.anc.map(undelta);
    else {
      const memo = new Array(nT);
      const anc = (i) => { if (memo[i]) return memo[i]; const s = new Set([i]); for (const p of kb.parents[i]) for (const a of anc(p)) s.add(a); memo[i] = Int32Array.from(s).sort(); return memo[i]; };
      for (let i = 0; i < nT; i++) anc(i);
      kb.ancestors = memo;
    }
    kb.ancOff = new Int32Array(nT + 1);
    for (let i = 0; i < nT; i++) kb.ancOff[i + 1] = kb.ancOff[i] + kb.ancestors[i].length;
    kb.ancFlat = new Int32Array(kb.ancOff[nT]);
    for (let i = 0; i < nT; i++) kb.ancFlat.set(kb.ancestors[i], kb.ancOff[i]);
    kb.altMap = new Map(doc.alt.map(([a, i]) => [pad7(a), i]));
    kb.otherTerms = new Map(doc.other.map((n, k) => [pad7(n), (doc.other_names || [])[k] || ""]));
    kb.root = kb.termIndex.get(PHENOTYPIC_ABNORMALITY);

    const D = doc.diseases, nD = D.id.length;
    kb.nD = nD; kb.diseaseIds = D.id; kb.diseaseNames = D.name;
    kb.diseaseIndex = new Map(D.id.map((d, i) => [d, i]));
    kb.diseaseSource = D.id.map((d) => d.split(":")[0]);
    kb.annTerms = new Array(nD); kb.annFreqs = new Array(nD);
    kb.annLen = new Int32Array(nD); kb.annOff = new Int32Array(nD + 1);
    for (let d = 0; d < nD; d++) {
      const t = undelta(D.ann[d]), f = new Float64Array(t.length);
      for (let j = 0; j < t.length; j++) f[j] = D.f4[d][j] < 0 ? NaN : D.f4[d][j] / FREQ_SCALE;
      kb.annTerms[d] = t; kb.annFreqs[d] = f; kb.annLen[d] = t.length; kb.annOff[d + 1] = kb.annOff[d] + t.length;
    }
    const nA = kb.annOff[nD];
    kb.flatAnnDisease = new Int32Array(nA); kb.flatAnnTerm = new Int32Array(nA); kb.flatAnnFreqEff = new Float64Array(nA);
    for (let d = 0; d < nD; d++) {
      const o = kb.annOff[d];
      for (let j = 0; j < kb.annLen[d]; j++) {
        kb.flatAnnDisease[o + j] = d; kb.flatAnnTerm[o + j] = kb.annTerms[d][j];
        const f = kb.annFreqs[d][j]; kb.flatAnnFreqEff[o + j] = Number.isNaN(f) ? UNKNOWN_FREQUENCY : f;
      }
    }
    // propagated annotation sets and postings (diseases per term, ascending)
    kb.prop = new Array(nD);
    const mark = new Int32Array(nT).fill(-1);
    const postCount = new Int32Array(nT);
    for (let d = 0; d < nD; d++) {
      const acc = [];
      for (const t of kb.annTerms[d]) for (const a of kb.ancestors[t]) if (mark[a] !== d) { mark[a] = d; acc.push(a); }
      const arr = Int32Array.from(acc).sort(); kb.prop[d] = arr;
      for (const a of arr) postCount[a]++;
    }
    kb.postOff = new Int32Array(nT + 1);
    for (let i = 0; i < nT; i++) kb.postOff[i + 1] = kb.postOff[i] + postCount[i];
    kb.postFlat = new Int32Array(kb.postOff[nT]);
    const fill = kb.postOff.slice(0, nT);
    for (let d = 0; d < nD; d++) for (const a of kb.prop[d]) kb.postFlat[fill[a]++] = d;

    const G = doc.genes, nG = G.sym.length;
    kb.nG = nG; kb.geneSymbols = G.sym; kb.geneNcbi = G.ncbi;
    kb.geneDiseases = G.dis.map(undelta); kb.geneAssoc = G.assoc;
    kb.diseaseGenes = Array.from({ length: nD }, () => []);
    for (let g = 0; g < nG; g++) for (const d of kb.geneDiseases[g]) kb.diseaseGenes[d].push(g);
    kb.kGenes = new Int32Array(nD);
    for (let d = 0; d < nD; d++) kb.kGenes[d] = kb.diseaseGenes[d].length;
    kb._ascCache = new Map(); kb._descCache = new Map(); kb._descendants = new Map();
    return kb;
  }

  // -------------------------------------------------------------- engine
  class Engine {
    constructor(doc, calibration) {
      this.kb = buildKB(doc);
      this.calibration = calibration || {};
      this.version = ENGINE_VERSION;
      this._universes = new Map();
      this._search = null;
    }
    termLabel(i) { return { id: this.kb.termIds[i], name: this.kb.names[i] }; }
    diseaseLabel(d) { return { id: this.kb.diseaseIds[d], name: this.kb.diseaseNames[d] }; }
    isAncestor(a, t) { return bsearch(this.kb.ancestors[t], a); }
    ancByIc(i) {
      const kb = this.kb; let hit = kb._ascCache.get(i); if (hit) return hit;
      hit = Array.from(kb.ancestors[i]).sort((x, y) => (kb.ic[x] - kb.ic[y]) || (x - y));
      kb._ascCache.set(i, hit); return hit;
    }
    ancByIcDesc(i) {
      const kb = this.kb; let hit = kb._descCache.get(i); if (hit) return hit;
      hit = Array.from(kb.ancestors[i]).sort((x, y) => (kb.ic[y] - kb.ic[x]) || (x - y));
      kb._descCache.set(i, hit); return hit;
    }
    descendants(i) {
      const kb = this.kb; let hit = kb._descendants.get(i); if (hit) return hit;
      const seen = new Set([i]), stack = [i];
      while (stack.length) { const c = stack.pop(); for (const k of kb.children[c]) if (!seen.has(k)) { seen.add(k); stack.push(k); } }
      hit = Int32Array.from(seen).sort(); if (kb._descendants.size < 4096) kb._descendants.set(i, hit); return hit;
    }
    resolve(raw) {
      const kb = this.kb, tid = normalizeHpoId(raw);
      if (tid === null) return [null, "invalid"];
      if (kb.termIndex.has(tid)) return [kb.termIndex.get(tid), "ok"];
      if (kb.altMap.has(tid)) return [kb.altMap.get(tid), "alt"];
      if (kb.otherTerms.has(tid)) return [null, "not_phenotype"];
      return [null, "unknown"];
    }

    settings(o) {
      o = o || {};
      const cal = this.calibration;
      const mode = o.mode || cal.default_mode || DEFAULTS.mode;
      const universe = o.universe || cal.default_universe || DEFAULTS.universe;
      if (!MODES.includes(mode)) throw new QueryError("mode must be one of " + MODES.join(", "));
      if (!(universe in UNIVERSES)) throw new QueryError("universe must be one of omim, all");
      const fitted = ((cal.params || {})[mode] || {})[universe] || {};
      const s = Object.assign({}, DEFAULTS);
      for (const [k, v] of Object.entries(cal.constants || {})) if (k in DEFAULTS) s[k] = v;
      s.mode = mode; s.universe = universe;
      s.T = Number(o.T != null ? o.T : (fitted.T != null ? fitted.T : DEFAULTS.T));
      s.beta = Number(o.beta != null ? o.beta : (fitted.beta != null ? fitted.beta : DEFAULTS.beta));
      if (mode === "blended") s.w = Number(o.w != null ? o.w : (fitted.w != null ? fitted.w : DEFAULTS.w));
      else s.w = mode === "symmetric" ? 0.5 : 0.0;
      if (!(s.w >= 0 && s.w <= 1)) throw new QueryError("w must be in [0, 1]");
      if (!(s.beta >= 0)) throw new QueryError("beta must be >= 0");
      s.null_samples = Math.trunc(Number(o.null_samples != null ? o.null_samples : s.null_samples));
      s.alpha = Number(o.alpha != null ? o.alpha : s.alpha);
      // SCOPE02-008: the flag says only that the fitted values were used; the strict test shows the confidence runs high without the case's own paper.
      // `calibrated` is the deprecated name of the same flag, kept for one release (docs/DATA_CARD.md, "Deprecated key"); both keys always carry the same value.
      s.fitted_values = Object.keys(fitted).length > 0 && o.T == null && o.beta == null && o.w == null;
      s.calibrated = s.fitted_values;
      if (!(s.T > 0)) throw new QueryError("T must be positive");
      if (!(s.null_samples >= 0 && s.null_samples <= 1000)) throw new QueryError("null_samples must be in [0, 1000]");
      return s;
    }

    universe(name, exclude) {
      const kb = this.kb;
      const excl = Array.from(new Set((exclude || []).map(Number))).sort((a, b) => a - b);
      if (!excl.length && this._universes.has(name)) return this._universes.get(name);
      const prefixes = new Set(UNIVERSES[name]);
      const mask = new Uint8Array(kb.nD);
      for (let d = 0; d < kb.nD; d++) mask[d] = prefixes.has(kb.diseaseSource[d]) ? 1 : 0;
      for (const d of excl) mask[d] = 0;
      const uidx = []; for (let d = 0; d < kb.nD; d++) if (mask[d]) uidx.push(d);
      const inPool = new Uint8Array(kb.nT);
      for (let i = 0; i < kb.flatAnnTerm.length; i++) if (mask[kb.flatAnnDisease[i]]) inPool[kb.flatAnnTerm[i]] = 1;
      const pool = []; for (let t = 0; t < kb.nT; t++) if (inPool[t]) pool.push(t);
      pool.sort((x, y) => (kb.ic[x] - kb.ic[y]) || (x - y));
      const nb = Math.max(1, Math.min(DEFAULTS.ic_bins, pool.length));
      const bins = [], edges = [];
      for (let b = 0; b < nb; b++) {
        const lo = Math.floor((b * pool.length) / nb), hi = Math.floor(((b + 1) * pool.length) / nb);
        const bin = pool.slice(lo, hi); bins.push(bin); edges.push(kb.ic[bin[bin.length - 1]]);
      }
      const gDis = [], gOff = [], gIds = [];
      for (let g = 0; g < kb.nG; g++) {
        const ds = []; for (const d of kb.geneDiseases[g]) if (mask[d]) ds.push(d);
        if (ds.length) { gOff.push(gDis.length); for (const d of ds) gDis.push(d); gIds.push(g); }
      }
      const dgDis = [], dgGene = [];
      for (const d of uidx) for (const g of kb.diseaseGenes[d]) { dgDis.push(d); dgGene.push(g); }
      const disWithGenes = Array.from(new Set(dgDis)).sort((a, b) => a - b);
      const u = { name, mask, uidx: Int32Array.from(uidx), bins, edges, gDis: Int32Array.from(gDis), gOff: Int32Array.from(gOff),
        gIds: Int32Array.from(gIds), dgDis: Int32Array.from(dgDis), dgGene: Int32Array.from(dgGene), disWithGenes, excluded: excl };
      if (!excl.length) this._universes.set(name, u);
      return u;
    }

    prepare(present, absent) {
      const kb = this.kb, warnings = [], unresolved = [];
      const resolveAll = (items, role) => {
        const out = [];
        for (const raw of items || []) {
          const [i, status] = this.resolve(String(raw));
          if (i === null) { unresolved.push({ input: String(raw), status, role }); continue; }
          if (status === "alt") warnings.push(`${raw} was mapped to its current id ${kb.termIds[i]}.`);
          out.push(i);
        }
        return Array.from(new Set(out)).sort((a, b) => a - b);
      };
      const pres = resolveAll(present, "present");
      let absn = resolveAll(absent, "absent");
      const implied = new Set();
      for (const p of pres) for (const a of kb.ancestors[p]) implied.add(a);
      for (const e of absn) if (implied.has(e)) warnings.push(`${kb.termIds[e]} was marked absent but is implied by a present term; ignored as absent.`);
      absn = absn.filter((e) => !implied.has(e));
      const presUsed = pres.filter((p) => !pres.some((q) => q !== p && this.isAncestor(p, q)));
      const absUsed = absn.filter((e) => !absn.some((f) => f !== e && this.isAncestor(f, e)));
      if (presUsed.length < pres.length) warnings.push("Present terms that are ancestors of other present terms were folded into the more specific term.");
      return { present: pres, absent: absn, present_used: presUsed, absent_used: absUsed, unresolved, warnings };
    }

    // ------------------------------------------------------------ scoring
    bmRow(p, row) {
      const kb = this.kb; row.fill(0);
      for (const a of this.ancByIc(p)) {
        const ica = kb.ic[a];
        if (ica > 0) for (let k = kb.postOff[a]; k < kb.postOff[a + 1]; k++) row[kb.postFlat[k]] = ica;
      }
      return row;
    }
    bmMatrix(terms) { return terms.map((p) => this.bmRow(p, new Float64Array(this.kb.nD))); }
    sDP(terms) {
      const kb = this.kb, inQ = new Uint8Array(kb.nT);
      for (const p of terms) for (const a of kb.ancestors[p]) inQ[a] = 1;
      const m = new Float64Array(kb.nT);
      for (let t = 0; t < kb.nT; t++) {
        let best = 0;
        for (let k = kb.ancOff[t]; k < kb.ancOff[t + 1]; k++) { const a = kb.ancFlat[k]; const v = inQ[a] ? kb.ic[a] : 0.0; if (v > best) best = v; }
        m[t] = best;
      }
      const sums = new Float64Array(kb.nD);
      for (let i = 0; i < kb.flatAnnTerm.length; i++) sums[kb.flatAnnDisease[i]] += m[kb.flatAnnTerm[i]];
      for (let d = 0; d < kb.nD; d++) sums[d] = sums[d] / kb.annLen[d];
      return sums;
    }
    absentFrequencies(e) {
      const kb = this.kb, inDesc = new Uint8Array(kb.nT);
      for (const t of this.descendants(e)) inDesc[t] = 1;
      const fe = new Float64Array(kb.nD);
      for (let d = 0; d < kb.nD; d++) {
        let best = 0;
        for (let k = kb.annOff[d]; k < kb.annOff[d + 1]; k++) { const v = inDesc[kb.flatAnnTerm[k]] ? kb.flatAnnFreqEff[k] : 0.0; if (v > best) best = v; }
        fe[d] = best;
      }
      return fe;
    }
    penalty(absent) {
      const kb = this.kb, pen = new Float64Array(kb.nD);
      for (const e of absent) { const fe = this.absentFrequencies(e); const ice = kb.ic[e]; for (let d = 0; d < kb.nD; d++) pen[d] += ice * fe[d]; }
      return pen;
    }
    components(present, absent, needDp) {
      const nD = this.kb.nD, bm = this.bmMatrix(present), acc = new Float64Array(nD);
      for (const row of bm) for (let d = 0; d < nD; d++) acc[d] += row[d];
      const n = Math.max(present.length, 1);
      for (let d = 0; d < nD; d++) acc[d] = acc[d] / n;
      return { bm, s_pd: acc, s_dp: needDp ? this.sDP(present) : null, pen: absent.length ? this.penalty(absent) : null, n };
    }
    static combine(comp, mode, beta, w) {
      const nD = comp.s_pd.length, out = new Float64Array(nD);
      for (let d = 0; d < nD; d++) {
        let base;
        if (mode === "symmetric") base = 0.5 * (comp.s_pd[d] + comp.s_dp[d]);
        else if (mode === "blended") base = (1.0 - w) * comp.s_pd[d] + w * comp.s_dp[d];
        else base = comp.s_pd[d];
        out[d] = beta && comp.pen ? base - beta * comp.pen[d] / comp.n : base;
      }
      return out;
    }
    order(score, uidx) { return Array.from(uidx).sort((a, b) => (score[b] - score[a]) || (a - b)); }
    posterior(score, uidx, T) {
      let smax = -Infinity; for (const d of uidx) if (score[d] > smax) smax = score[d];
      const w = new Float64Array(uidx.length);
      for (let i = 0; i < uidx.length; i++) w[i] = Math.exp((score[uidx[i]] - smax) / T);
      const Z = seqSum(w), post = new Float64Array(this.kb.nD);
      for (let i = 0; i < uidx.length; i++) post[uidx[i]] = w[i] / Z;
      return post;
    }

    // --------------------------------------------------------- null model
    nullTest(q, s, u, comp, score) {
      const kb = this.kb, R = s.null_samples, uidx = u.uidx, nU = uidx.length, nD = kb.nD;
      if (R < 20) return { samples: R, p_value: null, abstain: false, alpha: s.alpha, z: null };
      // F03: the seed holds the present terms only. Absent terms are not part of it, so at the fitted absent weight (0) marking a phenotype absent
      // cannot change the random patients or p. The trailing "|" keeps the seed text of inputs without absent terms identical to the earlier format.
      const seedText = `genoarch-null|${s.mode}|${s.universe}|${fixed4(s.beta)}|${fixed4(s.w)}|` +
        q.present_used.map((p) => kb.termIds[p]).join(",") + "|";
      const rng = mulberry32(fnv1a32(seedText));
      const termBins = q.present_used.map((p) => {
        let icp = -Infinity; for (const a of kb.ancestors[p]) if (kb.ic[a] > icp) icp = kb.ic[a];
        const b = u.edges.findIndex((e) => icp <= e); return b >= 0 ? b : u.edges.length - 1;
      });
      const n = comp.n, S = new Float64Array(R * nU), row = new Float64Array(nD), acc = new Float64Array(nD);
      for (let r = 0; r < R; r++) {
        const terms = termBins.map((b) => { const pool = u.bins[b]; return pool[Math.floor(rng() * pool.length)]; });
        acc.fill(0);
        for (const t of terms) { this.bmRow(t, row); for (let d = 0; d < nD; d++) acc[d] += row[d]; }
        const spd = new Float64Array(nD); for (let d = 0; d < nD; d++) spd[d] = acc[d] / n;
        const nc = { s_pd: spd, s_dp: s.mode !== "asymmetric" ? this.sDP(terms) : null, pen: comp.pen, n };
        const sc = Engine.combine(nc, s.mode, s.beta, s.w);
        for (let j = 0; j < nU; j++) S[r * nU + j] = sc[uidx[j]];
      }
      const s1 = new Float64Array(nU), s2 = new Float64Array(nU);
      for (let r = 0; r < R; r++) for (let j = 0; j < nU; j++) { const x = S[r * nU + j]; s1[j] += x; s2[j] += x * x; }
      const mean = new Float64Array(nU), vr = new Float64Array(nU);
      for (let j = 0; j < nU; j++) { mean[j] = s1[j] / R; vr[j] = Math.max(s2[j] / R - mean[j] * mean[j], 0.0); }
      const srt = Float64Array.from(vr).sort(), k = srt.length;
      const v0 = k % 2 ? srt[(k - 1) / 2] : (srt[k / 2 - 1] + srt[k / 2]) / 2;
      const zObs = new Float64Array(nU); let jBest = 0;
      for (let j = 0; j < nU; j++) { zObs[j] = (score[uidx[j]] - mean[j]) / Math.sqrt(vr[j] + v0 + 1e-12); if (zObs[j] > zObs[jBest]) jBest = j; }
      const zMax = zObs[jBest], zNullMax = new Float64Array(R), rawMax = new Float64Array(R);
      for (let r = 0; r < R; r++) {
        let zm = -Infinity, rm = -Infinity;
        for (let j = 0; j < nU; j++) {
          const x = S[r * nU + j];
          const m1 = (s1[j] - x) / (R - 1);
          const v1 = Math.max((s2[j] - x * x) / (R - 1) - m1 * m1, 0.0);
          const z = (x - m1) / Math.sqrt(v1 + v0 + 1e-12);
          if (z > zm) zm = z; if (x > rm) rm = x;
        }
        zNullMax[r] = zm; rawMax[r] = rm;
      }
      let exceed = 0, exceedRaw = 0, obsRaw = -Infinity;
      for (let j = 0; j < nU; j++) if (score[uidx[j]] > obsRaw) obsRaw = score[uidx[j]];
      for (let r = 0; r < R; r++) { if (zNullMax[r] >= zMax) exceed++; if (rawMax[r] >= obsRaw) exceedRaw++; }
      const pValue = (1 + exceed) / (R + 1);
      const zFull = new Float64Array(nD).fill(NaN); for (let j = 0; j < nU; j++) zFull[uidx[j]] = zObs[j];
      let znm = -Infinity; for (const z of zNullMax) if (z > znm) znm = z;
      return { samples: R, alpha: s.alpha, p_value: pValue, abstain: pValue > s.alpha,
        statistic: "max standardized score (max-T, leave-one-out, pooled variance floor)", z_max: zMax, variance_floor: v0,
        z_max_disease: this.diseaseLabel(uidx[jBest]), null_z_max_mean: seqSum(zNullMax) / R, null_z_max_max: znm,
        p_value_raw_max: (1 + exceedRaw) / (R + 1), observed_max_score: obsRaw, null_max_score_mean: seqSum(rawMax) / R, _z: zFull };
    }

    // ----------------------------------------------------------- evidence
    evidence(d, q) {
      const kb = this.kb, prop = kb.prop[d], ann = kb.annTerms[d], freqs = kb.annFreqs[d];
      const rows = q.present_used.map((p) => {
        const mica = this.ancByIcDesc(p).find((a) => bsearch(prop, a));
        let best = -1;
        for (let j = 0; j < ann.length; j++) if (this.isAncestor(mica, ann[j]) && (best < 0 || kb.ic[ann[j]] > kb.ic[ann[best]])) best = j;
        const f = best < 0 || Number.isNaN(freqs[best]) ? null : freqs[best];
        return { term: this.termLabel(p), match: best >= 0 ? this.termLabel(ann[best]) : null, mica: this.termLabel(mica), ic: kb.ic[mica], frequency: f };
      });
      const absentRows = [];
      for (const e of q.absent_used) {
        const desc = this.descendants(e); let best = -1, bf = 0.0;
        for (let j = 0; j < ann.length; j++) if (bsearch(desc, ann[j])) { const fe = Number.isNaN(freqs[j]) ? 0.5 : freqs[j]; if (fe > bf) { best = j; bf = fe; } }
        if (best >= 0) absentRows.push({ term: this.termLabel(e), annotated: this.termLabel(ann[best]), frequency: bf, ic: kb.ic[e] });
      }
      return { disease: this.diseaseLabel(d), present: rows, absent: absentRows };
    }

    // ------------------------------------------------ next-best phenotypes
    nextPhenotypes(q, s, post, order, nOut) {
      const kb = this.kb, top = order.slice(0, s.eig_top_k);
      if (!top.length) return [];
      const piRaw = Float64Array.from(top, (d) => post[d]), Z = seqSum(piRaw), pi = piRaw.map((x) => x / Z);
      const qmaps = [], cand = new Set();
      for (const d of top) {
        const qm = new Map(), ann = kb.annTerms[d], fr = kb.annFreqs[d];
        for (let j = 0; j < ann.length; j++) {
          const fe = Number.isNaN(fr[j]) ? 0.5 : fr[j];
          for (const a of kb.ancestors[ann[j]]) { const cur = qm.has(a) ? qm.get(a) : -1.0; if (fe > cur) qm.set(a, fe); }
          cand.add(ann[j]);
        }
        qmaps.push(qm);
      }
      const blocked = new Set();
      for (const p of q.present) for (const a of kb.ancestors[p]) blocked.add(a);
      for (const e of q.absent) for (const t of this.descendants(e)) blocked.add(t);
      const terms = Array.from(cand).sort((a, b) => a - b).filter((t) => !blocked.has(t) && kb.ic[t] >= s.eig_min_ic);
      if (!terms.length) return [];
      const col = new Map(terms.map((t, j) => [t, j])), K = top.length, C = terms.length;
      const Q = new Float64Array(K * C).fill(s.eps);
      qmaps.forEach((qm, i) => { for (const [t, v] of qm) { const j = col.get(t); if (j !== undefined) Q[i * C + j] = Math.min(Math.max(v, s.eps), s.q_max); } });
      const pYes = new Float64Array(C), cond = new Float64Array(C);
      for (let i = 0; i < K; i++) for (let j = 0; j < C; j++) { const qq = Q[i * C + j]; pYes[j] += pi[i] * qq; cond[j] += pi[i] * h2(qq); }
      const eig = new Float64Array(C); for (let j = 0; j < C; j++) eig[j] = h2(pYes[j]) - cond[j];
      const idx = Array.from({ length: C }, (_, j) => j);
      const key = (j) => Math.floor(eig[j] * 1e9 + 0.5);
      idx.sort((a, b) => (key(b) - key(a)) || (terms[a] - terms[b]));
      return idx.slice(0, nOut).map((j) => {
        const sup = [], against = [];
        for (let i = 0; i < K; i++) { const v = Q[i * C + j]; if (v >= 0.5 && sup.length < 3) sup.push(top[i]); if (v === s.eps && against.length < 3) against.push(top[i]); }
        return Object.assign(this.termLabel(terms[j]), { eig_bits: eig[j], p_present: pYes[j], ic: kb.ic[terms[j]],
          supports: sup.map((d) => this.diseaseLabel(d)), against: against.map((d) => this.diseaseLabel(d)) });
      });
    }

    // ---------------------------------------------------------- hypotheses
    hypotheses(q, s, u, comp, post, order, nOut) {
      const kb = this.kb;
      if (!u.gIds.length || !q.present_used.length) return [];
      const top = order.slice(0, s.hyp_top_diseases), excluded = new Set();
      for (const d of top) for (const g of kb.diseaseGenes[d]) excluded.add(g);
      const nR = comp.bm.length, nC = u.gIds.length, gbm = new Float64Array(nR * nC);
      for (let r = 0; r < nR; r++) {
        const row = comp.bm[r];
        for (let c = 0; c < nC; c++) {
          const lo = u.gOff[c], hi = c + 1 < nC ? u.gOff[c + 1] : u.gDis.length;
          let best = row[u.gDis[lo]]; for (let k = lo + 1; k < hi; k++) if (row[u.gDis[k]] > best) best = row[u.gDis[k]];
          gbm[r * nC + c] = best;
        }
      }
      const acc = new Float64Array(nC), nEv = new Int32Array(nC);
      for (let r = 0; r < nR; r++) for (let c = 0; c < nC; c++) { const v = gbm[r * nC + c]; const hit = v >= s.hyp_min_ic; acc[c] += hit ? v : 0.0; if (hit) nEv[c]++; }
      const score = acc.map((x) => x / comp.n);
      const need = Math.min(s.hyp_min_terms, q.present_used.length);
      const cols = [];
      for (let c = 0; c < nC; c++) if (!excluded.has(u.gIds[c]) && nEv[c] >= need) cols.push(c);
      cols.sort((a, b) => (score[b] - score[a]) || (nEv[b] - nEv[a]) || (u.gIds[a] - u.gIds[b]));
      return cols.slice(0, nOut).map((c, k) => {
        const g = u.gIds[c], udis = Array.from(kb.geneDiseases[g]).filter((d) => u.mask[d]), ev = [];
        q.present_used.forEach((p, r) => {
          if (!(gbm[r * nC + c] >= s.hyp_min_ic)) return;
          let mica = null, via = null;
          for (const a of this.ancByIcDesc(p)) { const hitD = udis.find((d) => bsearch(kb.prop[d], a)); if (hitD !== undefined) { mica = a; via = hitD; break; } }
          ev.push({ term: this.termLabel(p), mica: this.termLabel(mica), ic: kb.ic[mica], via_disease: this.diseaseLabel(via) });
        });
        const known = udis.slice().sort((a, b) => (post[b] - post[a]) || (a - b)).slice(0, 3);
        return { rank: k + 1, symbol: kb.geneSymbols[g], ncbi: kb.geneNcbi[g], score: score[c], n_evidence: nEv[c], evidence: ev,
          known_diseases: known.map((d) => this.diseaseLabel(d)),
          label: "Hypothesis: shares specific phenotypes with this patient but is not linked to any of the " +
            `top ${top.length} ranked diseases. Not an established association; research follow-up only.` };
      });
    }

    resolveDiseases(ids) {
      const found = [], missing = [];
      for (const raw of ids || []) { const d = this.kb.diseaseIndex.get(String(raw).trim()); if (d === undefined) missing.push(String(raw)); else found.push(d); }
      return [Array.from(new Set(found)).sort((a, b) => a - b), missing];
    }

    // ------------------------------------------------------------- analyze
    analyze(present, absent, opts) {
      opts = opts || {};
      const kb = this.kb, s = this.settings(opts), q = this.prepare(present, absent || []);
      const parts = opts.parts || ["rank", "next", "hypotheses"];
      const topK = opts.top_k != null ? opts.top_k : 20, nNext = opts.n_next != null ? opts.n_next : 10;
      const nHyp = opts.n_hyp != null ? opts.n_hyp : 10, evidenceK = opts.evidence_k != null ? opts.evidence_k : 10;
      if (!q.present_used.length) throw new QueryError("At least one valid present HPO term (Phenotypic abnormality subtree) is required.");
      const [excl, missing] = this.resolveDiseases(opts.exclude_diseases);
      for (const m of missing) q.warnings.push(`Excluded disease ${m} is not in the knowledge base.`);
      const u = this.universe(s.universe, excl);
      if (u.uidx.length < 2) throw new QueryError("The disease universe is empty after exclusions.");
      const comp = this.components(q.present_used, q.absent_used, s.mode !== "asymmetric");
      const score = Engine.combine(comp, s.mode, s.beta, s.w);
      const order = this.order(score, u.uidx);
      const post = this.posterior(score, u.uidx, s.T);
      let H = 0; for (const d of u.uidx) { const p = post[d]; H += p > 0 ? p * Math.log2(p) : 0; }
      const entropy = -H;
      const gpost = new Float64Array(kb.nG);
      for (let i = 0; i < u.dgDis.length; i++) gpost[u.dgGene[i]] += post[u.dgDis[i]] / kb.kGenes[u.dgDis[i]];
      const geneCand = Array.from(new Set(u.dgGene)).sort((a, b) => a - b);
      const gkey = (g) => Math.floor(gpost[g] * 1e12 + 0.5);
      const gorder = geneCand.sort((a, b) => (gkey(b) - gkey(a)) || (a - b));
      let withGenes = 0; for (const d of u.disWithGenes) withGenes += post[d];
      const noGene = 1.0 - withGenes;
      const result = {
        engine: "genoarch-engine " + this.version,
        query: { present: q.present.map((p) => this.termLabel(p)), absent: q.absent.map((e) => this.termLabel(e)),
          present_used: q.present_used.map((p) => this.termLabel(p)), absent_used: q.absent_used.map((e) => this.termLabel(e)),
          unresolved: q.unresolved, warnings: q.warnings },
        settings: { mode: s.mode, universe: s.universe, T: s.T, beta: s.beta, w: s.w, alpha: s.alpha, null_samples: s.null_samples,
          fitted_values: s.fitted_values, calibrated: s.calibrated, n_universe: u.uidx.length, excluded_diseases: excl.map((d) => kb.diseaseIds[d]) },
        research_use_only: RESEARCH_USE_ONLY,
      };
      const top = order.slice(0, topK);
      if (parts.includes("rank")) {
        const diseases = top.map((d, r) => Object.assign({ rank: r + 1 }, this.diseaseLabel(d), { score: score[d], posterior: post[d],
          genes: kb.diseaseGenes[d].slice().sort((a, b) => a - b).map((g) => kb.geneSymbols[g]) }));
        const genes = gorder.slice(0, topK).map((g, r) => {
          const linked = Array.from(kb.geneDiseases[g]).filter((d) => u.mask[d]).sort((a, b) => (post[b] - post[a]) || (a - b));
          return { rank: r + 1, symbol: kb.geneSymbols[g], ncbi: kb.geneNcbi[g], posterior: gpost[g],
            diseases: linked.slice(0, 3).map((d) => Object.assign(this.diseaseLabel(d), { posterior: post[d] })), n_diseases: linked.length };
        });
        const p1 = post[top[0]], p2 = top.length > 1 ? post[top[1]] : 0.0;
        const nul = this.nullTest(q, s, u, comp, score);
        const zf = nul._z; delete nul._z;
        diseases.forEach((row, i) => { row.z_null = !zf || Number.isNaN(zf[top[i]]) ? null : zf[top[i]]; });
        result.diseases = diseases;
        result.genes = genes;
        result.uncertainty = { top1_posterior: p1, top1_margin: p1 - p2, entropy_bits: entropy,
          entropy_norm: u.uidx.length > 1 ? entropy / Math.log2(u.uidx.length) : 0.0,
          gene_top1_posterior: gorder.length ? gpost[gorder[0]] : 0.0, no_known_gene_mass: noGene, open_world: nul };
        // F01: "abstained" when the open-world test finds the best match no better than random phenotype sets, else "answered".
        // With the test off (fewer than 20 random patients) it cannot abstain. Only present when the rank part is computed.
        result.status = nul.abstain ? "abstained" : "answered";
        result.evidence = top.slice(0, evidenceK).map((d) => this.evidence(d, q));
      }
      if (parts.includes("next")) result.next_phenotypes = this.nextPhenotypes(q, s, post, order, nNext);
      if (parts.includes("hypotheses")) result.hypotheses = this.hypotheses(q, s, u, comp, post, order, nHyp);
      return result;
    }

    // -------------------------------------------------------------- search
    search(query, limit) {
      limit = limit || 20;
      const kb = this.kb, qs = String(query || "").trim().toLowerCase();
      if (!qs) return [];
      const tok = (x) => x.match(/[a-z0-9]+/g) || [];
      if (!this._search) {
        this._search = kb.names.map((nm, i) => { const name = nm.toLowerCase(), syns = kb.synonyms[i].map((x) => x.toLowerCase());
          return [name, syns, tok(name), syns.map(tok)]; });
      }
      const out = [], seen = new Set();
      const m = qs.match(/^(?:hp[:_]?\s*)?(\d{1,7})$/);
      if (m && (qs.startsWith("hp") || m[1].length === 7)) { const [i] = this.resolve("HP:" + m[1].padStart(7, "0")); if (i !== null) { out.push([-1, 0, 0, i, null]); seen.add(i); } }
      const qtok = tok(qs);
      const allPrefix = (words) => qtok.length > 0 && qtok.every((t) => words.some((w) => w.startsWith(t)));
      this._search.forEach(([name, syns, ntok, stoks], i) => {
        if (seen.has(i)) return;
        let tier = null, syn = null, j;
        if (name === qs) tier = 0;
        else if ((j = syns.indexOf(qs)) >= 0) { tier = 1; syn = kb.synonyms[i][j]; }
        else if (name.startsWith(qs)) tier = 2;
        else if ((j = syns.findIndex((x) => x.startsWith(qs))) >= 0) { tier = 3; syn = kb.synonyms[i][j]; }
        else if (allPrefix(ntok)) tier = 4;
        else if ((j = stoks.findIndex((tk) => allPrefix(tk))) >= 0) { tier = 5; syn = kb.synonyms[i][j]; }
        else if (name.includes(qs)) tier = 6;
        else if ((j = syns.findIndex((x) => x.includes(qs))) >= 0) { tier = 7; syn = kb.synonyms[i][j]; }
        if (tier !== null) out.push([tier, -kb.cnt[i], kb.names[i].length, i, syn]);
      });
      out.sort((a, b) => (a[0] - b[0]) || (a[1] - b[1]) || (a[2] - b[2]) || (a[3] - b[3]));
      return out.slice(0, limit).map(([tier, , , i, syn]) => Object.assign(this.termLabel(i), { synonym: syn, ic: kb.ic[i], n_diseases: kb.cnt[i],
        match: tier < 0 ? "id" : (syn ? "synonym" : "name") }));
    }

    // F11: the terms whose name is exactly `label` (ignoring case and extra spaces) or, when no name matches, whose synonym is. Used to read a pasted
    // list with one term name per line. Several terms can share a synonym; the caller decides what to do then.
    exactTerms(label) {
      const kb = this.kb, norm = (x) => String(x).trim().replace(/\s+/g, " ").toLowerCase(), q = norm(label == null ? "" : label);
      if (!q) return [];
      if (!this._exact) {
        const byName = new Map(), bySyn = new Map();
        const put = (m, key, i) => { key = norm(key); const a = m.get(key); if (!a) m.set(key, [i]); else if (a[a.length - 1] !== i) a.push(i); };
        kb.names.forEach((nm, i) => { put(byName, nm, i); for (const syn of kb.synonyms[i]) put(bySyn, syn, i); });
        this._exact = { byName, bySyn };
      }
      const named = this._exact.byName.get(q);
      if (named) return named.map((i) => ({ i, via: "name" }));
      return (this._exact.bySyn.get(q) || []).map((i) => ({ i, via: "synonym" }));
    }
  }

  async function decodeIndexBytes(bytes) {
    let u8 = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    if (u8[0] === 0x1f && u8[1] === 0x8b) {
      if (typeof DecompressionStream === "undefined") throw new Error("This browser cannot decompress the index (DecompressionStream missing).");
      const ds = new DecompressionStream("gzip");
      const stream = new Blob([u8]).stream().pipeThrough(ds);
      u8 = new Uint8Array(await new Response(stream).arrayBuffer());
    }
    return JSON.parse(new TextDecoder().decode(u8));
  }
  function base64ToBytes(b64) { const bin = atob(b64.replace(/\s+/g, "")); const u8 = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i); return u8; }

  // Shape check for data/calibration.json, run by the page before it builds an Engine (F33). Without a valid file the engine would fall back to
  // DEFAULTS (T 1.0, OMIM sources only, w 0.1), which is not the documented method, so the page refuses to show a ranking instead.
  // Never throws and changes nothing; returns { ok, problems } with one short phrase per problem. The Engine constructor does not call it,
  // so tests and tools may still pass a partial calibration.
  function validateCalibration(doc) {
    const isObj = (x) => x !== null && typeof x === "object" && !Array.isArray(x);
    const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
    const finite = (x) => typeof x === "number" && Number.isFinite(x);
    if (!isObj(doc)) return { ok: false, problems: ["the file does not hold a JSON object"] };
    const problems = [];
    if (doc.format !== "genoarch-calibration") problems.push('"format" is not "genoarch-calibration"');
    if (doc.version !== 1) problems.push('"version" is not 1');
    if (!MODES.includes(doc.default_mode)) problems.push('"default_mode" is not one of ' + MODES.join(", "));
    if (typeof doc.default_universe !== "string" || !has(UNIVERSES, doc.default_universe)) problems.push('"default_universe" is not one of ' + Object.keys(UNIVERSES).join(", "));
    if (doc.params === undefined) problems.push('"params" is missing');
    else if (!isObj(doc.params)) problems.push('"params" is not an object');
    else {
      for (const m of MODES) for (const u of Object.keys(UNIVERSES)) {
        const p = isObj(doc.params[m]) ? doc.params[m][u] : undefined, at = `params.${m}.${u}`;
        if (!isObj(p)) { problems.push(`${at} is missing`); continue; }
        if (!(finite(p.T) && p.T > 0)) problems.push(`${at}.T is not a positive number`);
        if (!(finite(p.beta) && p.beta >= 0)) problems.push(`${at}.beta is not a number of at least 0`);
        if (p.w === undefined ? m === "blended" : !(finite(p.w) && p.w >= 0 && p.w <= 1)) problems.push(`${at}.w is not a number from 0 to 1`);
      }
    }
    if (doc.constants !== undefined) {
      if (!isObj(doc.constants)) problems.push('"constants" is not an object');
      else {
        const c = doc.constants;
        for (const [k, v] of Object.entries(c)) if (has(DEFAULTS, k) && !finite(v)) problems.push(`constants.${k} is not a number`);
        if (finite(c.alpha) && !(c.alpha > 0 && c.alpha < 1)) problems.push("constants.alpha is not between 0 and 1");
        if (finite(c.null_samples) && !(Number.isInteger(c.null_samples) && c.null_samples >= 0 && c.null_samples <= 1000)) problems.push("constants.null_samples is not a whole number from 0 to 1000");
      }
    }
    return { ok: problems.length === 0, problems };
  }

  // F03: a permutation p-value is a fraction of R random patients, so it carries binomial sampling error. These helpers serve the page's display;
  // they do not enter the engine result, so the Python engine has no counterpart. The band is derived from the sample count, never typed in.
  function pValueSamplingError(p, samples) { return Number.isFinite(p) && samples > 0 ? Math.sqrt(p * (1 - p) / samples) : null; }
  // Half-width of the "borderline" band around the cutoff alpha: the sampling error of a p-value that sits at alpha, for R random patients.
  function borderlineHalfWidth(alpha, samples) { return samples > 0 && alpha > 0 && alpha < 1 ? Math.sqrt(alpha * (1 - alpha) / samples) : null; }
  function isBorderline(p, alpha, samples) {
    const half = borderlineHalfWidth(alpha, samples);
    return p != null && half != null && Math.abs(p - alpha) <= half;
  }

  // =====================================================================================================================================
  // Page helpers with no Python counterpart (UX01 group B): reading pasted input, provenance and export.
  // Pure functions: no DOM, no network, no clock and no storage. None of them changes what Engine.analyze returns; the page puts its own
  // keys around the engine result, so the Python and JavaScript engines stay comparable key by key (scripts/parity_check.py).
  // =====================================================================================================================================
  const isObject = (x) => x !== null && typeof x === "object" && !Array.isArray(x);
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many || one + "s"}`;
  const clip = (s, n) => { s = String(s); return s.length > n ? s.slice(0, n - 1) + "…" : s; };
  const withMore = (items, max) => (items.length > max ? items.slice(0, max).join("; ") + `; and ${items.length - max} more` : items.join("; "));

  // F14: how many of the index's diseases a term (or a term below it) is annotated to. kb.cnt counts the diseases annotated to the term or to a
  // descendant, so the share of the root of the phenotype tree is 1 and information content is ln(1 / share).
  // A term above a share is called uninformative: it separates few diseases from the rest. The default share is exp(-eig_min_ic), the share at which
  // the information content falls to eig_min_ic nats; the engine already leaves out terms below that content when it suggests the next phenotype
  // to examine (eig_min_ic is 1.0 in the calibration, so the share is 36.8%). The page lets the user change it. It only warns: no term is blocked.
  function broadThreshold(engine) {
    let min = DEFAULTS.eig_min_ic;
    try { const v = Number(engine.settings({}).eig_min_ic); if (Number.isFinite(v) && v >= 0) min = v; } catch (e) { /* the defaults stand */ }
    return Math.exp(-min);
  }
  function broadInfo(engine, id, threshold) {
    const [i] = engine.resolve(id);
    if (i === null) return null;
    const kb = engine.kb, share = kb.nD > 0 ? kb.cnt[i] / kb.nD : 0;
    return { id: kb.termIds[i], name: kb.names[i], n_diseases: kb.cnt[i], n_index: kb.nD, share, ic: kb.ic[i],
      uninformative: share > (threshold == null ? broadThreshold(engine) : threshold) };
  }
  const pct1 = (x) => `${(x * 100).toFixed(1)}%`;
  // The sentence for one or more terms above the share: shown after a paste and after choosing a suggestion.
  function broadWarning(items, threshold) {
    const n = items.length;
    return `Uninformative ${n === 1 ? "term" : "terms"} (annotated to more than ${pct1(threshold)} of the diseases in the index, so ${n === 1 ? "it separates" : "they separate"} ` +
      `few diseases from the rest): ${withMore(items.map((a) => `${a.name} (${a.id}, ${pct1(a.share)})`), 6)}. ${n === 1 ? "It was" : "They were"} added; choose more specific terms if they fit.`;
  }

  // F10, F11: why an entry was not added. The page and the tests use these words, so they live in one place.
  function skipReason(engine, cid, status) {
    if (status === "not_phenotype") {
      const nm = engine.kb.otherTerms.get(cid);
      return `not a phenotype term${nm ? ` (${nm})` : ""}; only terms under Phenotypic abnormality are used`;
    }
    if (status === "unknown") return "not in this index (an unknown identifier, or a term newer than this HPO release)";
    return "not a valid HPO identifier";
  }

  // A paste plan says what a paste would do without doing it: terms to add (or to switch to another status), terms that were already listed,
  // entries that were skipped with the reason, and the sentence for the status line. The page applies it; tests read it.
  function newPlan(kind) {
    return { intercept: true, kind, message: "", add: [], already: [], changed: [], kept: [], skipped: [], notes: [], counts: { entries: 0, repeated: 0 } };
  }
  function refusePlan(message) { const p = newPlan("error"); p.message = message; return p; }
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

  // Turn the entries collected from one paste into the plan: compare them with the terms already in the list and write the status sentence.
  // A list paste never changes the status of a term already listed. A Phenopacket states each feature as present or excluded, so it does.
  function finishPlan(plan, entries, current, intro, ctx) {
    for (const e of entries.values()) {
      const had = current.get(e.id), term = { id: e.id, name: e.name, status: e.status, input_id: e.input_id || null, matched: e.matched || null };
      if (had === undefined) plan.add.push(Object.assign(term, { existing: false }));
      else if (had === e.status) plan.already.push(e.id);
      else if (plan.kind === "phenopacket") { plan.add.push(Object.assign(term, { existing: true })); plan.changed.push({ id: e.id, name: e.name, from: had, to: e.status }); }
      else plan.kept.push({ id: e.id, name: e.name, status: had });
    }
    for (const a of plan.add) {
      const b = broadInfo(ctx.engine, a.id, ctx.threshold);
      a.share = b.share; a.uninformative = b.uninformative;
    }
    const fresh = plan.add.filter((a) => !a.existing), nAbsent = fresh.filter((a) => a.status === "absent").length;
    const total = current.size + fresh.length, parts = [];
    const show = (a) => `${a.name} (${a.id}${a.input_id ? `, replaces ${a.input_id}` : ""}${a.matched ? `, from the synonym “${clip(a.matched, 40)}”` : ""})`;
    if (intro) parts.push(intro);
    if (fresh.length) {
      parts.push(`Added ${plural(fresh.length, "phenotype")}${plan.kind === "phenopacket" ? ` (${fresh.length - nAbsent} present, ${nAbsent} absent)` : ""}: ` +
        `${withMore(fresh.map(show), 6)}.`);
    } else parts.push("No phenotype was added.");
    if (plan.changed.length) parts.push(`Changed ${plural(plan.changed.length, "phenotype")} already in the list: ${withMore(plan.changed.map((c) => `${c.name} (${c.id}) from ${cap(c.from)} to ${cap(c.to)}`), 6)}.`);
    if (plan.kept.length) parts.push(`Already in the list with another status and left as they are: ${withMore(plan.kept.map((k) => `${k.name} (${k.id}) stays ${cap(k.status)}`), 6)}.`);
    if (plan.already.length) parts.push(`${plural(plan.already.length, "phenotype")} ${plan.already.length === 1 ? "was" : "were"} already in the list.`);
    if (plan.counts.repeated) parts.push(`${plural(plan.counts.repeated, "repeated entry", "repeated entries")} counted once.`);
    if (plan.skipped.length) parts.push(`Skipped ${plural(plan.skipped.length, "entry", "entries")}: ${withMore(plan.skipped.map((s) => `${s.token} (${s.reason})`), 12)}.`);
    parts.push(...plan.notes);
    const broad = plan.add.filter((a) => a.uninformative);
    if (broad.length) parts.push(broadWarning(broad, ctx.threshold));
    parts.push(`The list now has ${plural(total, "phenotype")}.`);
    if (plan.kind === "phenopacket") parts.push("Only the term and the excluded flag of each phenotypic feature were read; everything else in the Phenopacket, including any diagnosis, was ignored.");
    plan.total = total;
    plan.message = parts.join(" ");
    return plan;
  }

  // F10: a GA4GH Phenopacket (version 2, JSON). What is read, taken from core/genoarch_core/phenopackets.py (the repository's reader) and from
  // SF4 in the plan files: phenotypicFeatures[].type.id, phenotypicFeatures[].excluded (true means the feature was looked for and is not there),
  // and metaData.phenopacketSchemaVersion (version 2.x accepted). A feature with excluded true becomes Absent and never Present; a feature
  // whose excluded value is not true or false is skipped, because reading it as present could invert its meaning. A Cohort (members) and a Family
  // (proband) are refused, as the importer of the platform schema does. The diagnosis, variants and subject are never read.
  // UNVERIFIED: the Phenopacket schema text itself was not read; the field names above come from those two sources and from Phenopacket Store files.
  function planPhenopacket(engine, doc, current, ctx) {
    if (Array.isArray(doc.members)) return refusePlan("This is a Phenopacket Cohort, which holds many cases. Paste one Phenopacket (one case) at a time. Nothing was added.");
    if (doc.proband !== undefined) return refusePlan("This is a Phenopacket Family. Paste the proband’s Phenopacket (the object under “proband”) on its own. Nothing was added.");
    const version = isObject(doc.metaData) ? doc.metaData.phenopacketSchemaVersion : undefined;
    if (typeof version === "string" && !/^2(\.|$)/.test(version)) return refusePlan(`This Phenopacket states schema version ${clip(version, 20)}; only version 2 is read. Nothing was added.`);
    if (!Array.isArray(doc.phenotypicFeatures)) {
      return refusePlan("The pasted JSON has no phenotypicFeatures list, so there is nothing to add. Genoarch reads GA4GH Phenopackets (version 2). " +
        "To reopen a result saved from this page, use Load saved results. Nothing was added.");
    }
    const plan = newPlan("phenopacket"), entries = new Map(), notes = new Set();
    doc.phenotypicFeatures.forEach((f, k) => {
      plan.counts.entries++;
      const raw = isObject(f) && isObject(f.type) ? f.type.id : undefined;
      if (typeof raw !== "string" || !raw.trim()) { plan.skipped.push({ token: `feature ${k + 1}`, reason: "the feature has no type.id" }); return; }
      const token = clip(raw.trim(), 40), cid = normalizeHpoId(raw);
      if (cid === null) { plan.skipped.push({ token, reason: /^HPO?[:_]/i.test(raw.trim()) ? "not a valid HPO identifier" : "not an HPO term" }); return; }
      const ex = f.excluded;
      if (ex !== undefined && typeof ex !== "boolean") { plan.skipped.push({ token, reason: "excluded is not true or false, so the feature was not read" }); return; }
      const status = ex === true ? "absent" : "present", [i, st] = engine.resolve(cid);
      if (i === null) { plan.skipped.push({ token, reason: skipReason(engine, cid, st) }); return; }
      const id = engine.kb.termIds[i], prev = entries.get(id);
      if (!prev) { entries.set(id, { id, name: engine.kb.names[i], status, input_id: st === "alt" ? cid : null }); return; }
      plan.counts.repeated++;
      if (prev.status !== status) { prev.status = "absent"; notes.add(`${id} is listed both as present and as excluded; it was added as Absent.`); }
    });
    plan.notes.push(...notes);
    return finishPlan(plan, entries, current, `Read a Phenopacket with ${plural(plan.counts.entries, "phenotypic feature")}.`, ctx);
  }

  // F11: a pasted list. Every entry is read, added or skipped with a reason, and the plan says which: nothing is dropped without a word.
  // What is an entry: on a line that holds HPO identifiers, each identifier; on a line without one, the whole line read as a term name or synonym
  // (exact match only; a line with a comma is tried whole first, then part by part). One free-text phrase with no identifier is not a list: it is
  // left to the search box. Negation is not read: a line that says "no ..." or "absent" is skipped, never added as present.
  const NEGATION = new Set(["no", "not", "non", "without", "absent", "absence", "never", "none", "denies", "denied", "deny", "negative", "lack", "lacks",
    "lacking", "free", "excluded", "ruled", "nil"]);
  const hasNegation = (s) => (String(s).toLowerCase().match(/[a-z]+/g) || []).some((w) => NEGATION.has(w));
  const NEGATION_REASON = "it says the finding is absent, and Genoarch does not read negation in text; add the finding itself and press Absent";

  // One line cut into tokens, each with a kind: hp (a valid-looking HPO identifier, also a bare 7-digit number), bad_hp (starts like one, is not one),
  // other_id (another identifier such as OMIM:154700), number (digits of another length), ignore (the words HP or HPO alone), word.
  function scanLine(line) {
    const s = String(line)
      .replace(/https?:\/\/[^\s,;|"'`<>()[\]{}]+/gi, (u) => { const m = /\bHPO?[:_]\d+/i.exec(u); return m ? ` ${m[0]} ` : ` ${u} `; }) // an address becomes the id in it
      .replace(/\b([A-Za-z][A-Za-z0-9]*)\s*([:_])\s+(?=\d)/g, "$1$2"); // "HP: 0001166" is one token
    return s.split(/[\s,;|"'`()[\]{}<>]+/).map((x) => x.replace(/[.:!?]+$/, "")).filter(Boolean).map((text) => {
      let m;
      if ((m = /^HPO?[:_]?(\d+)$/i.exec(text))) return m[1].length <= 7 ? { text, kind: "hp", id: "HP:" + m[1].padStart(7, "0") } : { text, kind: "bad_hp" };
      if (/^\d{7}$/.test(text)) return { text, kind: "hp", id: "HP:" + text };
      if (/^\d+$/.test(text)) return { text, kind: "number" };
      if (/^HPO?$/i.test(text)) return { text, kind: "ignore" };
      if (/^HPO?[:_]/i.test(text)) return { text, kind: "bad_hp" };
      if ((m = /^([A-Za-z][A-Za-z0-9]*)[:_]\d+$/.exec(text))) return { text, kind: "other_id", prefix: m[1] };
      return { text, kind: "word" };
    });
  }

  function planList(engine, t, current, ctx) {
    const lines = t.split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
    if (!lines.length) return { intercept: false };
    const single = lines.length === 1, plan = newPlan("list"), entries = new Map(), seenSkips = new Set();
    const skip = (token, reason) => {
      plan.counts.entries++;
      const key = String(token).toLowerCase() + "\u0000" + reason;
      if (seenSkips.has(key)) { plan.counts.repeated++; return; }
      seenSkips.add(key);
      plan.skipped.push({ token: clip(token, 40), reason });
    };
    const take = (i, token, input_id, matched) => {
      plan.counts.entries++;
      const id = engine.kb.termIds[i];
      if (entries.has(id)) { plan.counts.repeated++; return; }
      entries.set(id, { id, name: engine.kb.names[i], status: "present", input_id: input_id || null, matched: matched || null });
    };
    const labelEntry = (label) => {
      const hits = engine.exactTerms(label);
      if (hits.length === 1) take(hits[0].i, label, null, hits[0].via === "synonym" ? label : null);
      else if (hits.length > 1) skip(label, `it matches ${hits.length} terms (${withMore(hits.slice(0, 3).map((h) => engine.kb.names[h.i]), 3)}); type it in the box to choose one`);
      else if (hasNegation(label)) skip(label, NEGATION_REASON);
      else skip(label, "no term has exactly this name or synonym");
    };
    for (const line of lines) {
      const toks = scanLine(line);
      // A number of another length is reported as an identifier written without its prefix ("1166") only on a line that has no words; beside words
      // ("5 episodes", "noted at age 3") it is part of the text.
      const hasWord = toks.some((x) => x.kind === "word");
      for (const x of toks) if (x.kind === "number" && hasWord) x.kind = "word";
      const words = toks.filter((x) => x.kind === "word"), idish = toks.filter((x) => x.kind !== "word" && x.kind !== "ignore");
      if (idish.length) {
        const negated = hasNegation(words.map((x) => x.text).join(" "));
        for (const x of idish) {
          if (x.kind === "bad_hp") skip(x.text, "not a valid HPO identifier");
          else if (x.kind === "number") skip(x.text, "a number without the HP: prefix; HPO identifiers look like HP:0001166");
          else if (x.kind === "other_id") skip(x.text, `not an HPO identifier (${x.prefix} names another kind of record)`);
          else if (negated) skip(x.text, NEGATION_REASON);
          else {
            const [i, st] = engine.resolve(x.id);
            if (i === null) skip(x.text, skipReason(engine, x.id, st)); else take(i, x.text, st === "alt" ? x.id : null, null);
          }
        }
        // Words beside identifiers: the label of a single identifier is not an entry; any other text is reported, not dropped.
        const only = idish.length === 1 && idish[0].kind === "hp" ? engine.resolve(idish[0].id)[0] : null;
        const label = words.map((x) => x.text).join(" ").toLowerCase();
        const isLabel = only !== null && label && (engine.kb.names[only].toLowerCase() === label || engine.kb.synonyms[only].some((y) => y.toLowerCase() === label));
        if (words.length && !negated && !isLabel && (single || idish.length >= 2)) {
          const runs = []; let run = [];
          for (const x of toks) { if (x.kind === "word") run.push(x.text); else if (x.kind !== "ignore" && run.length) { runs.push(run.join(" ")); run = []; } }
          if (run.length) runs.push(run.join(" "));
          for (const r of runs) skip(r, "text that is not an HPO identifier");
        }
        continue;
      }
      const label = line.replace(/^\s*(?:[-*•–·]|\(?\d+[.)])\s+/, "").replace(/[.;:,\s]+$/, "").replace(/[ \u00a0]+/g, " "); // tabs stay: they cut a line into names
      if (!/[A-Za-z0-9]/.test(label)) continue; // a line of bullets or dashes is not an entry
      const parts = engine.exactTerms(label).length || !/[,;|\t]/.test(label) ? [label] : label.split(/\s*[,;|\t]\s*/).filter(Boolean);
      // One line with no identifier is typed into the box, where the search shows what matches. It is a list only when it is cut at commas, semicolons
      // or tabs into at least two exact term names.
      if (single && !(parts.length > 1 && parts.filter((x) => engine.exactTerms(x).length).length > 1)) return { intercept: false };
      for (const part of parts) labelEntry(part);
    }
    if (!plan.counts.entries) return { intercept: false };
    if (plan.skipped.some((x) => x.reason.startsWith("no term has exactly"))) plan.notes.push("Type a name in the search box to see the terms it matches.");
    return finishPlan(plan, entries, current, plan.counts.entries > 1 ? `Read ${plural(plan.counts.entries, "entry", "entries")}.` : "", ctx);
  }

  // F08: typed input. readQuery cleans what was typed (quotes, trailing punctuation, an HPO web address, the HPO: prefix) and says what kind of query it is;
  // describeSearch runs the search and puts into one sentence what the box did with the input, so that no input is met with silence.
  function readQuery(engine, raw) {
    let q = String(raw == null ? "" : raw).trim();
    const info = { raw: q, text: q, kind: "name", id: null, status: null, name: null, negated: false, words: 0 };
    if (!q) { info.kind = "empty"; return info; }
    const url = /^https?:\/\/\S+$/i.test(q) ? /\bHPO?[:_]\d+/i.exec(q) : null; // an address such as http://purl.obolibrary.org/obo/HP_0001166
    if (url) q = url[0];
    q = q.replace(/^[\s"'`<([{]+/, "");
    for (let k = 0; k < 6; k++) { // trailing quotes and punctuation, and a closing bracket that has no opening one in the query
      q = q.replace(/[\s.,;:!?"'`]+$/, "");
      const last = q.slice(-1), open = { ")": "(", "]": "[", "}": "{", ">": "<" }[last];
      if (open && q.split(last).length > q.split(open).length) q = q.slice(0, -1); else break;
    }
    const m = /^(?:HPO?\s*[:_]?\s*)(\d+)$/i.exec(q) || (/^\d{7}$/.test(q) ? [q, q] : null);
    if (m) {
      info.kind = "id";
      if (m[1].length > 7) { info.status = "invalid"; info.id = q; info.text = q; return info; }
      info.id = "HP:" + m[1].padStart(7, "0"); info.text = info.id;
      const [i, st] = engine.resolve(info.id);
      info.status = st; info.name = i === null ? engine.kb.otherTerms.get(info.id) || null : engine.kb.names[i];
      info.resolved = i === null ? null : engine.kb.termIds[i];
      return info;
    }
    if (/^\d+$/.test(q)) { info.kind = "number"; info.text = q; return info; }
    info.text = q; info.words = (q.match(/[A-Za-z0-9]+/g) || []).length; info.negated = info.words > 1 && hasNegation(q); // "no" alone is a word being typed
    if (info.negated) info.bare = q.split(/\s+/).filter((w) => !NEGATION.has(w.toLowerCase().replace(/[^a-z]/g, ""))).join(" "); // "no seizures" -> "seizures"
    return info;
  }

  const negationHint = (info) => `This looks like a negated finding, which Genoarch does not read. To record that it is absent, ${info.bare ? `search for “${clip(info.bare, 40)}”, ` : "search for the finding, "}choose the term, then press Absent.`;

  function describeSearch(engine, raw, limit) {
    limit = limit || 12;
    const info = readQuery(engine, raw), shown = clip(info.raw, 40);
    const hits = info.kind === "empty" || info.kind === "number" ? [] : engine.search(info.text, limit);
    let message = "";
    if (info.kind === "number") message = "A number alone is not read as an HPO identifier. Write it as HP: and seven digits, for example HP:0001166, or type part of the term name.";
    else if (info.kind === "id" && info.status === "invalid") message = `“${shown}” is not a valid HPO identifier: HP: is followed by seven digits, for example HP:0001166.`;
    else if (info.kind === "id" && info.status === "not_phenotype") {
      message = `${info.id} is ${info.name || "not a phenotype term"}. It is not a phenotype term, so it cannot be added; only terms under Phenotypic abnormality are used.`;
    } else if (info.kind === "id" && info.status === "unknown") message = `${info.id} is not in this index (an unknown identifier, or a term newer than this HPO release).`;
    else if (info.kind === "id" && info.status === "alt") {
      message = `${info.id} is an obsolete or alternate identifier. It is replaced by ${info.name} (${info.resolved}), shown below; press Enter to add it.`;
    } else if (info.kind === "id") message = `1 suggestion: ${info.name} (${info.id}). Press Enter to add it.`;
    else if (info.kind === "name" && !hits.length) {
      message = `No HPO term matches “${shown}”. Try fewer or different words or a synonym, or an HPO identifier such as HP:0001166. The box takes phenotype terms, not gene or disease names.` +
        (info.negated ? ` ${negationHint(info)}` : "");
    }
    // F12: the first suggestion is pre-selected (so that Enter adds it) only when it is safe to say that it is what was meant: an identifier, one word
    // that is not a negation, or a query that is exactly the name or a synonym of the first suggestion. For "no seizures" or "ectopia le" the user
    // chooses with the arrow keys; Enter on its own adds nothing. The search itself is unchanged: "no seizures" still lists terms such as Nocturnal seizures.
    const q = info.text.toLowerCase().replace(/\s+/g, " "), first = hits[0];
    const exact = !!first && (first.name.toLowerCase() === q || (!!first.synonym && first.synonym.toLowerCase() === q));
    const active = first && (exact || info.kind === "id" || (info.words <= 1 && !info.negated && first.n_diseases > 0)) ? 0 : -1; // not a term no disease is annotated to
    if (info.kind === "name" && hits.length) {
      message = `${plural(hits.length, "suggestion")}${hits.length >= limit ? " shown; type more to narrow them" : ""}. ` +
        (active === 0 ? "The first is selected: press Enter to add it, or use the Up and Down arrow keys to choose another."
          : "None is selected: use the Down arrow key to choose one, then press Enter.") + (info.negated && !exact ? ` ${negationHint(info)}` : "");
    }
    return { info, hits, message, active };
  }

  // F13, F20: reading a list of identifiers that came from a link or a saved file. Each entry is { token, status } with status "present" or "absent"
  // (an entry may carry `bad`, a reason it was already found unusable, and is then skipped with that reason). The result lists the terms to put in the list
  // (current identifiers; the identifier that was entered is kept when it is an alternate one), what was skipped and why, and notes. An identifier
  // that is not an HPO term of this index is skipped and named, never guessed; a term listed as both present and absent is read as absent.
  function resolveEntries(engine, entries) {
    const out = { terms: [], skipped: [], notes: [], counts: { entries: 0, repeated: 0 } }, seen = new Map();
    for (const e of entries) {
      out.counts.entries++;
      if (e.bad) { out.skipped.push({ token: clip(e.token, 40), reason: e.bad }); continue; }
      const m = /^HP[:_](\d{1,7})$/i.exec(String(e.token).trim());
      if (!m) { out.skipped.push({ token: clip(e.token, 40), reason: "not a valid HPO identifier" }); continue; }
      const cid = "HP:" + m[1].padStart(7, "0"), [i, st] = engine.resolve(cid);
      if (i === null) { out.skipped.push({ token: clip(e.token, 40), reason: skipReason(engine, cid, st) }); continue; }
      const id = engine.kb.termIds[i], prev = seen.get(id);
      if (!prev) { seen.set(id, { id, name: engine.kb.names[i], status: e.status, input_id: st === "alt" ? cid : null }); continue; }
      out.counts.repeated++;
      if (prev.status !== e.status) { prev.status = "absent"; out.notes.push(`${id} is listed as present and as absent; it was read as absent.`); }
    }
    out.terms = Array.from(seen.values());
    return out;
  }
  const skippedSentence = (skipped) => (skipped.length ? ` Skipped ${plural(skipped.length, "entry", "entries")}: ${withMore(skipped.map((x) => `${x.token} (${x.reason})`), 12)}.` : "");

  // F13: the permalink. It holds the phenotype list in the part of the address after "#analyze?", as v=1&present=HP:0001166,HP:0001083&absent=HP:0001250,
  // and nothing else (no settings, no results, no notes). The page makes one only when the user asks and never writes it into the address bar by itself.
  // A browser does not send the part after # to a server, so the list stays in this browser until the link is shared.
  const PERMALINK_VERSION = "1", PERMALINK_MAX = 300;
  function permalinkPayload(terms) {
    const ids = (st) => terms.filter((t) => t.status === st).map((t) => t.input_id || t.id);
    const present = ids("present"), absent = ids("absent");
    return `v=${PERMALINK_VERSION}&present=${present.join(",")}` + (absent.length ? `&absent=${absent.join(",")}` : "");
  }
  // Read the part after "?" of a permalink. Strict: a missing or other version, a broken % escape or more than 300 entries is refused with a message
  // (the page decides what it shows instead). The refusal says nothing about what the page shows afterwards, so one text serves a first load and a link
  // pasted into the address bar of a page that is already open.
  function readPermalink(engine, payload) {
    const refuse = (message) => ({ ok: false, message, terms: [], skipped: [], notes: [], counts: { entries: 0, repeated: 0 } });
    let params;
    try {
      params = String(payload == null ? "" : payload).split("&").filter(Boolean).map((kv) => {
        const k = kv.indexOf("=");
        return k < 0 ? [decodeURIComponent(kv), ""] : [decodeURIComponent(kv.slice(0, k)), decodeURIComponent(kv.slice(k + 1))];
      });
    } catch (e) { return refuse("The link was not read: it has a broken % escape."); }
    const get = (key) => params.filter(([k]) => k === key).map(([, v]) => v);
    const version = get("v");
    if (version.length === 0) return refuse(`The link was not read: it has no version number (v=${PERMALINK_VERSION}).`);
    if (version.length > 1) return refuse("The link was not read: it states its version more than once.");
    if (version[0] !== PERMALINK_VERSION) return refuse(`The link was not read: it is of version ${clip(version[0], 12)} and this page reads version ${PERMALINK_VERSION}.`);
    const split = (key) => get(key).join(",").split(",").map((x) => x.trim()).filter(Boolean);
    const present = split("present"), absent = split("absent");
    if (present.length + absent.length > PERMALINK_MAX) return refuse(`The link was not read: it lists ${present.length + absent.length} phenotypes and this page reads at most ${PERMALINK_MAX}.`);
    const out = resolveEntries(engine, present.map((token) => ({ token, status: "present" })).concat(absent.map((token) => ({ token, status: "absent" }))));
    const unread = Array.from(new Set(params.map(([k]) => k).filter((k) => !["v", "present", "absent"].includes(k))));
    out.notes.unshift(...unread.map((k) => `The link has a part this page does not read (${clip(k, 20)}).`));
    out.ok = out.terms.length > 0;
    const nAbsent = out.terms.filter((t) => t.status === "absent").length;
    out.message = out.ok ?
      `Restored ${plural(out.terms.length, "phenotype")} from the link (${out.terms.length - nAbsent} present, ${nAbsent} absent).` +
        (out.counts.repeated ? ` ${plural(out.counts.repeated, "repeated entry", "repeated entries")} counted once.` : "") + skippedSentence(out.skipped) + (out.notes.length ? ` ${out.notes.join(" ")}` : "") :
      `The link was not read: it holds no phenotype this page can use.${skippedSentence(out.skipped)}`;
    return out;
  }

  // What a paste would do. `current` is a Map of the listed terms (canonical id to "present" or "absent"). Returns { intercept: false } when the
  // paste should go into the search box as usual. JSON that cannot be read is reported and never loaded: a Phenopacket whose text is damaged must not
  // fall through to a plain id scan, which would add its excluded features as present.
  function planPaste(engine, text, current, opts) {
    const ctx = { engine, threshold: opts && opts.broadShare != null ? Number(opts.broadShare) : broadThreshold(engine) };
    let t = String(text == null ? "" : text).replace(/^\uFEFF/, "").trim();
    const fence = /^```[A-Za-z]*[ \t]*\r?\n([\s\S]*?)\r?\n?```$/.exec(t); // JSON copied from a chat or a document often comes in a code fence
    if (fence) t = fence[1].trim();
    if (!(t[0] === "{" || /^\[\s*\{/.test(t))) {
      if (/"(?:phenotypicFeatures|excluded)"\s*:/.test(t)) {
        return refusePlan("The pasted text contains Phenopacket fields (phenotypicFeatures or excluded) but is not a JSON object, so it was not read. Paste the whole Phenopacket, from its first { to its last }. Nothing was added.");
      }
      return planList(engine, t, current, ctx);
    }
    let doc;
    try { doc = JSON.parse(t); } catch (e) {
      const at = /position (\d+)/.exec(String((e && e.message) || ""));
      return refusePlan(`The pasted text starts like JSON but could not be read as JSON${at ? ` (a syntax error near character ${at[1]})` : ""}. Nothing was added.`);
    }
    if (Array.isArray(doc)) return refusePlan(`The pasted JSON is a list of ${plural(doc.length, "item")}. Genoarch reads one Phenopacket (one case) at a time; paste the object itself. Nothing was added.`);
    return planPhenopacket(engine, doc, current, ctx);
  }

  // =====================================================================================================================================
  // F15: the provenance block of a result. Every value is read, when the block is made, from the files the page loaded: the metadata of the index
  // (data/index.json.gz, key "meta") and the calibration file (data/calibration.json). A value those files do not hold is the literal string "unknown",
  // never a guess and never a value taken from somewhere else (not the date of a file, not the commit history, not the clock).
  // =====================================================================================================================================
  const UNKNOWN = "unknown";
  // F37: the version of the result file that the page exports, saves and loads. A change that only adds keys keeps the major number; a change that
  // removes or renames a key, or changes what one means, needs a new number and an upgrade path (docs/DATA_CARD.md, Result file). Files carry the format name too.
  const RESULT_FORMAT = "genoarch-result", SCHEMA_VERSION = "1.0", SUPPORTED_SCHEMA_VERSIONS = [SCHEMA_VERSION];
  const known = (v) => (v === undefined || v === null || (typeof v === "string" && v.trim() === "") ? UNKNOWN : v);
  // What a server says about its index (GET health), written in the shape of the index metadata so that one reader serves both.
  function serverMeta(health) {
    if (!isObject(health)) return {};
    return { ontology_version: health.ontology_version, annotation_header: { version: health.annotation_version }, counts: health.counts };
  }
  // src is { engine } for a result this page computed (the engine holds the loaded index and calibration), or { health, engineString } for a result a
  // server computed: the page cannot see the server's files, so only what the server's health reply and its result state is filled in, the rest is "unknown".
  function provenanceBlock(src) {
    const local = !!(src && src.engine), meta = local ? src.engine.kb.meta || {} : serverMeta(src && src.health), cal = local && isObject(src.engine.calibration) ? src.engine.calibration : {};
    const header = isObject(meta.annotation_header) ? meta.annotation_header : {}, counts = isObject(meta.counts) ? meta.counts : {}, fitted = isObject(cal.fitted_on) ? cal.fitted_on : {};
    const engineString = local ? "genoarch-engine " + src.engine.version : known(src && src.engineString);
    const serverVersion = /^genoarch-engine (\S+)$/.exec(String(engineString));
    return {
      tool: "genoarch",
      tool_version: local ? ENGINE_VERSION : serverVersion ? serverVersion[1] : UNKNOWN,
      // The page is a static file with no build stamp (UX01 F36 would add one), so no commit is known at run time.
      tool_commit: UNKNOWN,
      engine: engineString,
      computed_by: local ? "browser" : "server",
      hpo_ontology_release: known(meta.ontology_version),
      hpo_annotation_release: known(header.version),
      // The index metadata written by scripts/build_index.py holds release identifiers, the input files with their hashes and the counts. It holds no
      // build date. tests/js/test_provenance.py fails if a date field ever appears in it, so that this line is revisited and the value is read from it.
      index_build_date: UNKNOWN,
      index_counts: { terms: known(counts.terms), diseases: known(counts.diseases), genes: known(counts.genes), annotations: known(counts.annotations) },
      input_files: isObject(meta.inputs) ? Object.entries(meta.inputs).map(([name, f]) => ({ name, sha256: known(isObject(f) ? f.sha256 : undefined),
        bytes: known(isObject(f) ? f.bytes : undefined), url: known(isObject(f) ? f.url : undefined) })) : UNKNOWN,
      calibration: { created_utc: known(cal.created_utc), version: known(cal.version), variant: known(cal.variant), engine_version: known(cal.engine),
        fitted_on: known(fitted.dataset), fitted_on_cases: known(fitted.n_cases) },
      // F37: reserved for the provenance pins of the stage results this result was computed from (the stage envelope of the platform's schema package lists
      // them in its `provenance`). Step 1 starts from a phenotype list and has no upstream stage, so the list is always empty here.
      upstream: [],
    };
  }

  // =====================================================================================================================================
  // F20: the files the page makes and reads. Pure functions: the page does the Blob, the download and the file input.
  // =====================================================================================================================================
  const SAVED_MAX_BYTES = 5000000, SAVED_MAX_TERMS = 300, SAVED_MAX_EXCLUDED = 200;
  const CSV_COLUMNS = ["table", "rank", "id", "name", "probability", "score", "z_null", "linked", "eig_bits", "p_present", "note"];
  const oneLine = (v) => String(v == null ? "" : v).replace(/\s*[\r\n]+\s*/g, " ");

  // One cell of the CSV file (RFC 4180 quoting). Text that a spreadsheet would read as a formula, that is text starting with =, +, - or @, or with a tab or a
  // carriage return, gets a leading apostrophe. Numbers are written in full and never changed, so a negative number stays a number.
  function csvCell(v) {
    if (v === null || v === undefined) return "";
    if (typeof v === "number") return Number.isFinite(v) ? String(v) : "";
    let t = String(v);
    if (/^[=+\-@\t\r]/.test(t)) t = "'" + t;
    return /[",\r\n]/.test(t) || /^\s|\s$/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
  }
  const joinNames = (xs, f) => (Array.isArray(xs) ? xs.map(f).join("; ") : "");

  // The ranked tables of an exported result as one CSV file (lines end in CRLF, UTF-8, no byte-order mark). The lines that start with "# " come first and say what
  // the file is: the research-use-only sentence, the status, the provenance block and the data notice. The table starts at the line that begins with "table,".
  // Columns: table (query, gene, disease, next_phenotype or hypothesis), rank, id, name, probability, score, z_null, linked, eig_bits, p_present, note.
  function resultToCsv(doc) {
    const prov = isObject(doc.provenance) ? doc.provenance : {}, cal = isObject(prov.calibration) ? prov.calibration : {}, st = isObject(doc.settings) ? doc.settings : {};
    const notice = isObject(doc.data_notice) ? doc.data_notice : {}, lines = [];
    const meta = (k, v) => lines.push(`# ${k}: ${oneLine(v === undefined ? UNKNOWN : v)}`);
    lines.push('# Genoarch results, CSV export. Lines that start with # describe the file; the table starts at the line that begins with "table,".');
    meta("research_use_only", doc.research_use_only);
    meta("format", doc.format); meta("schema_version", doc.schema_version); meta("status", doc.status);
    if (doc.status === "abstained") meta("status_note", "the phenotypes match no disease better than random phenotype sets, so there is no top gene or disease; the rows below are candidates listed for completeness");
    for (const k of ["engine", "tool_version", "tool_commit", "computed_by", "hpo_ontology_release", "hpo_annotation_release", "index_build_date"]) meta(k, prov[k]);
    if (Array.isArray(prov.input_files)) for (const f of prov.input_files) meta("input_file_sha256", `${f.name} ${f.sha256}`); else meta("input_files", prov.input_files);
    meta("calibration_created_utc", cal.created_utc); meta("calibration_variant", cal.variant); meta("calibration_fitted_on", `${oneLine(cal.fitted_on)}, ${oneLine(cal.fitted_on_cases)} cases`);
    meta("settings", `mode ${st.mode}; disease sources ${st.universe}; T ${st.T}; absent weight ${st.beta}; w ${st.w}; random patients ${st.null_samples}`);
    meta("ruled_out_diseases", Array.isArray(st.excluded_diseases) && st.excluded_diseases.length ? st.excluded_diseases.join("; ") : "none");
    meta("data_notice", notice.index); meta("hpo_statement", notice.hpo_statement); meta("hpo_citation", notice.hpo_citation);
    meta("columns", "id is an HPO term (query, next_phenotype), an NCBI Gene id (gene) or a disease id (disease); probability is the model probability, not a diagnosis; " +
      "z_null is the disease score standardised against the random-patient null; linked lists the genes of a disease or the diseases of a gene; eig_bits is the expected information gain in bits; " +
      "p_present is the model probability that the phenotype is present");
    lines.push(CSV_COLUMNS.join(","));
    const row = (o) => lines.push(CSV_COLUMNS.map((c) => csvCell(o[c])).join(","));
    const terms = isObject(doc.input) && Array.isArray(doc.input.terms) ? doc.input.terms : [];
    terms.forEach((t, k) => row({ table: "query", rank: k + 1, id: t.resolved_id, name: t.name,
      note: `${t.role}${t.replaced ? `; entered as ${t.input_id}, an obsolete or alternate identifier` : ""}${t.uninformative ? "; uninformative term" : ""}` }));
    (doc.genes || []).forEach((g) => row({ table: "gene", rank: g.rank, id: g.ncbi, name: g.symbol, probability: g.posterior, linked: joinNames(g.diseases, (d) => d.name),
      note: Array.isArray(g.diseases) && g.n_diseases > g.diseases.length ? `${g.n_diseases} linked diseases, the first ${g.diseases.length} listed` : "" }));
    (doc.diseases || []).forEach((d) => row({ table: "disease", rank: d.rank, id: d.id, name: d.name, probability: d.posterior, score: d.score, z_null: d.z_null, linked: Array.isArray(d.genes) ? d.genes.join("; ") : "" }));
    (doc.next_phenotypes || []).forEach((x, k) => row({ table: "next_phenotype", rank: k + 1, id: x.id, name: x.name, linked: joinNames(x.supports, (y) => y.name), eig_bits: x.eig_bits, p_present: x.p_present }));
    (doc.hypotheses || []).forEach((h, k) => row({ table: "hypothesis", rank: k + 1, name: h.symbol, score: h.score, linked: joinNames(h.known_diseases, (d) => d.name), note: `${h.n_evidence} matching terms` }));
    return lines.join("\r\n") + "\r\n";
  }

  // A file name made of letters, digits and hyphens before the dot: genoarch-results, then the HPO ontology release when the result states one.
  function downloadName(doc, ext) {
    const clean = (x) => String(x).replace(/[^A-Za-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
    const rel = doc && isObject(doc.provenance) && typeof doc.provenance.hpo_ontology_release === "string" ? clean(doc.provenance.hpo_ontology_release).slice(0, 40).replace(/-+$/, "") : "";
    return ["genoarch-results"].concat(rel && rel !== UNKNOWN ? ["hpo", rel] : []).join("-") + "." + (clean(ext).toLowerCase() || "txt");
  }

  // Read a results file saved from this page (Download JSON, or a copy of it). Strict: the text must be JSON, an object with format "genoarch-result" and a
  // schema_version this page lists; anything else is refused with a message and nothing is loaded. What is restored is the phenotype list (with the identifiers as
  // entered), the settings and the ruled-out diseases; the ranking is not taken from the file but computed again with this page's data, so a file made with another
  // HPO release or calibration is never shown as current. The notes say where the file and this page differ.
  function readSavedResult(engine, text) {
    const refuse = (message) => ({ ok: false, message: `${message} Nothing was loaded.`, terms: [], excluded: [], settings: {}, notes: [], skipped: [], saved: null });
    const raw = String(text == null ? "" : text).replace(/^\uFEFF/, "");
    if (raw.length > SAVED_MAX_BYTES) return refuse(`The file is larger than ${SAVED_MAX_BYTES / 1000000} MB, far more than a results file from this page.`);
    let doc;
    try { doc = JSON.parse(raw); } catch (e) { return refuse("The file is not valid JSON."); }
    if (!isObject(doc)) return refuse("The file is JSON but not a results file: it is not an object.");
    if (doc.format === undefined && doc.schema_version === undefined) {
      return refuse("The file has no format and no schema_version. Results copied before these were added cannot be loaded; copy or download them again from this page.");
    }
    const show = (v) => clip(JSON.stringify(v), 30);
    if (doc.format !== RESULT_FORMAT) {
      return refuse(doc.format === undefined ? "The file has no format field, so it is not a results file made by this page." :
        `The file is not a Genoarch results file: its format is ${show(doc.format)}, not "${RESULT_FORMAT}".`);
    }
    if (typeof doc.schema_version !== "string" || !SUPPORTED_SCHEMA_VERSIONS.includes(doc.schema_version)) {
      return refuse(`${doc.schema_version === undefined ? "The file has no schema_version" : `The file has schema_version ${show(doc.schema_version)}`}; this page reads schema_version ${SUPPORTED_SCHEMA_VERSIONS.join(", ")} only.`);
    }
    if (!isObject(doc.input) || !Array.isArray(doc.input.terms)) return refuse("The file has no input.terms list, so it holds no phenotypes to restore.");
    if (doc.input.terms.length > SAVED_MAX_TERMS) return refuse(`The file lists ${doc.input.terms.length} phenotypes; this page reads at most ${SAVED_MAX_TERMS}.`);
    if (isObject(doc.settings) && Array.isArray(doc.settings.excluded_diseases) && doc.settings.excluded_diseases.length > SAVED_MAX_EXCLUDED) {
      return refuse(`The file lists ${doc.settings.excluded_diseases.length} ruled-out diseases; this page reads at most ${SAVED_MAX_EXCLUDED}.`);
    }
    const entries = doc.input.terms.map((t, k) => {
      if (!isObject(t)) return { token: `entry ${k + 1}`, bad: "it is not an object" };
      const token = typeof t.input_id === "string" && t.input_id.trim() ? t.input_id : t.resolved_id;
      if (t.role !== "present" && t.role !== "absent") return { token: typeof token === "string" ? token : `entry ${k + 1}`, bad: "its role is not present or absent" };
      if (typeof token !== "string" || !token.trim()) return { token: `entry ${k + 1}`, bad: "it has no identifier" };
      return { token, status: t.role };
    });
    const out = resolveEntries(engine, entries), notes = out.notes.slice(), settings = {};
    const st = isObject(doc.settings) ? doc.settings : {};
    if (st.mode !== undefined) { if (MODES.includes(st.mode)) settings.mode = st.mode; else notes.push(`The saved similarity (${clip(JSON.stringify(st.mode), 24)}) is not one this page offers, so the page's setting stays.`); }
    if (st.universe !== undefined) { if (typeof st.universe === "string" && Object.prototype.hasOwnProperty.call(UNIVERSES, st.universe)) settings.universe = st.universe; else notes.push(`The saved disease sources (${clip(JSON.stringify(st.universe), 24)}) are not ones this page offers, so the page's setting stays.`); }
    if (st.beta !== undefined) { if (typeof st.beta === "number" && Number.isFinite(st.beta) && st.beta >= 0) settings.beta = st.beta; else notes.push("The saved absent weight is not a number of at least 0, so the page's setting stays."); }
    if (st.null_samples !== undefined) { if (Number.isInteger(st.null_samples) && st.null_samples >= 0 && st.null_samples <= 1000) settings.null_samples = st.null_samples; else notes.push("The saved number of random patients is not a whole number from 0 to 1000, so the page's setting stays."); }
    // The ruled-out diseases: ids this index knows are restored, the others are named.
    const excluded = [];
    if (Array.isArray(st.excluded_diseases)) {
      const ids = st.excluded_diseases.filter((x) => typeof x === "string"), [found, missing] = engine.resolveDiseases(ids);
      for (const d of found) excluded.push(engine.diseaseLabel(d));
      if (missing.length) notes.push(`Ruled-out ${missing.length === 1 ? "disease" : "diseases"} not in this index and left out: ${withMore(missing.map((m) => clip(m, 40)), 6)}.`);
    }
    // Where the file and this page differ: data release, calibration, fitted values. The ranking is computed again either way.
    const now = provenanceBlock({ engine }), pv = isObject(doc.provenance) ? doc.provenance : {}, pc = isObject(pv.calibration) ? pv.calibration : {};
    const differ = [];
    for (const [label, was, is] of [["HPO ontology release", pv.hpo_ontology_release, now.hpo_ontology_release], ["HPO annotation release", pv.hpo_annotation_release, now.hpo_annotation_release],
      ["calibration file", pc.created_utc, now.calibration.created_utc], ["calibration variant", pc.variant, now.calibration.variant], ["engine", pv.engine, now.engine]]) {
      if (was !== is) differ.push(`${label}: the file says ${clip(was === undefined ? UNKNOWN : was, 30)}, this page uses ${clip(is, 30)}`);
    }
    let fitted = null;
    try { fitted = engine.settings({ mode: settings.mode, universe: settings.universe }); } catch (e) { fitted = null; }
    if (fitted && typeof st.T === "number" && Math.abs(st.T - fitted.T) > 1e-9) differ.push(`fitted temperature T: the file says ${st.T}, this page uses ${fitted.T}`);
    if (differ.length) notes.push(`This page's data differs from the file's (${differ.join("; ")}), so the ranking, which is computed again here, can differ from the saved one.`);
    const nAbsent = out.terms.filter((t) => t.status === "absent").length;
    const ok = out.terms.length > 0;
    const message = ok ? `Loaded ${plural(out.terms.length, "phenotype")} (${out.terms.length - nAbsent} present, ${nAbsent} absent), the settings and ${plural(excluded.length, "ruled-out disease")} from the saved file, in place of the current list.` +
      (out.counts.repeated ? ` ${plural(out.counts.repeated, "repeated entry", "repeated entries")} counted once.` : "") + skippedSentence(out.skipped) + (notes.length ? ` ${notes.join(" ")}` : "") + " The ranking was computed again here." :
      `The file holds no phenotype this page can use.${skippedSentence(out.skipped)} Nothing was loaded.`;
    const top = (key, f) => (Array.isArray(doc[key]) ? doc[key].slice(0, 20).filter(isObject).map(f) : []);
    return { ok, message, terms: ok ? out.terms : [], excluded: ok ? excluded : [], settings: ok ? settings : {}, notes, skipped: out.skipped,
      saved: ok ? { status: doc.status, diseases: top("diseases", (d) => [d.id, d.posterior]), genes: top("genes", (g) => [g.symbol, g.posterior]) } : null };
  }

  // Compare the ranking just computed with the one in a saved file: the same diseases in the same order with the same probabilities (to 1e-9), the same status.
  // With the same data and settings the engine is deterministic, so a difference means the data or the settings are not the same.
  function compareRankings(saved, res) {
    if (!saved || !Array.isArray(saved.diseases) || !saved.diseases.length || !res || !Array.isArray(res.diseases)) return { checked: false, same: null, compared: 0, message: "" };
    const n = Math.min(saved.diseases.length, res.diseases.length);
    let why = null;
    for (let k = 0; k < n && why === null; k++) {
      const [id, p] = saved.diseases[k], d = res.diseases[k];
      if (d.id !== id) why = `rank ${k + 1} is ${d.id} now and ${clip(id, 20)} in the file`;
      else if (!(typeof p === "number" && Math.abs(p - d.posterior) <= 1e-9)) why = `the probability of ${id} differs`;
    }
    if (why === null && saved.status !== undefined && saved.status !== res.status) why = `the status is ${res.status} now and ${clip(saved.status, 20)} in the file`;
    return { checked: true, same: why === null, compared: n,
      message: why === null ? `The new ranking matches the saved one (${plural(n, "disease")} compared).` : `The new ranking differs from the saved one: ${why}.` };
  }

  return { Engine, QueryError, ENGINE_VERSION, MODES, UNIVERSES, DEFAULTS, RESEARCH_USE_ONLY, fnv1a32, mulberry32, normalizeHpoId,
    decodeIndexBytes, base64ToBytes, validateCalibration, pValueSamplingError, borderlineHalfWidth, isBorderline, planPaste, readQuery, describeSearch, broadThreshold, broadInfo, broadWarning, permalinkPayload, readPermalink, PERMALINK_MAX, provenanceBlock, UNKNOWN, RESULT_FORMAT, SCHEMA_VERSION, SUPPORTED_SCHEMA_VERSIONS,
    SAVED_MAX_BYTES, SAVED_MAX_TERMS, SAVED_MAX_EXCLUDED, CSV_COLUMNS, csvCell, resultToCsv, downloadName, readSavedResult, compareRankings };
});
