/* Genoarch case intake page: DOM wiring only. Validation, the identifier check, the completeness rules and the case file format live in
 * intake_rules.js (pure functions, tested under Node). The only network request is a same-origin fetch of data/index.json.gz, the file the
 * analysis page uses. Nothing is stored unless the person presses "Save in this browser tab" (sessionStorage). A case file is made with a
 * Blob and a download link. There is no <form> element, so no browser submit, and nothing here fills in, restores or scripts an attestation. */
(function () {
  "use strict";
  const GI = window.GenoarchIntake;
  const GE = window.GenoarchEngine;
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.prototype.slice.call((root || document).querySelectorAll(sel));
  const byId = (id) => document.getElementById(id);
  const nf = (x) => Number(x).toLocaleString("en-US");
  const fid = (key) => GI.fieldId(key);
  const STORE_KEY = "genoarch.intake.case";
  const ATTEST_TEXT = "This needs your attestation in this session."; // SI1-M110
  const NO_EGRESS = "Nothing was sent off your device."; // SI1-M017

  function el(tag, attrs) {
    const node = document.createElement(tag);
    const a = attrs || {};
    for (const k of Object.keys(a)) {
      const v = a[k];
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else node.setAttribute(k, v === true ? "" : String(v));
    }
    for (let i = 2; i < arguments.length; i++) {
      const kids = Array.isArray(arguments[i]) ? arguments[i] : [arguments[i]];
      for (const kid of kids) {
        if (kid === null || kid === undefined || kid === false) continue;
        node.append(typeof kid === "object" ? kid : document.createTextNode(String(kid)));
      }
    }
    return node;
  }

  if (!GI || !GE) {
    const m = byId("data-line");
    if (m) m.textContent = "The page scripts did not load, so the form is not available. Reload the page.";
    return;
  }

  // ------------------------------------------------------------------ state
  const S = {
    state: null, engine: null, geneMap: null, meta: null, index: "loading",
    touched: new Set(), attempted: false, revealAll: false, local: {}, issues: { errors: [], warnings: [], issues: [] },
    attest: [false, false, false], summaryOpen: false, triageTimer: null, announceTimer: null, lastAnnounced: "", presentOpen: false, confirmYes: null, interacted: false,
  };
  const clockYear = () => { const y = new Date().getFullYear(); return y >= GI.YEARS.intake_min && y <= GI.YEARS.max ? y : null; };
  const rand = () => { const a = new Uint32Array(1); window.crypto.getRandomValues(a); return a[0] / 4294967296; };

  // Where each static control keeps its value in the form state: [path, kind]. Kinds: text, year, null (empty means null), status.
  const BIND = {
    case_ref: ["case_ref", "text"], f1_gate: ["f1_gate", "text"], intake_year: ["intake_year", "year"], sex: ["sex", "text"], inheritance: ["inheritance", "text"],
    onset_hpo: ["onset_hpo", "null"], pheno_source: ["phenotyping.source", "text"], review_year: ["phenotyping.last_review_year", "year"], assembly: ["assembly", "null"],
    prior_tests_status: ["prior_tests_status", "status"], prior_variants_status: ["prior_variants_status", "status"],
    parents_available: ["family.parents_available", "text"], affected_relatives: ["family.affected_relatives", "text"],
    parental_consanguinity: ["family.parental_consanguinity", "text"], pedigree: ["family.pedigree", "text"],
    proband_dna: ["samples.proband_dna", "text"], proband_rna_or_tissue: ["samples.proband_rna_or_tissue", "text"], parent_dna: ["samples.parent_dna", "text"],
    affected_relative_dna: ["samples.affected_relative_dna", "text"], resampling_possible: ["samples.resampling_possible", "text"], ancestry_status: ["ancestry_status", "text"],
  };
  const getPath = (obj, path) => path.split(".").reduce((o, k) => o[k], obj);
  function setPath(obj, path, value) { const parts = path.split("."); const last = parts.pop(); parts.reduce((o, k) => o[k], obj)[last] = value; }
  const parseYear = (text) => { const t = String(text).trim(); return t === "" ? null : /^\d{1,4}$/.test(t) ? Number(t) : NaN; };
  const yearText = (v) => (v === null || v === undefined || Number.isNaN(v) ? "" : String(v));

  const KEY_LABELS = {
    case_ref: "Case reference", f1_gate: "Data-use record status", intake_year: "Intake year", present: "Present phenotypes", absent: "Absent phenotypes",
    onset_hpo: "Age of onset", variants: "Variants of this case", review_year: "Year of the last phenotype review", tests: "Earlier tests",
    prior_variants: "Reported variants", attest: "Statements to confirm", prior_tests_status: "Earlier tests", prior_variants_status: "Reported variants",
  };
  function labelForKey(key) {
    if (KEY_LABELS[key]) return KEY_LABELS[key];
    let m = /^t:(T\d{2}):(\w+)$/.exec(key);
    if (m) return "Test " + m[1] + ", " + (GI.FIELD_LABELS[m[2]] || m[2]);
    m = /^pv:(V\d{2}):(\w+)$/.exec(key);
    if (m) return "Reported variant " + m[1] + ", " + (GI.FIELD_LABELS[m[2]] || m[2]);
    return GI.FIELD_LABELS[key] || key;
  }
  const ALIAS = { tests: "prior_tests_status", prior_variants: "prior_variants_status" };
  const targetId = (key) => fid(ALIAS[key] || key);
  const ALWAYS_SHOWN = new Set(["present", "absent", "variants", "tests", "prior_variants"]); // errors that come from list content, not from typing

  // ------------------------------------------------------------------ announcements and small messages
  function say(text) {
    const s = byId("status");
    s.textContent = "";
    window.setTimeout(() => { s.textContent = text; }, 30);
  }
  function showMsg(id, text, tone) {
    const p = byId(id);
    if (!p) return;
    p.textContent = text || "";
    p.classList.toggle("is-error", tone === "error");
    p.hidden = !text;
  }

  // ------------------------------------------------------------------ the HPO index
  function resolveTerm(id) {
    const kb = S.engine.kb;
    const r = S.engine.resolve(id);
    const i = r[0], status = r[1];
    if (i !== null && (status === "ok" || status === "alt")) return { status, id: kb.termIds[i], name: kb.names[i] };
    const tid = GE.normalizeHpoId(id);
    return { status, id: null, name: status === "not_phenotype" && tid ? (kb.otherTerms.get(tid) || null) : null };
  }
  const termName = (id) => { if (!S.engine) return null; const i = S.engine.kb.termIndex.get(id); return i === undefined ? null : S.engine.kb.names[i]; };
  const ctx = () => ({ resolve: S.engine ? resolveTerm : null, geneMap: S.geneMap });

  async function fetchIndex() {
    let res;
    try { res = await fetch("data/index.json.gz"); } catch (e) { throw new Error("The HPO index could not be loaded. Check the network connection and reload the page."); } // SI1-M005
    if (!res.ok) throw new Error("The HPO index could not be loaded (HTTP " + res.status + ")."); // SI1-M006
    try { return await GE.decodeIndexBytes(await res.arrayBuffer()); } catch (e) { throw new Error("The HPO index could not be read, so the file may be incomplete or damaged. Reload the page."); } // SI1-M007 without the raw detail
  }
  function setPhenotypeInputs(enabled) {
    for (const id of ["f-present", "f-absent", "f-present-paste", "f-absent-paste", "present-paste-add", "absent-paste-add"]) byId(id).disabled = !enabled;
  }
  async function loadIndex() {
    S.index = "loading";
    byId("index-error").hidden = true;
    byId("data-line").textContent = "Loading the HPO index…";
    setPhenotypeInputs(false);
    try {
      const doc = await fetchIndex();
      S.engine = new GE.Engine(doc, {});
      S.meta = S.engine.kb.meta;
      S.geneMap = new Map();
      for (const sym of S.engine.kb.geneSymbols) if (sym && sym !== "-") S.geneMap.set(sym.toUpperCase(), sym);
      S.index = "ready";
      const counts = S.meta.counts || {}, ann = (S.meta.annotation_header || {}).version;
      byId("data-line").textContent = "HPO release " + S.meta.ontology_version + ", annotations " + ann + ": " + nf(counts.terms) + " phenotype terms. The search runs in your browser.";
      byId("footer-versions").textContent = "Genoarch engine " + GE.ENGINE_VERSION + ", HPO " + S.meta.ontology_version + ", annotations " + ann;
      setPhenotypeInputs(true);
      const note = reconcileLoadedTerms();
      renderAll();
      if (note) say(note);
    } catch (e) {
      S.index = "failed";
      S.engine = null; S.geneMap = null; S.meta = null;
      byId("data-line").textContent = "The HPO index is not loaded, so phenotype terms cannot be searched or checked.";
      byId("index-error-text").textContent = e.message || String(e);
      byId("index-error").hidden = false;
      renderAll();
    }
  }

  // Replace alternative ids by the current id once the index is available (for terms that came from a file, an example or the saved case).
  function reconcileLoadedTerms() {
    if (!S.engine) return "";
    const notes = [];
    for (const key of ["present_phenotypes", "absent_phenotypes"]) {
      const out = GI.reconcileTerms(S.state[key], resolveTerm);
      S.state[key] = out.list;
      for (const pair of out.replaced) notes.push(pair[0] + " was replaced by its current id " + pair[1] + ".");
    }
    return notes.join(" ");
  }

  // ------------------------------------------------------------------ building the static controls
  function fillSelect(select, enumName) {
    select.replaceChildren(...GI.ENUMS[enumName].map((x) => el("option", { value: x[0] === null ? "" : x[0], text: x[1] })));
  }
  function fillRadios(fieldset) {
    const key = fieldset.dataset.key, name = fieldset.id, box = $(".choices", fieldset);
    box.replaceChildren(...GI.ENUMS.tri.map((x) => el("div", { class: "choice" },
      el("input", { type: "radio", name, id: name + "-" + x[0].toLowerCase(), value: x[0], "data-key": key }),
      el("label", { for: name + "-" + x[0].toLowerCase(), text: x[1] }))));
  }
  function buildStatic() {
    $$("select[data-enum]").forEach((s) => fillSelect(s, s.dataset.enum));
    $$("fieldset[data-radios]").forEach(fillRadios);
    const onset = byId("f-onset-hpo");
    onset.replaceChildren(el("option", { value: "", text: "Not known" }), ...GI.ONSET_CLASSES.map((x) => el("option", { value: x[0], text: x[1] + " (" + x[0] + ")" })));
    byId("example-buttons").replaceChildren(...Object.keys(GI.EXAMPLES).map((k) => el("button", { type: "button", class: "btn lg neutral", "data-example": k, text: GI.EXAMPLES[k].title })));
  }
  function syncStatic() {
    for (const key of Object.keys(BIND)) {
      const path = BIND[key][0], kind = BIND[key][1];
      const value = getPath(S.state, path);
      const node = byId(fid(key));
      if (!node) continue;
      if (node.tagName === "FIELDSET") {
        $$("input[type=radio]", node).forEach((r) => { r.checked = r.value === value; });
      } else if (kind === "year") node.value = yearText(value);
      else if (kind === "null") {
        if (key === "onset_hpo") syncOnset(node, value); else node.value = value === null ? "" : value;
      } else node.value = value === null ? "" : value;
    }
  }
  function syncOnset(select, value) {
    $$("option[data-kept]", select).forEach((o) => o.remove());
    if (value !== null && !GI.ONSET_CLASSES.some((x) => x[0] === value)) select.append(el("option", { value, "data-kept": "1", text: "Kept as loaded (" + value + ")" }));
    select.value = value === null ? "" : value;
  }

  // ------------------------------------------------------------------ term lists (present and absent phenotypes)
  const LIST = { present: "present_phenotypes", absent: "absent_phenotypes" };
  const OTHER = { present: "absent", absent: "present" };
  const WORD = { present: "present", absent: "absent" };
  function termNote(id) {
    if (id === GI.ROOT_PHENOTYPE) return "This is the top of the phenotype tree and says almost nothing. Add a more specific term.";
    if (!S.engine) return "";
    const r = resolveTerm(id);
    if (r.status === "unknown" || r.status === "invalid") return "Not in this HPO release.";
    if (r.status === "not_phenotype") return "Not a phenotype term" + (r.name ? " (" + r.name + ")" : "") + ".";
    return "";
  }
  function renderTerms(kind) {
    const list = byId(kind + "-list"), ids = S.state[LIST[kind]];
    list.replaceChildren(...ids.map((id) => {
      const name = termName(id), note = termNote(id), who = (name ? name + ", " : "") + id;
      return el("li", { class: "i-term" },
        el("span", { class: "i-name", text: name || (S.engine ? "Unnamed term" : "Name not loaded") }),
        el("span", { class: "i-id mono", translate: "no", text: id }),
        note ? el("span", { class: "i-note", text: "Note: " + note }) : null,
        el("span", { class: "i-actions" },
          el("button", { type: "button", class: "text-button sm", "data-act": "move-term", "data-kind": kind, "data-id": id, "aria-label": "Move to " + WORD[OTHER[kind]] + ": " + who, text: "Move to " + WORD[OTHER[kind]] }),
          el("button", { type: "button", class: "text-button sm", "data-act": "remove-term", "data-kind": kind, "data-id": id, "aria-label": "Remove: " + who, text: "Remove" })));
    }));
    byId(kind + "-empty").hidden = ids.length > 0;
    byId(kind + "-count").textContent = ids.length ? ids.length + " of " + GI.LIMITS[kind] : "";
  }
  function pasteSummary(res, kind) {
    const parts = [];
    if (res.added.length) parts.push("Added " + res.added.length + (res.added.length === 1 ? " term" : " terms") + " to the " + WORD[kind] + " list.");
    for (const pair of res.replaced) parts.push(pair[0] + " was replaced by its current id " + pair[1] + ".");
    if (res.alreadyListed.length) parts.push("Already listed: " + res.alreadyListed.join(", ") + ".");
    if (res.inOtherList.length) parts.push("Already in the " + WORD[OTHER[kind]] + " list, so not added: " + res.inOtherList.join(", ") + ". Use Move to change a term from one list to the other.");
    if (res.notPhenotype.length) parts.push("Not phenotype terms: " + res.notPhenotype.join(", ") + ".");
    if (res.unknown.length) parts.push("Not in this HPO release: " + res.unknown.join(", ") + ".");
    if (res.malformed.length) parts.push("Not valid HPO ids: " + res.malformed.join(", ") + ".");
    if (res.overCap) parts.push(res.overCap + " not added because the list holds at most " + GI.LIMITS[kind] + " terms.");
    if (res.ignored) parts.push(res.ignored + " other " + (res.ignored === 1 ? "word was" : "words were") + " ignored: free text is not read.");
    return parts.join(" ");
  }
  function addIds(kind, text) {
    if (!S.engine) return null;
    const res = GI.parseHpoPaste(text, resolveTerm, S.state[LIST[kind]], S.state[LIST[OTHER[kind]]], GI.LIMITS[kind]);
    if (res.refused) {
      const why = { JSON: "That looks like JSON, not a list of HPO ids. Use Load a case file to read a file.", EMPTY: "Enter at least one HPO id.",
        TOO_LONG: "That is too long to be a list of HPO ids (over " + nf(GI.LIMITS.paste_chars) + " characters)." }[res.refused];
      return { res, text: why, added: 0 };
    }
    if (res.added.length) { S.state[LIST[kind]] = S.state[LIST[kind]].concat(res.added); markEdited(); }
    return { res, text: pasteSummary(res, kind) || "Nothing was added.", added: res.added.length };
  }
  function setupCombobox(kind) {
    const input = byId("f-" + kind), list = byId(kind + "-results");
    let items = [], active = -1, timer = null, lastCount = -1;
    const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); active = -1; input.removeAttribute("aria-activedescendant"); };
    const paint = () => {
      list.replaceChildren(...items.map((h, k) => el("li", { id: kind + "-opt-" + k, role: "option", "aria-selected": String(k === active), "data-k": k },
        el("span", { class: "s-name", text: h.name }),
        el("span", { class: "s-meta", text: h.id + (h.synonym ? ", matched “" + h.synonym + "”" : "") + ", " + nf(h.n_diseases) + " diseases" }))));
      if (active >= 0) {
        input.setAttribute("aria-activedescendant", kind + "-opt-" + active);
        const node = byId(kind + "-opt-" + active);
        if (node && node.scrollIntoView) node.scrollIntoView({ block: "nearest" });
      } else input.removeAttribute("aria-activedescendant");
    };
    const refresh = () => {
      timer = null;
      if (!S.engine) return;
      const q = input.value;
      items = q.trim() ? S.engine.search(q, 12) : [];
      active = items.length ? 0 : -1;
      if (!items.length) {
        close();
        delete S.local[kind];
        if (q.trim()) { S.local[kind] = [{ severity: "note", message: "No HPO term matches that text. Try another word, a synonym or an HPO id." }]; if (lastCount !== 0) say("No suggestions."); }
        lastCount = 0;
        renderMessages();
        return;
      }
      delete S.local[kind];
      paint();
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
      if (lastCount !== items.length) say(items.length + (items.length === 1 ? " suggestion" : " suggestions") + ". Use the up and down arrow keys, then Enter to add.");
      lastCount = items.length;
      renderMessages();
    };
    const choose = (k) => {
      const h = items[k];
      if (!h) return;
      const out = addIds(kind, h.id);
      input.value = "";
      close();
      lastCount = -1;
      delete S.local[kind];
      if (out && out.added) say("Added " + h.name + ", " + h.id + ", to the " + WORD[kind] + " list.");
      else if (out) S.local[kind] = [{ severity: "note", message: out.text }], say(out.text);
      refresh2();
      input.focus();
    };
    const refresh2 = () => { renderTerms(kind); renderTerms(OTHER[kind]); afterEdit(kind, true); };
    input.addEventListener("input", () => { window.clearTimeout(timer); timer = window.setTimeout(refresh, 90); });
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        if (timer !== null) { window.clearTimeout(timer); refresh(); }
        if (!list.hidden) choose(active);
        return;
      }
      if (list.hidden) return;
      if (e.key === "ArrowDown") { active = Math.min(items.length - 1, active + 1); paint(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { active = Math.max(0, active - 1); paint(); e.preventDefault(); }
      else if (e.key === "Escape") { close(); e.preventDefault(); }
    });
    list.addEventListener("mousedown", (e) => { const li = e.target.closest("li[data-k]"); if (li) { e.preventDefault(); choose(Number(li.dataset.k)); } });
    input.addEventListener("blur", () => window.setTimeout(close, 120));
  }
  function setupPaste(kind) {
    byId(kind + "-paste-add").addEventListener("click", () => {
      const box = byId("f-" + kind + "-paste");
      const out = addIds(kind, box.value);
      if (!out) return;
      showMsg("paste-msg", out.text, out.res.refused ? "error" : "");
      say(out.text);
      if (out.added) box.value = "";
      renderTerms(kind); renderTerms(OTHER[kind]);
      afterEdit(kind);
    });
  }

  // ------------------------------------------------------------------ variants of this case
  function renderVariants() {
    const list = byId("variants-list"), vs = S.state.variants;
    list.replaceChildren(...vs.map((v) => el("li", { class: "i-term" },
      el("span", { class: "i-id mono", translate: "no", text: v }),
      el("span", { class: "i-actions" }, el("button", { type: "button", class: "text-button sm", "data-act": "remove-variant", "data-v": v, "aria-label": "Remove: " + v, text: "Remove" })))));
    byId("variants-empty").hidden = vs.length > 0;
  }
  function addVariant() {
    const input = byId("f-variants"), v = input.value.trim();
    const fail = (message) => { S.local.variants = [{ severity: "error", message }]; S.touched.add("variants"); renderMessages(); say(message); input.focus(); };
    if (!v) return fail("Enter a genomic change first.");
    if (!new RegExp(GI.PATTERNS.hgvs_g).test(v)) return fail(GI.MSG.hgvs_g);
    if (S.state.variants.includes(v)) return fail("That variant is already listed.");
    if (S.state.variants.length >= GI.LIMITS.variants) return fail("At most " + GI.LIMITS.variants + " variants.");
    S.state.variants = S.state.variants.concat([v]);
    delete S.local.variants;
    input.value = "";
    renderVariants();
    afterEdit("variants");
    say("Added the variant. " + S.state.variants.length + " listed.");
    input.focus();
  }

  // ------------------------------------------------------------------ field builders for the repeated cards
  function selectField(key, label, enumName, value, hint) {
    const id = fid(key), d = [];
    if (hint) d.push("h-" + id);
    d.push("m-" + id);
    const sel = el("select", { id, "data-key": key, "aria-describedby": d.join(" ") });
    fillSelect(sel, enumName);
    sel.value = value === null ? "" : value;
    return el("div", { class: "field" }, el("label", { for: id, text: label }), sel, hint ? el("p", { class: "hint", id: "h-" + id, text: hint }) : null, el("p", { class: "field-msg", id: "m-" + id, hidden: true }));
  }
  function textField(key, label, value, hint, opts) {
    const id = fid(key), o = opts || {};
    const input = el("input", { type: "text", id, "data-key": key, autocomplete: "off", spellcheck: "false", autocapitalize: "off", translate: "no", maxlength: o.maxlength || 120,
      inputmode: o.numeric ? "numeric" : null, size: o.size || null, "aria-describedby": (hint ? "h-" + id + " " : "") + "m-" + id });
    input.value = value === null || value === undefined ? "" : value;
    return el("div", { class: "field" }, el("label", { for: id, text: label }), input, hint ? el("p", { class: "hint", id: "h-" + id, text: hint }) : null, el("p", { class: "field-msg", id: "m-" + id, hidden: true }));
  }
  function testLabel(t) {
    const m = GI.enumLabel("method", t.method);
    return t.test_id + ": " + (t.method === "UNKNOWN" ? "method not known" : m) + (t.report_year !== null && !Number.isNaN(t.report_year) ? ", " + t.report_year : "");
  }
  function testCard(t) {
    const id = t.test_id, k = (f) => "t:" + id + ":" + f;
    const dataId = fid(k("data_available"));
    const data = el("fieldset", { class: "field radio-group", id: dataId, tabindex: "-1", "data-key": k("data_available"), "aria-describedby": "m-" + dataId },
      el("legend", { text: "Data you hold from this test" }),
      el("div", { class: "choices" }, GI.ENUMS.data_available.map((x) => {
        const cid = dataId + "-" + x[0].toLowerCase().replace(/_/g, "-");
        const box = el("input", { type: "checkbox", id: cid, value: x[0], "data-key": k("data_available") });
        box.checked = t.data_available.includes(x[0]);
        return el("div", { class: "choice" }, box, el("label", { for: cid, text: x[1] }));
      })),
      el("p", { class: "field-msg", id: "m-" + dataId, hidden: true }));
    return el("div", { class: "card", role: "group", "aria-labelledby": "h-t-" + id, id: "card-t-" + id },
      el("h3", { id: "h-t-" + id, text: "Test " + id }),
      el("div", { class: "card-grid" },
        selectField(k("method"), "Method", "method", t.method),
        selectField(k("analysis_scope"), "What was analysed", "analysis_scope", t.analysis_scope),
        selectField(k("gene_count"), "Number of genes", "gene_count", t.gene_count),
        selectField(k("setting"), "Setting", "setting", t.setting),
        textField(k("report_year"), "Report year", yearText(t.report_year), "Four digits. Leave empty if not known.", { numeric: true, maxlength: 4, size: 6 }),
        selectField(k("result"), "Result", "result", t.result),
        selectField(k("genome_build"), "Genome build", "genome_build", t.genome_build),
        selectField(k("design"), "Who was tested", "design", t.design),
        selectField(k("reanalysis"), "Reanalysis since the report", "reanalysis", t.reanalysis),
        selectField(k("coverage"), "Coverage information", "coverage", t.coverage, "Whether per-gene or region coverage is available, so that a negative result can be read.")),
      data,
      el("p", { class: "card-actions" },
        el("button", { type: "button", class: "btn neutral", id: "rm-t-" + id, "data-act": "remove-test", "data-id": id, "aria-describedby": "rm-hint-" + id,
          "aria-label": "Remove this test: " + id, text: "Remove this test" }),
        el("span", { class: "hint", id: "rm-hint-" + id, hidden: true })));
  }
  // A test cannot be removed while a reported variant belongs to it: the button stays focusable but says why it does nothing.
  function syncRemoveButtons() {
    for (const t of S.state.prior_tests) {
      const btn = byId("rm-t-" + t.test_id), hint = byId("rm-hint-" + t.test_id);
      if (!btn || !hint) continue;
      const used = GI.variantsUsingTest(S.state, t.test_id);
      btn.setAttribute("aria-disabled", used.length ? "true" : "false");
      hint.textContent = used.length ? " Reported variants " + used.join(", ") + " belong to this test. Remove or change them first." : "";
      hint.hidden = !used.length;
    }
  }
  function renderTests() {
    byId("tests-list").replaceChildren(...S.state.prior_tests.map(testCard));
    syncRemoveButtons();
    const full = S.state.prior_tests.length >= GI.LIMITS.tests;
    byId("f-add-test").setAttribute("aria-disabled", full ? "true" : "false");
  }
  function variantCard(v) {
    const id = v.variant_id, k = (f) => "pv:" + id + ":" + f;
    const tsel = el("select", { id: fid(k("test_id")), "data-key": k("test_id"), "aria-describedby": "h-" + fid(k("test_id")) + " m-" + fid(k("test_id")) },
      S.state.prior_tests.map((t) => el("option", { value: t.test_id, text: testLabel(t) })));
    tsel.value = v.test_id;
    return el("div", { class: "card", role: "group", "aria-labelledby": "h-pv-" + id, id: "card-pv-" + id },
      el("h3", { id: "h-pv-" + id, text: "Reported variant " + id }),
      el("div", { class: "card-grid" },
        el("div", { class: "field" }, el("label", { for: fid(k("test_id")), text: "Reported by test" }), tsel,
          el("p", { class: "hint", id: "h-" + fid(k("test_id")), text: "The earlier test that reported this variant." }), el("p", { class: "field-msg", id: "m-" + fid(k("test_id")), hidden: true })),
        textField(k("gene"), "Gene symbol", v.gene, "For example AMT. Give at least one of gene, genomic change or coding change.", { maxlength: 15, size: 16 }),
        textField(k("hgvs_g"), "Genomic change", v.hgvs_g, "For example chr1:g.100000001A>G."),
        textField(k("hgvs_c"), "Coding change", v.hgvs_c, "With its transcript, for example NM_000481.4:c.1234A>T."),
        selectField(k("assembly"), "Genome build of the genomic change", "pv_assembly", v.assembly),
        selectField(k("reported_class"), "Class reported by the laboratory", "reported_class", v.reported_class),
        selectField(k("zygosity"), "Zygosity", "zygosity", v.zygosity),
        selectField(k("origin"), "Origin", "origin", v.origin),
        selectField(k("reported_gene_moi"), "Inheritance pattern of the gene", "moi", v.reported_gene_moi),
        selectField(k("lab_phenotype_fit"), "Laboratory view of the fit with the phenotype", "lab_fit", v.lab_phenotype_fit)),
      el("p", { class: "card-actions" }, el("button", { type: "button", class: "btn neutral", "data-act": "remove-variant-card", "data-id": id, "aria-label": "Remove this reported variant: " + id, text: "Remove this reported variant" })));
  }
  function renderPriorVariants() {
    byId("prior-variants-list").replaceChildren(...S.state.prior_variants.map(variantCard));
    syncRemoveButtons();
    const none = S.state.prior_tests.length === 0, full = S.state.prior_variants.length >= GI.LIMITS.prior_variants;
    byId("f-add-prior-variant").setAttribute("aria-disabled", none || full ? "true" : "false");
    byId("h-add-prior-variant").textContent = none ? "Add the test that reported the variant first." : full ? "At most " + GI.LIMITS.prior_variants + " reported variants." : "Each reported variant belongs to one of the tests above.";
  }

  // ------------------------------------------------------------------ changing the state
  function markEdited() {
    S.interacted = true;
    if (S.state.label) { S.state.label = null; renderSynthetic(); }
  }
  function renderSynthetic() {
    const p = byId("synthetic-note");
    p.hidden = !S.state.label;
    p.textContent = S.state.label ? S.state.label + ". The values are invented. Changing any field removes this label." : "";
  }
  function setStatusFromList(key, value) {
    const st = S.state;
    if (key === "prior_tests_status") {
      if (value === "LISTED") {
        if (!st.prior_tests.length) { st.prior_tests.push(GI.newTest(GI.nextId("T", []))); st.prior_tests_status = "LISTED"; renderTests(); renderPriorVariants(); return { focus: fid("t:" + st.prior_tests[0].test_id + ":method") }; }
        st.prior_tests_status = "LISTED";
      } else if (st.prior_tests.length) {
        S.local.tests = [{ severity: "error", message: "Remove the listed tests first, or choose Listed below." }];
        syncStatic();
        say(S.local.tests[0].message);
        return {};
      } else st.prior_tests_status = value;
    } else {
      if (value === "LISTED") {
        if (!st.prior_tests.length) {
          S.local.prior_variants = [{ severity: "error", message: "Add the test that reported the variant first." }];
          syncStatic();
          say(S.local.prior_variants[0].message);
          return {};
        }
        if (!st.prior_variants.length) {
          st.prior_variants.push(GI.newPriorVariant(GI.nextId("V", []), st.prior_tests[0].test_id)); st.prior_variants_status = "LISTED"; renderPriorVariants();
          return { focus: fid("pv:" + st.prior_variants[0].variant_id + ":test_id") };
        }
        st.prior_variants_status = "LISTED";
      } else if (st.prior_variants.length) {
        S.local.prior_variants = [{ severity: "error", message: "Remove the listed variants first, or choose Listed below." }];
        syncStatic();
        say(S.local.prior_variants[0].message);
        return {};
      } else st.prior_variants_status = value;
    }
    return {};
  }
  // A control changed: store its value, then refresh the messages, the completeness check and the save buttons.
  function applyControl(node) {
    const key = node.dataset.key;
    if (!key) return;
    let m = /^(t|pv):([TV]\d{2}):(\w+)$/.exec(key);
    if (m) {
      const rec = (m[1] === "t" ? S.state.prior_tests : S.state.prior_variants).find((r) => r[m[1] === "t" ? "test_id" : "variant_id"] === m[2]);
      if (!rec) return;
      const field = m[3];
      if (field === "data_available") rec.data_available = $$("input[type=checkbox]", byId(fid(key))).filter((c) => c.checked).map((c) => c.value);
      else if (field === "report_year") rec.report_year = parseYear(node.value);
      else if (m[1] === "pv" && (field === "gene" || field === "hgvs_g" || field === "hgvs_c")) { const t = node.value.trim(); rec[field] = t === "" ? null : t; }
      else rec[field] = node.value;
      if (m[1] === "t" && (field === "method" || field === "report_year")) renderPriorVariants();
      if (m[1] === "pv" && field === "test_id") syncRemoveButtons();
      afterEdit(key);
      return;
    }
    const bind = BIND[key];
    if (!bind) return;
    const path = bind[0], kind = bind[1];
    let value = node.value;
    if (kind === "year") value = parseYear(value);
    else if (kind === "null") value = value === "" ? null : value;
    else if (kind === "status") {
      delete S.local.tests; delete S.local.prior_variants;
      const out = setStatusFromList(key, value);
      afterEdit(key, true);
      if (out.focus) { const target = byId(out.focus); if (target) target.focus(); }
      return;
    }
    setPath(S.state, path, value);
    afterEdit(key);
  }
  const LOCAL_OF = { prior_tests_status: "tests", prior_variants_status: "prior_variants" };
  function afterEdit(key, keepLocal) {
    markEdited();
    if (key) {
      S.touched.add(key);
      if (!keepLocal) { delete S.local[key]; if (LOCAL_OF[key]) delete S.local[LOCAL_OF[key]]; }
    }
    refresh();
  }

  // ------------------------------------------------------------------ messages next to the fields
  const keyVisible = (key) => S.revealAll || S.attempted || ALWAYS_SHOWN.has(key) || S.touched.has(key);
  function renderMessages() {
    const byKey = new Map();
    for (const i of S.issues.issues) { if (!byKey.has(i.key)) byKey.set(i.key, []); byKey.get(i.key).push(i); }
    for (const k of Object.keys(S.local)) {
      if (!byKey.has(k)) byKey.set(k, []);
      for (const i of S.local[k]) byKey.get(k).push({ severity: i.severity, key: k, code: "LOCAL", message: i.message });
    }
    $$("[id^='m-']").forEach((p) => { if (p.classList.contains("field-msg")) { p.replaceChildren(); p.hidden = true; } });
    $$("[aria-invalid]").forEach((n) => n.removeAttribute("aria-invalid"));
    for (const entry of byKey) {
      const key = entry[0], items = entry[1];
      const local = (S.local[key] || []).length > 0;
      if (!keyVisible(key) && !local) continue;
      const p = byId("m-" + targetId(key));
      if (!p) continue;
      p.replaceChildren(...items.map((i) => el("span", { class: "msg " + (i.severity === "error" ? "is-error" : "is-note") },
        el("strong", { text: i.severity === "error" ? "Error: " : "Note: " }), i.message)));
      p.hidden = false;
      if (items.some((i) => i.severity === "error")) {
        const control = byId(targetId(key));
        if (control && control.tagName !== "FIELDSET") control.setAttribute("aria-invalid", "true");
      }
    }
  }

  // ------------------------------------------------------------------ the completeness panel
  function scheduleTriage() { window.clearTimeout(S.triageTimer); S.triageTimer = window.setTimeout(renderTriage, 180); }
  const verdictClass = (v) => "verdict is-" + v.toLowerCase().replace(/_/g, "-");
  function goButton(key, label) {
    return el("button", { type: "button", class: "text-button sm", "data-goto": key, "data-fid": "goto:" + key + ":" + label, "aria-label": "Go to the field: " + label, text: "Go to the field" });
  }
  function itemRow(row, withGo) {
    return el("li", { class: "t-item" },
      el("p", { class: "t-head" }, el("strong", { class: "t-label", text: row.label }), " ", el("span", { class: "t-status", text: GI.STATUS_TEXT[row.status] })),
      el("p", { class: "t-why", text: row.why }),
      withGo ? el("p", { class: "t-actions" }, goButton(row.target, row.label), row.request ? el("span", { class: "meta" }, " Request: ", el("span", { class: "mono", translate: "no", text: row.request })) : null) : null);
  }
  function ledgerTable(result) {
    if (!result.ledger.length) return null;
    const rows = result.ledger.map((r) => el("tr", null,
      el("th", { scope: "row", class: "mono", text: r.test_id }),
      el("td", { text: GI.enumLabel("method", r.method) || r.method }),
      el("td", { text: GI.enumLabel("result", r.result) || r.result }),
      el("td", { class: "num", text: r.report_year === null ? "Not known" : String(r.report_year) }),
      el("td", { text: GI.ELAPSED_TEXT[r.elapsed_class] }),
      el("td", { text: r.basis === "SELF_REPORTED" ? "Self-reported" : "Report or raw data held" }),
      el("td", { text: r.rerun.length ? r.rerun.map((x) => GI.RERUN_TEXT[x.reason]).join("; ") : "None" })));
    return el("div", { class: "t-table" }, el("h3", { id: "h-ledger", text: "Earlier tests" }),
      el("div", { class: "table-scroll", tabindex: "0", role: "region", "aria-labelledby": "h-ledger" },
        el("table", { class: "grid" },
          el("thead", null, el("tr", null, ["Test", "Method", "Result", "Report year", "Time since the report", "Basis", "Reasons to look again"].map((h) => el("th", { scope: "col", text: h })))),
          el("tbody", null, rows))));
  }
  function priorTable(result) {
    if (!result.prior_variants.length) return null;
    const pr = { HIGH: "High", MEDIUM: "Medium", LOW: "Low" };
    const rows = result.prior_variants.map((r) => el("tr", null,
      el("th", { scope: "row", class: "mono", text: r.variant_id }),
      el("td", { class: "mono", text: r.test_id }),
      el("td", { class: "mono", translate: "no", text: r.gene || "Not given" }),
      el("td", { text: GI.enumLabel("reported_class", r.reported_class) || r.reported_class }),
      el("td", { text: r.flags.length ? r.flags.map((f) => GI.FLAG_TEXT[f]).join("; ") : "None" }),
      el("td", { text: pr[r.priority] })));
    return el("div", { class: "t-table" }, el("h3", { id: "h-pvtable", text: "Reported variants" }),
      el("div", { class: "table-scroll", tabindex: "0", role: "region", "aria-labelledby": "h-pvtable" },
        el("table", { class: "grid" },
          el("thead", null, el("tr", null, ["Variant", "Test", "Gene", "Reported class", "Points to look at", "Priority to review"].map((h) => el("th", { scope: "col", text: h })))),
          el("tbody", null, rows))));
  }
  function renderTriage() {
    window.clearTimeout(S.triageTimer);
    const body = byId("triage-body");
    const active = document.activeElement;
    const keepFocus = active && body.contains(active) ? active.getAttribute("data-fid") : null;
    const result = GI.triageState(S.state);
    const sum = GI.summarize(result);
    const parts = [];
    const head = el("div", { class: verdictClass(sum.verdict) },
      el("p", { class: "verdict-line" }, el("span", { class: "verdict-label", text: GI.VERDICT_TEXT[sum.verdict] }), " ", el("span", { class: "verdict-note", text: GI.VERDICT_NOTE[sum.verdict] })));
    if (sum.abstention) {
      head.append(el("p", { class: "abstention", text: sum.abstention.message }));
      if (sum.abstention.fields.length) {
        const intake = GI.splitState(S.state).intake;
        head.append(el("p", { class: "meta", text: "Fields to fix:" }), el("ul", { class: "plain-list" }, sum.abstention.fields.map((f) => el("li", { text: GI.describePath(f, intake) }))));
      }
    }
    if (result.checklist.length) {
      const c = sum.counts;
      head.append(el("p", { class: "counts", text: "Checked " + c.checked + " items: " + c.present + " present, " + c.BLOCKING + " blocking, " + c.LIMITING + " limiting and " + c.ADVISORY + " advisory missing, " + sum.notApplicable + " not applicable." }));
    }
    parts.push(head);
    for (const sev of ["BLOCKING", "LIMITING", "ADVISORY"]) {
      const rows = sum.missing[sev];
      if (!rows.length) continue;
      parts.push(el("div", { class: "t-group is-" + sev.toLowerCase() },
        el("h3", { text: "Missing: " + GI.SEVERITY_TEXT[sev].toLowerCase() + " (" + rows.length + ")" }),
        el("ul", { class: "t-list" }, rows.map((r) => itemRow(r, true)))));
    }
    if (sum.present.length) {
      const det = el("details", { class: "t-present" }, el("summary", { "data-fid": "present-summary", text: "Present (" + sum.present.length + ")" }), el("ul", { class: "t-list" }, sum.present.map((r) => itemRow(r, false))));
      if (S.presentOpen) det.open = true;
      det.addEventListener("toggle", () => { S.presentOpen = det.open; });
      parts.push(det);
    }
    const ledger = ledgerTable(result), pv = priorTable(result);
    if (ledger) parts.push(ledger);
    if (pv) parts.push(pv);
    parts.push(el("p", { class: "meta" }, "Rule set " + result.ruleset_version + ". These are settings, not evidence-based values: at least " + GI.CONFIG.min_present_terms + " phenotype terms, a phenotype review within " + GI.CONFIG.review_stale_after_years +
      " year of intake, and a flag for tests reported in " + GI.CONFIG.pre_acmg_year + " or earlier. The check does not read your data against any patient record."));
    body.replaceChildren(...parts);
    syncTriageScroll();
    if (keepFocus) { const again = $$("[data-fid]", body).find((n) => n.getAttribute("data-fid") === keepFocus); if (again) again.focus(); }
    announceVerdict(sum);
  }
  // The panel scrolls inside itself when it is taller than the window (wide layout), so it must be reachable by keyboard then and only then.
  function syncTriageScroll() {
    const box = byId("triage");
    if (box.scrollHeight > box.clientHeight + 1) box.setAttribute("tabindex", "0"); else box.removeAttribute("tabindex");
  }
  function announceVerdict(sum) {
    const c = sum.counts;
    const text = "Completeness check: " + GI.VERDICT_TEXT[sum.verdict] + ". " + c.BLOCKING + " blocking, " + c.LIMITING + " limiting and " + c.ADVISORY + " advisory items missing.";
    byId("verdict-brief-text").textContent = text; // a one-line copy near the top of the page for narrow screens, where the panel is below the form
    if (!S.interacted || text === S.lastAnnounced) { S.lastAnnounced = text; return; }
    S.lastAnnounced = text;
    window.clearTimeout(S.announceTimer);
    S.announceTimer = window.setTimeout(() => { byId("verdict-announce").textContent = text; }, 900);
  }

  // ------------------------------------------------------------------ saving: blockers, error summary, download, session storage
  function collectBlockers() {
    const list = [];
    const seen = new Set();
    for (const i of S.issues.errors) {
      const k = i.key + "|" + i.code;
      if (seen.has(k)) continue;
      seen.add(k);
      list.push({ key: i.key, text: labelForKey(i.key) + ": " + i.message });
    }
    const hasTerms = S.state.present_phenotypes.length + S.state.absent_phenotypes.length > 0;
    if (hasTerms && !S.engine) list.push({ key: "present", text: "Phenotypes: The HPO index is not loaded, so the terms cannot be checked. " + (S.index === "loading" ? "Wait for it to load." : "Use Try again.") });
    if (!list.length) {
      const paths = GI.fileProblems(GI.buildFile(S.state, {}));
      if (paths.length) list.push({ key: "case_ref", text: GI.MESSAGES.HOLD_SCHEMA + " Fields: " + paths.map((p) => GI.describePath(p, GI.splitState(S.state).intake)).join("; ") + "." });
    }
    if (!S.attest.every(Boolean)) list.push({ key: "attest", text: labelForKey("attest") + ": " + ATTEST_TEXT });
    return list;
  }
  function renderOutputs() {
    const blockers = collectBlockers();
    const ok = blockers.length === 0;
    for (const id of ["btn-download", "btn-save"]) byId(id).setAttribute("aria-disabled", ok ? "false" : "true");
    const problems = blockers.filter((b) => b.key !== "attest").length, needAttest = !S.attest.every(Boolean);
    byId("save-hint").textContent = ok ? "Ready. Download makes the file. Saving keeps the case in this browser tab only."
      : "Not ready yet: " + (problems ? problems + (problems === 1 ? " problem to fix" : " problems to fix") : "") + (problems && needAttest ? " and " : "") + (needAttest ? "the three statements to confirm" : "") + ". Select a button to see the list.";
    if (S.summaryOpen) renderSummary(false);
    return blockers;
  }
  function renderSummary(focus) {
    const blockers = collectBlockers();
    const box = byId("error-summary");
    if (!blockers.length) { box.hidden = true; S.summaryOpen = false; return; }
    S.summaryOpen = true;
    byId("error-summary-list").replaceChildren(...blockers.map((b) => el("li", null, el("a", { href: "#" + targetId(b.key), "data-goto": b.key, text: b.text }))));
    box.hidden = false;
    if (focus) { box.focus(); box.scrollIntoView({ block: "start", behavior: "auto" }); }
  }
  function blockedAttempt() {
    S.attempted = true;
    renderMessages();
    renderSummary(true);
  }
  function safeName() {
    const ref = GI.checkCaseRef(S.state.case_ref).ok ? S.state.case_ref : "case";
    return "genoarch-case-intake_" + ref.replace(/[^A-Za-z0-9_-]/g, "") + ".json";
  }
  function provenance() {
    const o = {};
    if (S.meta) { o.hpo_ontology_version = S.meta.ontology_version; o.hpo_annotation_version = (S.meta.annotation_header || {}).version; }
    return o;
  }
  function download() {
    if (collectBlockers().length) { blockedAttempt(); return; }
    const text = GI.serializeFile(GI.buildFile(S.state, provenance()));
    const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
    const name = safeName();
    const a = el("a", { href: url, download: name, class: "sr-only" });
    document.body.append(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 10000);
    byId("error-summary").hidden = true; S.summaryOpen = false;
    const msg = "Downloaded " + name + ". " + NO_EGRESS;
    showMsg("save-msg", msg);
    say(msg);
  }
  function storage() { try { return window.sessionStorage; } catch (e) { return null; } }
  function renderRestore() {
    const st = storage();
    let has = false;
    try { has = !!(st && st.getItem(STORE_KEY)); } catch (e) { has = false; }
    byId("restore-box").hidden = !has;
  }
  function saveSession() {
    if (collectBlockers().length) { blockedAttempt(); return; }
    const st = storage();
    try {
      if (!st) throw new Error("no storage");
      st.setItem(STORE_KEY, GI.serializeFile(GI.buildFile(S.state, provenance())));
    } catch (e) {
      const m = "This browser did not allow saving in the tab. Use Download instead. " + NO_EGRESS;
      showMsg("save-msg", m, "error"); say(m);
      return;
    }
    byId("error-summary").hidden = true; S.summaryOpen = false;
    const m = "Saved in this browser tab. It is removed when you close the tab. " + NO_EGRESS;
    showMsg("save-msg", m); say(m);
    renderRestore();
  }

  // ------------------------------------------------------------------ replacing the whole form: load, examples, restore, clear
  function isPristine() {
    const a = GI.splitState(S.state), b = GI.splitState(GI.newState({ intake_year: S.state.intake_year }));
    return JSON.stringify(a) === JSON.stringify(b);
  }
  function askConfirm(text, yesLabel, onYes, back) {
    S.confirmYes = onYes;
    byId("confirm-text").textContent = text;
    byId("confirm-yes").textContent = yesLabel;
    byId("confirm-box").hidden = false;
    byId("confirm-yes").focus();
    S.confirmBack = back || null;
  }
  function closeConfirm(restore) {
    byId("confirm-box").hidden = true;
    S.confirmYes = null;
    const back = S.confirmBack;
    S.confirmBack = null;
    if (restore && back && back.isConnected) back.focus();
  }
  function replaceState(next, message, opts) {
    const o = opts || {};
    S.state = next;
    S.attest = [false, false, false];
    $$("[data-attest]").forEach((c) => { c.checked = false; });
    S.touched = new Set(); S.local = {}; S.attempted = false; S.revealAll = !o.fresh; S.summaryOpen = false; S.interacted = true;
    byId("error-summary").hidden = true;
    showMsg("paste-msg", ""); showMsg("save-msg", "");
    const note = reconcileLoadedTerms();
    syncStatic(); renderSynthetic();
    renderAll();
    const full = (message || "") + (note ? " " + note : "");
    showMsg("start-msg", full);
    if (full) say(full);
  }
  function guardedReplace(makeState, message, yesLabel, back, opts) {
    const go = () => replaceState(makeState(), message, opts);
    if (S.state.label || isPristine()) { go(); return; }
    askConfirm("Replace what is in the form? The current entries are lost unless you downloaded or saved them.", yesLabel, go, back);
  }
  async function loadFromFile(file, input) {
    if (!file) return;
    if (file.size > GI.LIMITS.file_chars * 4) { showMsg("start-msg", "This file is too large to be a case file, so it was not loaded.", "error"); say("This file is too large to be a case file."); return; }
    let text;
    try { text = await file.text(); } catch (e) { showMsg("start-msg", "This file could not be read, so it was not loaded.", "error"); return; }
    const res = GI.parseFile(text);
    if (!res.ok) {
      const lead = { NOT_JSON: "This file is not JSON, so it was not loaded.", NOT_TEXT: "This file is not text, so it was not loaded.", NOT_AN_OBJECT: "This file is JSON but not a case file, so it was not loaded.",
        NOT_A_CASE_FILE: "This file is JSON but not a case file, so it was not loaded.", TOO_LARGE: "This file is too large to be a case file, so it was not loaded.", SCHEMA: "This file was not loaded." }[res.code];
      let m = lead;
      if (res.code === "SCHEMA") {
        const labels = res.paths.map((p) => GI.describePath(p, null));
        m = lead + " " + GI.MESSAGES.HOLD_SCHEMA + " Fields: " + labels.join("; ") + ".";
      }
      showMsg("start-msg", m, "error");
      say(m);
      input.value = "";
      return;
    }
    const st = res.state;
    const summary = "Loaded the case file: " + st.present_phenotypes.length + " present and " + st.absent_phenotypes.length + " absent phenotypes, " + st.variants.length + " variants, " + st.prior_tests.length +
      " earlier tests. The statements in section 8 are not part of a file: confirm them again before you save.";
    guardedReplace(() => st, summary, "Replace with the file", input);
    input.value = "";
  }
  function restoreSession() {
    const st = storage();
    let text = null;
    try { text = st ? st.getItem(STORE_KEY) : null; } catch (e) { text = null; }
    const res = text ? GI.parseFile(text) : { ok: false };
    if (!res.ok) { showMsg("start-msg", "The saved case could not be read, so it was not restored.", "error"); say("The saved case could not be read."); return; }
    guardedReplace(() => res.state, "Restored the case saved in this browser tab. The statements in section 8 are not saved: confirm them again before you save.", "Replace with the saved case", byId("btn-restore"));
  }
  function forgetSession() {
    const st = storage();
    try { if (st) st.removeItem(STORE_KEY); } catch (e) { /* storage not available: nothing to remove */ }
    renderRestore();
    showMsg("start-msg", "The saved case was removed from this browser tab.");
    say("The saved case was removed from this browser tab.");
    byId("btn-make-ref").focus();
  }

  // ------------------------------------------------------------------ render everything, then wire the events
  function renderAll() {
    syncStatic();
    renderTerms("present"); renderTerms("absent"); renderVariants(); renderTests(); renderPriorVariants(); renderSynthetic(); renderRestore();
    refresh(true);
  }
  function refresh(now) {
    S.issues = GI.validateForm(S.state, ctx());
    renderMessages();
    renderOutputs();
    if (now === true) renderTriage(); else scheduleTriage();
  }
  function focusField(key) {
    let node = byId(targetId(key));
    if (!node) return false;
    if (node.disabled) {
      const sec = node.closest("section");
      node = sec ? $("h2", sec) : null;
      if (!node) return false;
      node.setAttribute("tabindex", "-1");
    }
    node.focus();
    return true;
  }
  function onInputEvent(e) {
    const t = e.target;
    if (!t || !t.dataset) return;
    if (t.matches("input[data-attest]")) return;
    const text = t.tagName === "TEXTAREA" || (t.tagName === "INPUT" && t.type === "text");
    if (e.type === "input" && !text) return;
    if (e.type === "change" && text) return;
    if (t.dataset.key === "present" || t.dataset.key === "absent" || t.id === "f-variants" || t.id.endsWith("-paste")) return; // handled by their own listeners
    if (t.dataset.key) applyControl(t);
  }
  function wire() {
    const root = byId("intake-form");
    root.addEventListener("input", onInputEvent);
    root.addEventListener("change", onInputEvent);
    root.addEventListener("focusout", (e) => {
      const t = e.target;
      if (t && t.dataset && t.dataset.key && (t.tagName === "INPUT" || t.tagName === "TEXTAREA")) { S.touched.add(t.dataset.key); renderMessages(); }
    });
    root.addEventListener("change", (e) => {
      const t = e.target;
      if (t && t.matches && t.matches("input[data-attest]")) {
        S.attest[Number(t.dataset.attest) - 1] = t.checked;
        renderOutputs();
      }
    });
    byId("f-variants").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addVariant(); } });
    byId("f-variants").addEventListener("input", () => { if (S.local.variants) { delete S.local.variants; renderMessages(); } });
    byId("btn-add-variant").addEventListener("click", addVariant);
    byId("btn-make-ref").addEventListener("click", () => {
      let ref;
      try { ref = GI.makeCaseRef(rand); } catch (e) { say("This browser cannot make a random reference. Type one instead."); return; }
      S.state.case_ref = ref;
      byId("f-case-ref").value = ref;
      afterEdit("case_ref");
      say("A random case reference was entered.");
      byId("f-case-ref").focus();
    });
    byId("btn-retry-index").addEventListener("click", () => { loadIndex(); });
    byId("btn-download").addEventListener("click", download);
    byId("btn-save").addEventListener("click", saveSession);
    byId("btn-restore").addEventListener("click", restoreSession);
    byId("btn-forget").addEventListener("click", forgetSession);
    byId("btn-clear").addEventListener("click", () => {
      if (S.state.label || isPristine()) { replaceState(GI.newState({ intake_year: clockYear() }), isPristine() ? "The form is already empty." : "The form was cleared.", { fresh: true }); return; }
      askConfirm("Clear the form? The current entries are lost unless you downloaded or saved them.", "Clear the form", () => replaceState(GI.newState({ intake_year: clockYear() }), "The form was cleared.", { fresh: true }), byId("btn-clear"));
    });
    byId("confirm-yes").addEventListener("click", () => {
      const f = S.confirmYes, back = S.confirmBack;
      closeConfirm(false);
      if (f) f();
      if (back && back.isConnected) back.focus();
    });
    byId("confirm-no").addEventListener("click", () => closeConfirm(true));
    byId("confirm-box").addEventListener("keydown", (e) => { if (e.key === "Escape") { e.preventDefault(); closeConfirm(true); } });
    byId("load-file").addEventListener("change", (e) => { loadFromFile(e.target.files && e.target.files[0], e.target); });
    byId("example-buttons").addEventListener("click", (e) => {
      const b = e.target.closest("button[data-example]");
      if (!b) return;
      const ex = GI.EXAMPLES[b.dataset.example];
      guardedReplace(() => ex.state(), "Loaded the synthetic " + ex.title.toLowerCase() + ". Every value is invented. The statements in section 8 start unconfirmed.", "Replace with the example", b);
    });
    byId("f-add-test").addEventListener("click", () => {
      if (S.state.prior_tests.length >= GI.LIMITS.tests) { say("At most " + GI.LIMITS.tests + " earlier tests."); return; }
      const t = GI.newTest(GI.nextId("T", S.state.prior_tests.map((x) => x.test_id)));
      S.state.prior_tests.push(t);
      S.state.prior_tests_status = "LISTED";
      renderTests(); renderPriorVariants(); syncStatic();
      afterEdit("prior_tests_status");
      const first = byId(fid("t:" + t.test_id + ":method"));
      if (first) first.focus();
      say("Added test " + t.test_id + ".");
    });
    byId("f-add-prior-variant").addEventListener("click", () => {
      if (!S.state.prior_tests.length) { S.local.prior_variants = [{ severity: "error", message: "Add the test that reported the variant first." }]; renderMessages(); say("Add the test that reported the variant first."); return; }
      if (S.state.prior_variants.length >= GI.LIMITS.prior_variants) { say("At most " + GI.LIMITS.prior_variants + " reported variants."); return; }
      const v = GI.newPriorVariant(GI.nextId("V", S.state.prior_variants.map((x) => x.variant_id)), S.state.prior_tests[S.state.prior_tests.length - 1].test_id);
      S.state.prior_variants.push(v);
      S.state.prior_variants_status = "LISTED";
      renderPriorVariants(); syncStatic();
      afterEdit("prior_variants_status");
      const first = byId(fid("pv:" + v.variant_id + ":test_id"));
      if (first) first.focus();
      say("Added reported variant " + v.variant_id + ".");
    });
    document.addEventListener("click", onClick);
    window.addEventListener("resize", () => { window.clearTimeout(S.resizeTimer); S.resizeTimer = window.setTimeout(syncTriageScroll, 150); });
    for (const kind of ["present", "absent"]) { setupCombobox(kind); setupPaste(kind); }
  }
  function onClick(e) {
    const t = e.target.closest ? e.target.closest("button, a") : null;
    if (!t) return;
    if (t.dataset.goto !== undefined) { e.preventDefault(); focusField(t.dataset.goto); return; }
    const act = t.dataset.act;
    if (!act) return;
    if (act === "remove-term" || act === "move-term") {
      const kind = t.dataset.kind, id = t.dataset.id, list = byId(kind + "-list");
      const idx = $$("[data-act=" + (act === "remove-term" ? "remove-term" : "move-term") + "]", list).indexOf(t);
      let note;
      if (act === "move-term") {
        if (S.state[LIST[OTHER[kind]]].includes(id)) note = id + " is already in the " + WORD[OTHER[kind]] + " list.";
        else { S.state[LIST[OTHER[kind]]] = S.state[LIST[OTHER[kind]]].concat([id]); note = "Moved " + (termName(id) || id) + " to the " + WORD[OTHER[kind]] + " list."; }
      } else note = "Removed " + (termName(id) || id) + " from the " + WORD[kind] + " list.";
      S.state[LIST[kind]] = S.state[LIST[kind]].filter((x) => x !== id);
      renderTerms("present"); renderTerms("absent");
      afterEdit(kind);
      say(note);
      const next = $$("[data-act=" + (act === "remove-term" ? "remove-term" : "move-term") + "]", list);
      const target = next[idx] || next[idx - 1] || byId("f-" + kind);
      if (target) target.focus();
    } else if (act === "remove-variant") {
      const list = byId("variants-list"), idx = $$("[data-act=remove-variant]", list).indexOf(t);
      S.state.variants = S.state.variants.filter((x) => x !== t.dataset.v);
      renderVariants(); afterEdit("variants"); say("Removed the variant.");
      const next = $$("[data-act=remove-variant]", list);
      (next[idx] || next[idx - 1] || byId("f-variants")).focus();
    } else if (act === "remove-test") {
      const id = t.dataset.id, used = GI.variantsUsingTest(S.state, id);
      if (used.length) { say("Reported variants " + used.join(", ") + " belong to this test. Remove or change them first."); return; }
      S.state.prior_tests = S.state.prior_tests.filter((x) => x.test_id !== id);
      if (!S.state.prior_tests.length) S.state.prior_tests_status = "UNKNOWN";
      renderTests(); renderPriorVariants(); syncStatic(); afterEdit("prior_tests_status");
      say("Removed test " + id + ".");
      byId("f-add-test").focus();
    } else if (act === "remove-variant-card") {
      const id = t.dataset.id;
      S.state.prior_variants = S.state.prior_variants.filter((x) => x.variant_id !== id);
      if (!S.state.prior_variants.length) S.state.prior_variants_status = "UNKNOWN";
      renderPriorVariants(); syncStatic(); afterEdit("prior_variants_status");
      say("Removed reported variant " + id + ".");
      byId("f-add-prior-variant").focus();
    }
  }

  function boot() {
    buildStatic();
    S.state = GI.newState({ intake_year: clockYear() });
    wire();
    renderAll();
    loadIndex();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
