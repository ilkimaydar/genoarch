/* Genoarch first use, explanation and citation (UX01 F04, F05, F06, F16, F19, F21, F22).
 * Optional file: web/js/app.js guards every call to it, so the page still works without it. The pure helpers also run under Node (tests/js/firstuse_check.mjs).
 * The functions that touch the page are called by app.js once the analysis has been drawn. Nothing here reads a clock or a random number, sends a request,
 * or stores anything. Research use only: not a medical device, not for diagnosis. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchFirstUse = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";
  const UNKNOWN = "unknown";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const mono = (s) => `<span class="mono">${esc(s)}</span>`;
  const page = () => (typeof document !== "undefined" ? document : null);
  const byId = (id) => (page() ? page().getElementById(id) : null);
  let ctx = null, started = false;

  // =====================================================================================================================================
  // F05: rows of the Diseases table that need care. The index lists OMIM, Orphanet and DECIPHER entries separately and does not merge entries that
  // name the same condition, so one condition can take probability in two rows (UX01 found Marfan syndrome at rank 2 as ORPHA:558, with no linked
  // gene, and at rank 4 as OMIM:154700). The only evidence of "the same condition" the index holds is the name, so the mark says "same name", never
  // "same disease".
  // =====================================================================================================================================
  // A disease name reduced to lower-case letters and digits, so that "Marfan syndrome" and "MARFAN SYNDROME." compare equal.
  const nameKey = (s) => String(s == null ? "" : s).normalize("NFKD").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  const sourceOf = (id) => String(id).split(":")[0];
  const groupCache = new WeakMap();
  // The diseases of an index by name key (a Map of key to disease positions), made once per index.
  function nameGroups(kb) {
    if (!kb || !Array.isArray(kb.diseaseNames)) return new Map();
    if (groupCache.has(kb)) return groupCache.get(kb);
    const groups = new Map();
    kb.diseaseNames.forEach((n, i) => { const k = nameKey(n); if (!k) return; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(i); });
    groupCache.set(kb, groups);
    return groups;
  }
  // One entry per ranked disease: no_gene (no gene is linked to it in the index) and same_name (the ids of entries of another source that carry the same
  // name). Only sources that take part in the ranking count: with the "OMIM and DECIPHER" setting an Orphanet entry cannot split any probability.
  function diseaseFlags(kb, diseases, universeSources) {
    const groups = nameGroups(kb), inRanking = Array.isArray(universeSources) ? new Set(universeSources) : null;
    return diseases.map((d) => {
      const own = sourceOf(d.id);
      const same = (groups.get(nameKey(d.name)) || []).map((i) => kb.diseaseIds[i]).filter((id) => id !== d.id && sourceOf(id) !== own && (!inRanking || inRanking.has(sourceOf(id))));
      return { id: d.id, no_gene: !(Array.isArray(d.genes) && d.genes.length), same_name: same };
    });
  }
  const MAX_LISTED = 3;
  const idList = (ids) => ids.slice(0, MAX_LISTED).join(", ") + (ids.length > MAX_LISTED ? ` and ${ids.length - MAX_LISTED} more` : "");
  // The summary line "Without a linked gene", in plain words. pctText is the share already formatted by the page (for example "49%").
  const noGeneHtml = (pctText) => `${mono(pctText)} of the disease probability sits on diseases that have no gene linked in this index. That share goes to no gene, so the genes’ ` +
    "probabilities together fall short of 100% by the same amount. Rows of these diseases are marked “no linked gene” in the Diseases table.";
  // The sentence under the Diseases heading that says what the marks on the rows mean; only the marks that are on a row are explained.
  function flagLegend(flags) {
    const parts = [];
    if (flags.some((f) => f.no_gene)) parts.push("A dashed edge and the label “no linked gene” mark a disease with no gene linked in this index; its probability goes to no gene.");
    if (flags.some((f) => f.same_name.length)) parts.push("“Possible duplicate” marks a disease whose name another source also lists: the index does not merge OMIM, Orphanet and DECIPHER entries, so each entry keeps its own probability.");
    return parts.join(" ");
  }
  // Mark the rows of the Diseases table the page has just drawn (visually by a dashed edge and a label, and in text).
  function decorateDiseases(res, kb) {
    const d = page(); if (!d || !res || !Array.isArray(res.diseases)) return [];
    const rows = Array.from(d.querySelectorAll("#disease-list tr[data-select]"));
    const universes = typeof GenoarchEngine !== "undefined" && GenoarchEngine ? GenoarchEngine.UNIVERSES : null, universe = res.settings && res.settings.universe;
    const flags = diseaseFlags(kb, res.diseases.slice(0, rows.length), universes && universe ? universes[universe] : null);
    flags.forEach((f, k) => {
      const tr = rows[k]; if (!tr) return;
      tr.classList.toggle("no-gene", f.no_gene);
      const gene = tr.querySelector("td.mono-list .sans");
      if (gene && f.no_gene) gene.classList.add("flag", "flag-nogene");
      const cell = tr.querySelector("td.name");
      if (cell && f.same_name.length) {
        cell.insertAdjacentHTML("beforeend", `<span class="sub-line flag-line"><span class="flag flag-dup">possible duplicate</span> Same name as ${mono(idList(f.same_name))}, listed separately in the index.</span>`);
      }
    });
    const note = byId("disease-flags-note"), text = flagLegend(flags);
    if (note) { note.textContent = text; note.hidden = !text; }
    return flags;
  }

  // =====================================================================================================================================
  // F05: the page starts with an empty phenotype list and offers the example sets as buttons (see app.js boot). A set the visitor chooses is still a
  // made-up set, so the page says so twice: in the status line under the search box (read aloud) and in a note above the list, which stays while the
  // list is the example and is printed with it (the status line is not).
  // =====================================================================================================================================
  const exampleMessage = (ex) => {
    const n = (ex.present || []).length + (ex.absent || []).length;
    return `Example phenotype set “${ex.label}” loaded: ${n} HPO term${n === 1 ? "" : "s"} chosen for this page, not a patient. Clear all phenotypes removes ${n === 1 ? "it" : "them"}.`;
  };
  const exampleNoteText = (ex) => `Example phenotype set “${ex.label}”: terms chosen for this page, not a patient.`;
  const listSignature = (terms) => JSON.stringify((terms || []).map((t) => [t.id, t.status]));
  let example = null; // { ex, signature }: the example set the list was filled with, and the list as it was then
  const exampleNote = () => byId("example-note");
  // The note stays only while the list is exactly the example: any added, removed or changed term, link, saved file or Clear ends it.
  function syncExampleNote() {
    const el = exampleNote(); if (!el) return;
    const same = !!(example && ctx && ctx.state && listSignature(ctx.state.terms) === example.signature);
    if (!same) example = null;
    el.hidden = !same;
    el.textContent = same ? exampleNoteText(example.ex) : "";
  }
  let watcher = null;
  // UX03-12: while the phenotype list is exactly an example set, a saved or copied result says so (input.source in the JSON file, one comment line in the CSV file).
  // null for a list the visitor entered or changed, and for a list loaded from a link or a file.
  function exampleSource() {
    if (!(example && ctx && ctx.state && listSignature(ctx.state.terms) === example.signature)) return null;
    return { kind: "built-in example set", key: example.ex.key, label: example.ex.label, note: "terms chosen for this page, not a patient" };
  }
  function exampleLoaded(ex) {
    const d = page(); if (!d || !ex || !ctx || !ctx.state) return;
    example = { ex, signature: listSignature(ctx.state.terms) };
    const el = byId("input-status"); if (el) el.textContent = exampleMessage(ex);
    syncExampleNote();
    const list = byId("term-list");
    if (!watcher && list && typeof MutationObserver === "function") { watcher = new MutationObserver(syncExampleNote); watcher.observe(list, { childList: true, subtree: true, attributes: true, attributeFilter: ["aria-pressed"] }); }
  }

  // =====================================================================================================================================
  // F04: "How to read this", four sentences under the summary of a result. Every figure in them is read when the page draws a result: the evaluation figures
  // from the method card the page has loaded (written by scripts/build_static.py from the evaluation summary, docs/evaluation/summary.json, which a test
  // compares with it), the figures with the case's own paper withheld from the page's strict-figure table (ctx.strict, tested against docs/EVALUATION.md), and the
  // rest from the result on the screen. A figure that is missing is written as the literal string "unknown", never as a stand-in number.
  // =====================================================================================================================================
  const finite = (v) => typeof v === "number" && Number.isFinite(v);
  const fixed = (v, d) => (finite(v) ? v.toFixed(d) : UNKNOWN);
  const count = (v) => (finite(v) ? Math.round(v).toLocaleString("en-US") : UNKNOWN);
  const whole = (v) => (finite(v) ? `${Math.round(v * 100)}%` : UNKNOWN);
  // A figure with its interval is written as a value, a space and the interval in brackets: the leading number is the point value.
  const lead = (s) => { const t = String(s == null ? "" : s).trim().split(/\s+/)[0]; return t !== "" && Number.isFinite(Number(t)) ? t : UNKNOWN; };
  function howToSentences(inp) {
    const ev = (inp && inp.evaluation) || {}, dc = ev.default_config || {}, st = (inp && inp.strict) || {}, res = (inp && inp.result) || {};
    const u = res.uncertainty || {}, s = res.settings || {};
    return [
      `A percentage is a model confidence, not a diagnosis: over ${count(finite(dc.n_cases) ? dc.n_cases : ev.n_cases)} solved test cases its expected calibration error ` +
        `(the average gap between a confidence and how often it was right) was ${fixed(dc.ece_15, 3)} for the top disease and ${fixed(dc.gene_ece_15, 3)} for the top gene ` +
        `with the case’s own paper in the index, and ${lead(st.ece_15)} for the top disease with that paper withheld.`,
      `The top disease was right in ${fixed(dc.disease_top1, 3)} of those cases and the top gene in ${fixed(dc.gene_top1, 3)}, but in only ${lead(st.disease_top1)} and ` +
        `${lead(st.gene_top1)} with the case’s own paper withheld, so expect lower accuracy for a patient whose disease is not yet published and for undiagnosed patients, and read a displayed percentage for such a patient as too high (mean top-1 confidence ${lead(st.mean_confidence)} against a disease accuracy of ${lead(st.disease_top1)}).`,
      `The gene value is a probability derived from disease posteriors, not a separate gene model: each disease’s probability is shared equally over its linked genes ` +
        `and a gene adds up its shares, so the ${whole(u.no_known_gene_mass)} of this result that sits on diseases with no linked gene goes to no gene.`,
      `Entropy measures how spread out the disease probabilities are and the top-1 margin is the gap between the first and second disease, so low entropy with a large ` +
        `margin means one disease stands out, while T sets how sharply scores become probabilities and the absent weight sets how much a phenotype marked Absent lowers ` +
        `a disease that lists it (this result: T ${fixed(s.T, 3)}, absent weight ${fixed(s.beta, 2)}).`,
    ];
  }
  function renderHowToRead(state) {
    const ul = byId("howto-list"); if (!ul) return;
    const sentences = howToSentences({ evaluation: (state.method || {}).evaluation, strict: ctx && ctx.strict, result: state.result });
    ul.innerHTML = sentences.map((t, k) => `<li>${k === 0 ? `${esc(t.slice(0, -1))} (<a href="#method">Method</a>).` : esc(t)}</li>`).join("");
  }

  // The Method page: the gene calibration error row, a note on the gene reliability plot, and a note that says which table is without a strict column.
  // app.js calls afterMethod once, after it has written the page into `box`.
  function afterMethod(box, state) {
    const d = page(); if (!d || !box) return;
    const ev = (state && state.method && state.method.evaluation) || {}, dc = ev.default_config || {}, st = (ctx && ctx.strict) || {};
    const el = (tag, id, cls, html) => { const e = d.createElement(tag); if (id) e.id = id; if (cls) e.className = cls; e.innerHTML = html; return e; };
    const eceRow = Array.from(box.querySelectorAll("table.metrics tbody tr")).find((r) => /^Disease expected calibration error, 15 bins/.test((r.cells[0] || {}).textContent || ""));
    if (eceRow && !byId("gene-ece-row")) {
      eceRow.parentNode.insertBefore(el("tr", "gene-ece-row", "", `<td>Gene expected calibration error, 15 bins</td><td class="num">${esc(fixed(dc.gene_ece_15, 3))}</td>` +
        `<td class="num">${esc(st.gene_ece_15 == null ? "not measured" : st.gene_ece_15)}</td>`), eceRow.nextSibling);
    }
    if (!byId("gene-reliability-note")) {
      const note = el("p", "gene-reliability-note", "note", "A reliability plot of the gene probability is not shown. The evaluation records in this repository hold the gene expected calibration " +
        "error (row above) but no binned gene data, and the per-case results behind them are not committed (<code>docs/evaluation/README.md</code>), so the plot is open work.");
      const fig = box.querySelector("figure.reliability"), all = Array.from(box.querySelectorAll("h3")).find((h) => /^All configurations/.test(h.textContent));
      if (fig) fig.parentNode.insertBefore(note, fig.nextSibling); else if (all) all.parentNode.insertBefore(note, all);
    }
    renderReferences(box);
    const dataHead = Array.from(box.querySelectorAll("h2")).find((h) => h.textContent === "Data");
    if (dataHead && !byId("release-note")) {
      const anchor = dataHead.nextElementSibling || dataHead;
      anchor.parentNode.insertBefore(el("p", "release-note", "note", `${esc(knowledgeSentence(state && state.engine && state.engine.kb ? state.engine.kb.meta : {}))}. ` +
        "This page holds one data release at a time, and switching between releases is not supported in this version; " +
        "the read-only record of the release is <code>web/data/data_manifest.json</code> in the repository."), anchor.nextSibling);
    }
    const all = Array.from(box.querySelectorAll("h3")).find((h) => /^All configurations/.test(h.textContent));
    if (all && !byId("all-config-note")) {
      const table = all.nextElementSibling; // the table-scroll box that follows the heading
      const note = el("p", "all-config-note", "note", "Every figure in this table was measured with the case’s own paper in the index. With that paper withheld, the default configuration " +
        `(blended mode, all disease sources) gives gene top-1 ${esc(lead(st.gene_top1))} and disease top-1 ${esc(lead(st.disease_top1))} (table above); the strict figures for the other ` +
        'configurations are in <a href="https://github.com/ilkimaydar/genoarch/blob/main/docs/MODEL_CARD.md">docs/MODEL_CARD.md</a> and are not shown on this page.');
      if (table) table.parentNode.insertBefore(note, table.nextSibling);
    }
  }

  // =====================================================================================================================================
  // F22: the page looks for the optional API (a request for "health") only when the host asks for it with <meta name="genoarch-server" content="detect"> in the
  // page. The shipped page has no such tag, so a static host sees no request for a file that does not exist. A page opened from disk or built with its index
  // inside (the single file) never looks.
  // =====================================================================================================================================
  function serverDetectionOn(doc, loc) {
    if (!doc || !loc) return false;
    const tag = doc.querySelector ? doc.querySelector('meta[name="genoarch-server"]') : null;
    return !!tag && String(tag.getAttribute("content") || "").trim().toLowerCase() === "detect" && loc.protocol !== "file:" && !doc.getElementById("ga-index");
  }

  // =====================================================================================================================================
  // F06: "Getting started" (shown while no result is on the page, with a worked example whose output the page computes from its own index) and "Cite this".
  // The tool version is the engine's own constant (the index metadata holds no tool version); the HPO releases are read from the index metadata.
  // =====================================================================================================================================
  const pctText = (p) => (p == null || !Number.isFinite(p) ? UNKNOWN : p < 0.001 ? "<0.1%" : p < 0.1 ? (p * 100).toFixed(1) + "%" : Math.round(p * 100) + "%");
  const REPO_URL = "https://github.com/ilkimaydar/genoarch";
  // What the example set gives on the page's own index (open-world test off: it does not change the top gene or the top disease).
  // UX03-02: when the analysis runs in the background worker, state.engine is the light engine that holds the search tables only and its analyze() throws,
  // so the example goes through state.backend.analyze, which the worker and the main-thread page both have. It returns a promise.
  async function workedExample(state, ex) {
    if (!state || !state.engine || !ex) return null;
    const ids = ex.present.filter((id) => state.engine.resolve(id)[0] !== null);
    if (!ids.length) return null;
    const be = state.backend;
    const r = be && typeof be.analyze === "function" ? await be.analyze(ids, [], { null_samples: 0, top_k: 5 }) : state.engine.analyze(ids, [], { null_samples: 0, top_k: 5 });
    const g = r.genes[0], d = r.diseases[0];
    return { label: ex.label, n: ids.length, gene: g ? g.symbol : null, gene_p: g ? g.posterior : null, disease: d ? d.name : null, disease_id: d ? d.id : null,
      disease_p: d ? d.posterior : null, no_gene: r.uncertainty.no_known_gene_mass };
  }
  // The worker takes one request at a time and a newer request replaces one that is waiting (the older one is rejected with .superseded), so a request
  // that lost its slot is asked again a little later instead of being reported as a failure.
  async function computeExample(state, ex) {
    for (let attempt = 0; ; attempt++) {
      try { return await workedExample(state, ex); }
      catch (e) { if (!(e && e.superseded) || attempt >= 6) throw e; await new Promise((resolve) => setTimeout(resolve, 400)); }
    }
  }
  const workedExampleText = (w) => (w ? `Choose the example set “${w.label}” (${w.n} HPO terms chosen for this page, not a patient). On this index the top gene is ${w.gene} at ${pctText(w.gene_p)}, ` +
    `the top disease is ${w.disease} (${w.disease_id}) at ${pctText(w.disease_p)}, and ${pctText(w.no_gene)} of the disease probability sits on diseases with no linked gene.` :
    "The example set is not available in this index.");
  function renderGettingStarted() {
    const box = byId("getting-started"), results = byId("results"); if (!box || !results) return;
    const sync = () => { box.hidden = !results.hidden; };
    if (!box.dataset.ready) {
      const ex = ((ctx && ctx.examples) || [])[0], line = byId("gs-example");
      if (line && ex) {
        const paint = (text) => { line.innerHTML = `${esc(text)} <button type="button" class="text-button sm" data-example="${esc(ex.key)}">Choose “${esc(ex.label)}”</button>`; };
        paint("The worked example is being computed on this index.");
        computeExample(ctx.state, ex).then((w) => paint(workedExampleText(w)), () => paint("The worked example could not be computed here."));
      }
      if (typeof MutationObserver === "function") new MutationObserver(sync).observe(results, { attributes: true, attributeFilter: ["hidden"] });
      box.dataset.ready = "1";
    }
    sync();
  }
  // The tool and the data, each with the facts the page holds. "No archived release yet" is said in words; no identifier is made up.
  function citeLines(c) {
    const meta = (c && c.meta) || {}, ann = (meta.annotation_header || {}).version;
    return [
      `Software: Genoarch ${c && c.version ? c.version : UNKNOWN}, research use only, source code and issue tracker at ${REPO_URL} (MIT licence). No archived release with a DOI exists yet, so cite the version and this address; CITATION.cff in the repository holds the same facts.`,
      `Data: the index in this page is derived from the Human Phenotype Ontology, ontology release ${meta.ontology_version || UNKNOWN}, annotation release ${ann || UNKNOWN} (read from the index).`,
      `Human Phenotype Ontology paper: ${(c && c.citation) || UNKNOWN}`,
    ];
  }
  function renderCite(c) {
    const ul = byId("cite-list"); if (!ul) return;
    const lines = citeLines(c);
    ul.innerHTML = lines.map((t) => `<li>${esc(t)}</li>`).join("");
  }

  // =====================================================================================================================================
  // F16: "Knowledge as of <date>". The date is the later of the two HPO release dates the index metadata holds (ontology release, annotation release); a result a
  // server computed uses the server's own reply. "unknown" when no date can be read. The page holds one data release at a time: the manifest (data_manifest.json)
  // describes it and does not switch between releases.
  // =====================================================================================================================================
  const isoDate = (v) => { const m = /^(\d{4}-\d{2}-\d{2})(?!\d)/.exec(String(v == null ? "" : v)); return m ? m[1] : null; };
  function knowledgeAsOf(meta) {
    const m = meta || {};
    const dates = [m.ontology_version, (m.annotation_header || {}).version].map(isoDate).filter(Boolean).sort();
    return dates.length ? dates[dates.length - 1] : UNKNOWN;
  }
  const knowledgeSentence = (meta) => `Knowledge as of ${knowledgeAsOf(meta)}`;
  function metaOf(state) { // the metadata of the data the result on the screen was computed on
    if (state && state.useServer && state.serverHealth) return { ontology_version: state.serverHealth.ontology_version, annotation_header: { version: state.serverHealth.annotation_version } };
    return state && state.engine && state.engine.kb && state.engine.kb.meta ? state.engine.kb.meta : {};
  }
  const knowledgeSentenceFor = (state) => knowledgeSentence(metaOf(state));
  const knowledgeLine = (meta) => `${knowledgeSentence(meta)}: HPO ontology release ${(meta || {}).ontology_version || UNKNOWN}, annotation release ${((meta || {}).annotation_header || {}).version || UNKNOWN}.`;
  function renderKnowledge(state) {
    const el = byId("knowledge-line"); if (el) el.textContent = knowledgeLine(metaOf(state));
  }
  // The CSV export gets one more line of its description, before the line that describes the columns.
  function csvWithKnowledge(csv, state) {
    const lines = String(csv).split("\r\n"), at = lines.findIndex((l) => l.startsWith("# columns:"));
    if (at < 0) return csv;
    lines.splice(at, 0, `# knowledge_as_of: ${knowledgeAsOf(metaOf(state))}`);
    const src = exampleSource();
    if (src) lines.splice(at + 1, 0, `# input_source: ${src.kind} “${src.label}” (key ${src.key}), ${src.note}`);
    return lines.join("\r\n");
  }
  // The manifest: a read-only record of the one data release this build holds, made from the provenance block (which reads the index and calibration metadata).
  function buildManifest(prov) {
    const p = prov || {}, cal = p.calibration || {};
    const pick = (f) => ({ name: f.name, sha256: f.sha256, bytes: f.bytes, url: f.url });
    return {
      format: "genoarch-data-manifest", schema_version: "1.0", read_only: true,
      description: "The data release this build holds, read from the metadata of data/index.json.gz and data/calibration.json. It is a record, not a switch: this version holds one release.",
      releases: [{
        knowledge_as_of: knowledgeAsOf({ ontology_version: p.hpo_ontology_release, annotation_header: { version: p.hpo_annotation_release } }),
        hpo_ontology_release: p.hpo_ontology_release == null ? UNKNOWN : p.hpo_ontology_release,
        hpo_annotation_release: p.hpo_annotation_release == null ? UNKNOWN : p.hpo_annotation_release,
        index_file: "data/index.json.gz", index_build_date: p.index_build_date == null ? UNKNOWN : p.index_build_date, index_counts: p.index_counts || UNKNOWN,
        sources: Array.isArray(p.input_files) ? p.input_files.map(pick) : UNKNOWN,
        calibration: { file: "data/calibration.json", created_utc: cal.created_utc, variant: cal.variant, fitted_on: cal.fitted_on, fitted_on_cases: cal.fitted_on_cases },
      }],
    };
  }

  // =====================================================================================================================================
  // F19: references for the methods the Method page names (information content, best-match similarity). Each entry was copied from a row of the project's verified
  // reference library (matched to Crossref by DOI and title, found in Europe PMC, retraction status clear); tests/fixtures/references_verification.json holds those rows and
  // a test compares this list with it. A reference that could not be verified is not listed.
  // =====================================================================================================================================
  const REFERENCES = [
    { id: "UDL-T01-G04", authors: "Köhler S, Schulz MH, Krawitz P, Bauer S, Dölken S, Ott CE, Mundlos C, Horn D, Mundlos S, Robinson PN", year: "2009",
      title: "Clinical diagnostics in human genetics with semantic similarity searches in ontologies", venue: "Am J Hum Genet", doi: "10.1016/j.ajhg.2009.09.003", pmid: "19800049" },
    { id: "UDL-T01-G37", authors: "Pesquita C, Faria D, Falcão AO, Lord P, Couto FM", year: "2009",
      title: "Semantic similarity in biomedical ontologies", venue: "PLoS Comput Biol", doi: "10.1371/journal.pcbi.1000443", pmid: "19649320" },
  ];
  const referenceHtml = (r) => `<li>${esc(r.authors)} (${esc(r.year)}). ${esc(r.title)}. <i>${esc(r.venue)}</i>. doi:<a href="https://doi.org/${encodeURI(r.doi)}">${esc(r.doi)}</a> (PubMed ${esc(r.pmid)}).</li>`;
  function renderReferences(box) {
    const lim = Array.from(box.querySelectorAll("h2")).find((h) => h.textContent === "Limitations");
    if (!lim || byId("references")) return;
    const sec = page().createElement("section"); sec.id = "references"; sec.setAttribute("aria-labelledby", "references-title");
    sec.innerHTML = '<h2 id="references-title">References</h2><p class="note">Background for the information content and the best-match similarity named in the definitions above. ' +
      "A reference here does not say that this page reproduces the paper. Each was checked against Crossref and Europe PMC in the project’s reference library.</p>" +
      `<ol class="refs">${REFERENCES.map(referenceHtml).join("")}</ol>`;
    lim.parentNode.insertBefore(sec, lim);
  }

  // app.js calls start once, when the index is loaded and before the first (empty) analysis. c: { state, examples, strict, notice }.
  function start(c) {
    ctx = c;
    started = true;
    try {
      const st = c && c.state, eng = st && st.engine;
      renderCite({ version: eng ? eng.version : null, meta: eng ? eng.kb.meta : null, citation: c && c.notice ? c.notice.citation : null });
      renderGettingStarted();
    } catch (e) { /* the help is an aid: a failure here must not stop the page */ }
  }

  // app.js calls afterResults at the end of renderResults, after the tables are in the page.
  function afterResults(c) {
    const state = (c && c.state) || (ctx && ctx.state);
    if (!state || !state.result || !state.engine) return;
    try { decorateDiseases(state.result, state.useServer ? null : state.engine.kb); } // a server may hold another index, so names are compared only with this page's own
    catch (e) { /* the marks are an aid: a failure here must never take the ranking off the screen */ }
    try { renderHowToRead(state); } catch (e) { /* likewise */ }
    try { renderKnowledge(state); } catch (e) { /* likewise */ }
  }

  return { UNKNOWN, nameKey, nameGroups, diseaseFlags, idList, noGeneHtml, flagLegend, exampleMessage, exampleNoteText, exampleLoaded, exampleSource, decorateDiseases,
    howToSentences, afterMethod, serverDetectionOn, workedExample, workedExampleText, citeLines, knowledgeAsOf, knowledgeSentence, knowledgeSentenceFor, knowledgeLine,
    csvWithKnowledge, buildManifest, REFERENCES, start, afterResults };
});
