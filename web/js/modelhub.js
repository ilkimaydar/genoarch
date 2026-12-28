/* Genoarch models and services hub, release R1 preview (IMP21).
 *
 * Research use only. This page is connected to nothing: it calls no provider, holds no real key, creates no account and has no back end.
 * Every sentence a visitor reads comes from web/data/model_hub.json (embedded as web/js/modelhub_data.js); each field there carries its
 * source file and a status (VERIFIED_PRIMARY, SECONDARY, UNVERIFIED). This file holds structure, rules and logic, not provider facts.
 *
 * No network code of any kind: the page makes no request. No write to storage, cookies, the address or history, and no console
 * output: a test reads this file to prove it. The only storage access is one read of the simulation's credit state, and nothing is written back.
 *
 * Pure functions run under Node for the tests. The page controller (initPage) needs a DOM.
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchModelHub = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const SCHEMA = "genoarch-model-hub";
  const SCHEMA_VERSION = "1.0";
  const STATUSES = ["VERIFIED_PRIMARY", "SECONDARY", "UNVERIFIED"];
  const DOOR_IDS = ["runs_here", "your_key", "elsewhere", "not_offered"];
  const MATRIX_IDS = ["cellgemma_e4b", "alphagenome2_api", "alphafold_server", "medgemma2", "antigravity_science"];
  const NOT_CONNECTED = "NOT CONNECTED";
  const ENTRY_FIELDS = ["name", "job", "gate_state", "licence_short", "who_pays", "whose_terms", "who_may_use", "for_use", "not_for", "licence_text",
    "registry", "date_read", "sent", "never_sent", "provider_limits", "release_note", "status_line"];
  const ENTRY_LISTS = ["rules", "researcher_steps", "owner_only"];
  const ENTRY_OPTIONAL = ["gated_weights", "no_pooling", "no_proxy_rule"];

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Data schema validator. A field is {text, source, status}; a link is {label, url, source, status}.

  function isObj(x) { return x !== null && typeof x === "object" && !Array.isArray(x); }
  function isStr(x) { return typeof x === "string" && x.trim().length > 0; }

  function checkField(f, path, files, errors, isLink) {
    if (!isObj(f)) { errors.push(path + ": not an object"); return; }
    if (isLink) {
      if (!isStr(f.label)) errors.push(path + ": link without a label");
      if (!isStr(f.url) || !/^https:\/\/[a-z0-9.-]+\/[A-Za-z0-9._~\/-]*$/i.test(f.url)) errors.push(path + ": link address must be https with no query string or fragment");
    } else if (!isStr(f.text)) errors.push(path + ": text missing or empty");
    if (!isStr(f.source)) errors.push(path + ": source missing");
    else if (!files.some(function (p) { return f.source.indexOf(p) === 0; })) errors.push(path + ": source does not start with a listed source file");
    if (STATUSES.indexOf(f.status) < 0) errors.push(path + ": status is not one of " + STATUSES.join(", "));
  }

  function walk(node, path, files, errors, counter) {
    if (Array.isArray(node)) { node.forEach(function (x, i) { walk(x, path + "[" + i + "]", files, errors, counter); }); return; }
    if (!isObj(node)) return;
    const looksField = "status" in node || "source" in node || typeof node.text === "string";
    if (looksField) {
      counter.fields += 1;
      checkField(node, path, files, errors, "url" in node);
      return;
    }
    Object.keys(node).forEach(function (k) { walk(node[k], path ? path + "." + k : k, files, errors, counter); });
  }

  function validateData(data) {
    const errors = [];
    const counter = { fields: 0 };
    if (!isObj(data)) return { ok: false, errors: ["data is not an object"], fields: 0 };
    if (data.schema !== SCHEMA) errors.push("schema must be " + SCHEMA);
    if (data.schema_version !== SCHEMA_VERSION) errors.push("schema_version must be " + SCHEMA_VERSION);
    if (JSON.stringify(data.statuses) !== JSON.stringify(STATUSES)) errors.push("statuses must list " + STATUSES.join(", "));
    const files = Array.isArray(data.source_files) ? data.source_files.filter(isStr) : [];
    if (!files.length) errors.push("source_files must list the plan files");
    ["page", "byok", "run_plan", "credits", "stamp", "states", "afs"].forEach(function (k) { if (!isObj(data[k])) errors.push(k + " missing"); });
    if (isObj(data.credits) && !(isObj(data.credits.can_pay) && ["promo", "free", "purchased"].every(function (k) { return isObj(data.credits.can_pay[k]); }))) errors.push("credits.can_pay must hold promo, free and purchased");
    if (!Array.isArray(data.doors) || data.doors.map(function (d) { return d && d.id; }).join() !== DOOR_IDS.join()) errors.push("doors must be " + DOOR_IDS.join(", ") + " in this order");
    const entries = Array.isArray(data.entries) ? data.entries : [];
    if (!entries.length) errors.push("entries missing");
    const seen = {};
    entries.forEach(function (e, i) {
      const p = "entries[" + i + "]";
      if (!isObj(e)) { errors.push(p + ": not an object"); return; }
      if (!/^[a-z0-9_]+$/.test(e.id || "")) errors.push(p + ": bad id");
      if (seen[e.id]) errors.push(p + ": duplicate id " + e.id);
      seen[e.id] = true;
      if (DOOR_IDS.indexOf(e.door) < 0) errors.push(p + ": door is not one of " + DOOR_IDS.join(", "));
      if (e.connected !== false) errors.push(p + ": connected must be false in this release");
      if (typeof e.matrix !== "boolean") errors.push(p + ": matrix must be true or false");
      ENTRY_FIELDS.forEach(function (k) { if (!isObj(e[k])) errors.push(p + "." + k + ": missing"); });
      ENTRY_LISTS.forEach(function (k) { if (!Array.isArray(e[k])) errors.push(p + "." + k + ": must be a list"); });
      ENTRY_OPTIONAL.forEach(function (k) { if (!(k in e)) errors.push(p + "." + k + ": must be present, a field or null"); });
      if (!Array.isArray(e.links)) errors.push(p + ".links: must be a list");
      if (isObj(e.status_line) && String(e.status_line.text).indexOf(NOT_CONNECTED) !== 0) errors.push(p + ".status_line: must start with " + NOT_CONNECTED);
    });
    const matrix = entries.filter(function (e) { return e && e.matrix; }).map(function (e) { return e.id; }).sort().join();
    if (matrix !== MATRIX_IDS.slice().sort().join()) errors.push("the five matrix entries must be " + MATRIX_IDS.join(", "));
    walk(data, "", files, errors, counter);
    return { ok: errors.length === 0, errors: errors, fields: counter.fields };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Views of the data (no DOM).

  function entryById(data, id) { return data.entries.filter(function (e) { return e.id === id; })[0] || null; }
  function doorOf(data, id) { return data.doors.filter(function (d) { return d.id === id; })[0] || null; }

  function hubModel(data) {
    return data.doors.map(function (door) {
      return {
        door: { id: door.id, label: door.label.text, caption: door.caption },
        rows: data.entries.filter(function (e) { return e.door === door.id; }).map(function (e) {
          return { id: e.id, name: e.name.text, job: e.job, gateState: e.gate_state, licence: e.licence_short, whoPays: e.who_pays,
            inRelease: NOT_CONNECTED, href: "#card-" + e.id, matrix: e.matrix };
        })
      };
    });
  }

  function fieldItem(label, f) { return { kind: "fact", label: label, text: f.text, status: f.status, source: f.source }; }
  function emptyItem(label, text) { return { kind: "none", label: label, text: text }; }
  const NOTHING = "Nothing is recorded for this entry in the plan files.";

  /* The gate card of one entry, in the fixed order of UX02 section 3. Every section is always present. */
  function gateCardModel(entry, data) {
    const door = doorOf(data, entry.door);
    const sections = [];
    sections.push({ key: "where", title: "Where it runs and who pays", items: [
      { kind: "plain", label: "Door", text: door.label.text },
      fieldItem("Who pays", entry.who_pays), fieldItem("Whose terms", entry.whose_terms)] });
    sections.push({ key: "who", title: "Who may use it", items: [fieldItem("Who may use it", entry.who_may_use)] });
    sections.push({ key: "use", title: "What it is for and not for", items: [fieldItem("For", entry.for_use), fieldItem("Not for", entry.not_for)] });
    sections.push({ key: "licence", title: "Licence class", items: [fieldItem("Licence class", entry.licence_text), fieldItem("Registry", entry.registry),
      fieldItem("Date read", entry.date_read)] });
    sections.push({ key: "rules", title: "Rules that travel with results", items: entry.rules.length ? entry.rules.map(function (r) { return fieldItem("Rule", r); }) : [emptyItem("Rules", NOTHING)] });
    sections.push({ key: "sent", title: "What is sent and never sent", items: [fieldItem("Sent", entry.sent), fieldItem("Never sent", entry.never_sent)] });
    const steps = [];
    entry.researcher_steps.forEach(function (s) { steps.push(fieldItem("Your step", s)); });
    entry.owner_only.forEach(function (s) { steps.push(fieldItem("Owner only", s)); });
    sections.push({ key: "steps", title: "Steps only you can do", items: steps.length ? steps : [emptyItem("Steps", NOTHING)],
      note: "Each of these is your own act. Nothing on this page ticks, accepts or signs anything for you." });
    sections.push({ key: "gated", title: "Gated weights", items: [entry.gated_weights ? fieldItem("Gated weights", entry.gated_weights) : emptyItem("Gated weights", NOTHING)],
      note: "Accepting a provider's gate for a copy of the weights is done by the researcher, in their own account." });
    const pooling = [];
    if (entry.no_pooling) pooling.push(fieldItem("No pooling", entry.no_pooling));
    if (entry.no_proxy_rule) pooling.push(fieldItem("No proxy", entry.no_proxy_rule));
    sections.push({ key: "pooling", title: "No proxy and no pooling", items: pooling.length ? pooling : [emptyItem("No proxy and no pooling", NOTHING)] });
    sections.push({ key: "limits", title: "Provider limits", items: [fieldItem("Provider limits", entry.provider_limits), fieldItem("Release", entry.release_note)] });
    sections.push({ key: "links", title: "Link-outs", items: [fieldItem("Link-out rule", data.page.link_out_rule)], links: entry.links.map(function (l) {
      return { label: l.label, url: l.url, status: l.status, source: l.source };
    }) });
    return {
      id: entry.id, headingId: "card-" + entry.id + "-h", anchorId: "card-" + entry.id, title: entry.name.text,
      door: door.label.text, gateState: entry.gate_state.text, statusLine: entry.status_line.text, statusStatus: entry.status_line.status,
      ruo: data.page.ruo.text, sections: sections
    };
  }

  /* Every statement of a card with its status and source, for the sources disclosure and the tests. */
  function cardSources(card) {
    const out = [];
    card.sections.forEach(function (s) {
      s.items.forEach(function (it) { if (it.kind === "fact") out.push({ section: s.title, text: it.text, status: it.status, source: it.source }); });
      (s.links || []).forEach(function (l) { out.push({ section: s.title, text: l.label, status: l.status, source: l.source }); });
    });
    return out;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Keys: held in memory only. The store never returns a key, writes nowhere and logs nothing.

  function frag() { return Array.prototype.join.call(arguments, ""); }
  const CRED_PATTERNS = [
    new RegExp(frag("\\bhf", "_[A-Za-z0-9]{16,}")),
    new RegExp(frag("\\bgh[pousr]", "_[A-Za-z0-9]{16,}")),
    new RegExp(frag("\\bgithub", "_pat_[A-Za-z0-9_]{16,}")),
    new RegExp(frag("\\bs", "k-[A-Za-z0-9_-]{16,}")),
    new RegExp(frag("\\bAI", "za[A-Za-z0-9_-]{16,}")),
    new RegExp(frag("\\bAK", "IA[A-Z0-9]{12,}")),
    new RegExp(frag("\\bey", "J[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]{8,}\\.")),
    new RegExp(frag("\\bBea", "rer\\s+[A-Za-z0-9._~+/-]{16,}"), "i")
  ];
  function looksLikeCredential(text) {
    const s = String(text);
    return CRED_PATTERNS.some(function (rx) { return rx.test(s); });
  }

  const REDACTED = "[key removed]";

  function createKeyStore(opts) {
    opts = opts || {};
    const now = typeof opts.now === "function" ? opts.now : function () { return Date.now(); };
    const idleMs = (opts.idleMinutes || 60) * 60000;
    const warnMs = (opts.warnMinutes || 5) * 60000;
    const held = {};   // provider -> {key, addedAt, lastActive, uses, warned}; module-private, never exposed

    function hold(provider, key) {
      if (!isStr(provider)) return { ok: false, reason: "no_provider" };
      const k = typeof key === "string" ? key.trim() : "";
      if (!k) return { ok: false, reason: "empty" };
      const t = now();
      held[provider] = { key: k, addedAt: t, lastActive: t, uses: 0, warned: false };
      return { ok: true };
    }
    function has(provider) { return Object.prototype.hasOwnProperty.call(held, provider); }
    function status(provider) {
      if (!has(provider)) return { held: false };
      const h = held[provider];
      return { held: true, addedAt: h.addedAt, uses: h.uses, expiresAt: h.lastActive + idleMs };
    }
    function remove(provider) { if (has(provider)) { delete held[provider]; return true; } return false; }
    function clear() { Object.keys(held).forEach(function (p) { delete held[p]; }); }
    function extend(provider) {
      if (!has(provider)) return false;
      held[provider].lastActive = now();
      held[provider].warned = false;
      return true;
    }
    function tick() {
      const t = now(), events = [];
      Object.keys(held).forEach(function (p) {
        const h = held[p], left = h.lastActive + idleMs - t;
        if (left <= 0) { delete held[p]; events.push({ type: "expired", provider: p }); }
        else if (left <= warnMs && !h.warned) { h.warned = true; events.push({ type: "warn", provider: p, minutesLeft: Math.ceil(left / 60000) }); }
      });
      return events;
    }
    /* Replace every held key, and anything shaped like a credential, in a message. */
    function redact(text) {
      let s = String(text === undefined || text === null ? "" : text);
      Object.keys(held).forEach(function (p) { s = s.split(held[p].key).join(REDACTED); });
      CRED_PATTERNS.forEach(function (rx) { s = s.replace(new RegExp(rx.source, rx.flags + "g"), REDACTED); });
      return s;
    }
    function count() { return Object.keys(held).length; }
    return Object.freeze({ hold: hold, has: has, status: status, remove: remove, clear: clear, extend: extend, tick: tick, redact: redact, count: count });
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Why the run button is off. The first reason is always the release itself.

  const TERM_ID = /^[A-Z][A-Z0-9_]*:\d+$/;
  function runDisabledReasons(ctx, data) {
    const r = data.run_plan.reasons;
    const reasons = [{ code: "no_backend", text: data.run_plan.r1_reason.text }];
    if (!ctx || !ctx.caseLoaded) reasons.push({ code: "no_case", text: r.no_case.text });
    if (!ctx || !ctx.keyHeld) reasons.push({ code: "no_key", text: r.no_key.text });
    if (!ctx || !TERM_ID.test(String(ctx.tissue || "").trim())) reasons.push({ code: "no_tissue", text: r.no_tissue.text });
    if (!ctx || !TERM_ID.test(String(ctx.cell || "").trim())) reasons.push({ code: "no_cell", text: r.no_cell.text });
    return { disabled: true, reasons: reasons };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Credits: a read-only view of the simulation's stored state (the SIM01 pages). Hidden when they have left nothing.

  function wholeNumber(x) { return typeof x === "number" && isFinite(x) && Math.floor(x) === x; }

  function readSimState(storage, key) {
    let raw = null;
    try { raw = storage ? storage.getItem(key) : null; } catch (e) { return { present: false, reason: "unreadable" }; }
    if (raw === null || raw === undefined) return { present: false, reason: "absent" };
    let S;
    try { S = JSON.parse(raw); } catch (e) { return { present: false, reason: "corrupt" }; }
    if (!isObj(S) || !isObj(S.ledger) || !isObj(S.ledger.heads) || !isObj(S.config)) return { present: false, reason: "unrecognised" };
    const sess = S.session;
    if (!isObj(sess) || !isStr(sess.workspace_id)) return { present: true, signedIn: false, billingEnabled: S.config.billing_enabled !== false };
    const ws = isObj(S.workspaces) ? S.workspaces[sess.workspace_id] : null;
    const bs = ws && ws.billing_subject;
    const head = isStr(bs) ? S.ledger.heads[bs] : null;
    const b = head && head.balance;
    if (!isObj(b) || !wholeNumber(b.promo) || !wholeNumber(b.free) || !wholeNumber(b.purchased)) return { present: false, reason: "unrecognised" };
    let heldTotal = 0;
    const holds = isObj(S.ledger.holds) ? S.ledger.holds : {};
    Object.keys(holds).forEach(function (k) {
      const h = holds[k];
      if (isObj(h) && h.billing_subject === bs && h.status === "open" && wholeNumber(h.total)) heldTotal += h.total;
    });
    return { present: true, signedIn: true, billingEnabled: S.config.billing_enabled !== false,
      balances: { promo: b.promo, free: b.free, purchased: b.purchased, total: b.promo + b.free + b.purchased }, held: heldTotal };
  }

  function fill(template, vars) {
    return String(template).replace(/\{(\w+)\}/g, function (m, k) { return k in vars ? String(vars[k]) : m; });
  }

  /* Hold arithmetic for one run of `units` variants at the example price. A step with non-commercial terms may draw promo and free credits only. */
  function creditPreview(sim, units, data) {
    if (!sim || !sim.present) return { state: "hidden" };
    if (!sim.signedIn) return { state: "signed_out", note: data.credits.signed_out.text };
    const n = Math.max(0, Math.floor(Number(units) || 0));
    const per = data.credits.example_price_per_variant;
    const hold = n * per;
    const b = sim.balances;
    const spendable = b.promo + b.free;
    const out = { state: "ready", units: n, perUnit: per, hold: hold, balances: b, held: sim.held, spendable: spendable,
      billingNote: sim.billingEnabled ? data.credits.billing_on.text : data.credits.billing_off.text, refusal: null, after: null };
    if (hold > b.total) {
      out.refusal = { code: "insufficient_credits", text: fill(data.credits.insufficient.text, { n: hold, m: b.total }) };
    } else if (hold > spendable) {
      const w6 = data.states.items.filter(function (i) { return i.id === "W6"; })[0];
      out.refusal = { code: "purchased_funding", text: fill(w6.text.text, { n: spendable }) };
    } else {
      const fromPromo = Math.min(b.promo, hold);
      out.after = { promo: b.promo - fromPromo, free: b.free - (hold - fromPromo), purchased: b.purchased };
    }
    return out;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // AlphaFold Server hand-off text. Plain text made in the page; nothing is sent, stored or opened.

  const AMINO = "ACDEFGHIKLMNPQRSTVWY";
  function prepareAfSheet(raw, afs) {
    const lines = String(raw === undefined || raw === null ? "" : raw).split(/\r?\n/).filter(function (l) { return l.trim().charAt(0) !== ">"; });
    const seq = lines.join("").replace(/\s+/g, "").toUpperCase();
    if (!seq) return { ok: false, reason: "empty", message: "Enter a sequence first. Nothing was prepared." };
    const bad = {};
    for (let i = 0; i < seq.length; i++) { if (AMINO.indexOf(seq.charAt(i)) < 0) bad[seq.charAt(i)] = true; }
    const badList = Object.keys(bad);
    if (badList.length) {
      return { ok: false, reason: "invalid", invalid: badList.sort(), message: "These characters are not one-letter amino-acid codes: " + badList.sort().join(" ") + ". Nothing was prepared." };
    }
    const limit = afs.token_limit;
    const sheet = [afs.sheet_header,
      "Entity 1: protein, 1 copy, " + seq.length + " residues",
      "Sequence: " + seq,
      "Estimated size: " + seq.length + " tokens (a lower bound) against the provider's limit of " + limit + " tokens a job."].join("\n");
    return { ok: true, sequence: seq, residues: seq.length, tokensLowerBound: seq.length, overLimit: seq.length > limit, sheet: sheet };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // DOM. Everything is built with createElement and textContent: no markup is ever assembled from data or from input.

  function h(doc, tag, attrs) {
    const el = doc.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (attrs[k] === false || attrs[k] === null || attrs[k] === undefined) return;
      if (k === "text") el.textContent = attrs[k]; else el.setAttribute(k, attrs[k] === true ? "" : String(attrs[k]));
    });
    for (let i = 3; i < arguments.length; i++) append(doc, el, arguments[i]);
    return el;
  }

  function append(doc, el, c) {
    if (c === null || c === undefined || c === false) return;
    if (Array.isArray(c)) { c.forEach(function (x) { append(doc, el, x); }); return; }
    el.appendChild(typeof c === "string" ? doc.createTextNode(c) : c);
  }

  function tag(doc, status) { return h(doc, "span", { class: "mh-tag", "data-status": status, text: "[" + status + "]" }); }

  function factPara(doc, label, it) {
    return h(doc, "p", { class: "mh-fact" }, h(doc, "span", { class: "mh-label", text: label + ": " }), h(doc, "span", { text: it.text }), " ", tag(doc, it.status));
  }

  function renderCard(doc, card) {
    const sec = h(doc, "section", { class: "mh-card", id: card.anchorId, "aria-labelledby": card.headingId });
    sec.appendChild(h(doc, "h3", { id: card.headingId, tabindex: "-1", text: card.title }));
    sec.appendChild(h(doc, "p", { class: "mh-state" }, h(doc, "span", { class: "mh-label", text: "Gate state: " }), card.gateState));
    sec.appendChild(h(doc, "p", { class: "mh-status", role: "note", "data-connected": "false" }, h(doc, "strong", { text: card.statusLine })));
    sec.appendChild(h(doc, "p", { class: "mh-ruo", text: card.ruo }));
    card.sections.forEach(function (s) {
      const g = h(doc, "div", { class: "mh-sec", "data-section": s.key });
      g.appendChild(h(doc, "h4", { text: s.title }));
      if (s.note) g.appendChild(h(doc, "p", { class: "mh-note", text: s.note }));
      s.items.forEach(function (it) {
        if (it.kind === "fact") g.appendChild(factPara(doc, it.label, it));
        else if (it.kind === "plain") g.appendChild(h(doc, "p", { class: "mh-fact" }, h(doc, "span", { class: "mh-label", text: it.label + ": " }), it.text));
        else g.appendChild(h(doc, "p", { class: "mh-fact mh-none", text: it.text }));
      });
      if (s.links && s.links.length) {
        const ul = h(doc, "ul", { class: "mh-links" });
        s.links.forEach(function (l) {
          ul.appendChild(h(doc, "li", null, h(doc, "a", { href: l.url, rel: "noopener noreferrer", "data-linkout": "true", text: l.label }), " ", tag(doc, l.status)));
        });
        g.appendChild(ul);
      }
      sec.appendChild(g);
    });
    const det = h(doc, "details", { class: "mh-details" }, h(doc, "summary", { text: "Sources and statuses for this card" }));
    const tbl = h(doc, "table", { class: "mh-table" }, h(doc, "caption", { text: "Statements on this card, with status and source file" }));
    tbl.appendChild(h(doc, "thead", null, h(doc, "tr", null, h(doc, "th", { scope: "col", text: "Section" }), h(doc, "th", { scope: "col", text: "Statement" }),
      h(doc, "th", { scope: "col", text: "Status" }), h(doc, "th", { scope: "col", text: "Source" }))));
    const tb = h(doc, "tbody");
    cardSources(card).forEach(function (r) {
      tb.appendChild(h(doc, "tr", null, h(doc, "th", { scope: "row", text: r.section }), h(doc, "td", { text: r.text }), h(doc, "td", { text: r.status }), h(doc, "td", { class: "mh-src", text: r.source })));
    });
    tbl.appendChild(tb);
    det.appendChild(scrollBox(doc, tbl, card.title));
    sec.appendChild(det);
    sec.appendChild(h(doc, "p", { class: "mh-back" }, h(doc, "a", { href: "#mh-hub-h", text: "Back to the list of models and services" })));
    return sec;
  }

  /* A table that scrolls sideways on a narrow screen sits in a box that the keyboard can reach and a screen reader can name (WCAG 2.1.1, 1.4.10; axe
     scrollable-region-focusable). The box takes its name from the caption, as the tables of the Analyze page do; the owner (a card's title) is added
     where the same caption repeats, so that no two regions share a name. */
  function scrollBox(doc, table, owner) {
    const cap = table.querySelector("caption");
    const name = (cap ? cap.textContent : "Table") + (owner ? " (" + owner + ")" : "");
    return h(doc, "div", { class: "mh-scroll", tabindex: "0", role: "region", "aria-label": name }, table);
  }

  /* A table cell: the text, and the word UNVERIFIED in a tag when the field is. */
  function cell(doc, f) { return h(doc, "td", null, f.text, f.status === "UNVERIFIED" ? [" ", tag(doc, f.status)] : null); }

  function renderHub(doc, data) {
    const wrap = h(doc, "div", { class: "mh-hub" });
    hubModel(data).forEach(function (z) {
      const hid = "mh-zone-" + z.door.id;
      const s = h(doc, "section", { class: "mh-zone", "aria-labelledby": hid });
      s.appendChild(h(doc, "h3", { id: hid, text: z.door.label }));
      if (!z.rows.length) { s.appendChild(h(doc, "p", { text: "Nothing here yet." })); wrap.appendChild(s); return; }
      const t = h(doc, "table", { class: "mh-table mh-hubtable" }, h(doc, "caption", { text: z.door.caption.text }));
      t.appendChild(h(doc, "thead", null, h(doc, "tr", null, ["Name", "Job", "Gate state", "Licence", "Who pays", "In this release"].map(function (c) { return h(doc, "th", { scope: "col", text: c }); }))));
      const tb = h(doc, "tbody");
      z.rows.forEach(function (r) {
        tb.appendChild(h(doc, "tr", { "data-entry": r.id },
          h(doc, "th", { scope: "row" }, h(doc, "a", { href: r.href, text: r.name })),
          cell(doc, r.job), cell(doc, r.gateState), cell(doc, r.licence), cell(doc, r.whoPays), h(doc, "td", { class: "mh-nc", text: r.inRelease })));
      });
      t.appendChild(tb);
      s.appendChild(scrollBox(doc, t));
      wrap.appendChild(s);
    });
    return wrap;
  }

  function stampSection(doc, data) {
    const st = data.stamp;
    const s = h(doc, "section", { class: "mh-section", id: "mh-stamp", "aria-labelledby": "mh-stamp-h" });
    s.appendChild(h(doc, "h2", { id: "mh-stamp-h", text: st.title.text }));
    s.appendChild(factPara(doc, "About this example", st.intro));
    s.appendChild(h(doc, "p", { class: "mh-stampline", "data-empty": "true" }, h(doc, "span", { class: "mh-label", text: "Stamp line: " }), st.line_example.text));
    const t = h(doc, "table", { class: "mh-table" }, h(doc, "caption", { text: "Provenance stamp fields, rule and an empty example value" }));
    t.appendChild(h(doc, "thead", null, h(doc, "tr", null, ["On screen", "Adapter field", "Rule", "Example value"].map(function (c) { return h(doc, "th", { scope: "col", text: c }); }))));
    const tb = h(doc, "tbody");
    st.rows.forEach(function (r) {
      tb.appendChild(h(doc, "tr", null, h(doc, "th", { scope: "row", text: r.field.text }), h(doc, "td", { class: "mh-mono", text: r.adapter }),
        h(doc, "td", null, r.rule.text, " ", tag(doc, r.rule.status)), h(doc, "td", { class: "mh-empty", text: st.empty_value })));
    });
    t.appendChild(tb);
    s.appendChild(scrollBox(doc, t));
    return s;
  }

  function statesSection(doc, data) {
    const st = data.states;
    const s = h(doc, "section", { class: "mh-section", id: "mh-states", "aria-labelledby": "mh-states-h" });
    s.appendChild(h(doc, "h2", { id: "mh-states-h", text: st.title.text }));
    s.appendChild(factPara(doc, "About this wording", st.intro));
    st.items.forEach(function (it) {
      const a = h(doc, "article", { class: "mh-msg", "data-state": it.id, "aria-labelledby": "mh-msg-" + it.id });
      a.appendChild(h(doc, "h3", { id: "mh-msg-" + it.id, text: it.id + ": " + it.label }));
      a.appendChild(h(doc, "p", { class: "mh-fact" }, it.text.text, " ", tag(doc, it.text.status)));
      if (it.does_not_mean) a.appendChild(h(doc, "p", { class: "mh-fact" }, h(doc, "span", { class: "mh-label", text: "What this does not mean: " }), it.does_not_mean.text, " ", tag(doc, it.does_not_mean.status)));
      (it.would_change || []).forEach(function (w) { a.appendChild(h(doc, "p", { class: "mh-fact" }, h(doc, "span", { class: "mh-label", text: "What would change it: " }), w.text, " ", tag(doc, w.status))); });
      a.appendChild(h(doc, "details", { class: "mh-details" }, h(doc, "summary", { text: "Technical wording" }), h(doc, "p", { class: "mh-mono", text: "code: " + it.code + "; source: " + it.text.source })));
      s.appendChild(a);
    });
    s.appendChild(factPara(doc, "Never", st.never));
    return s;
  }

  /* The page. env: {win, storage, now, setInterval, clearInterval}; each has a default taken from the window. */
  function initPage(doc, data, env) {
    env = env || {};
    const win = env.win || doc.defaultView || root;
    const storage = "storage" in env ? env.storage : (function () { try { return win.localStorage; } catch (e) { return null; } })();
    const now = env.now || function () { return Date.now(); };
    const setTick = env.setInterval || (win.setInterval ? win.setInterval.bind(win) : null);
    const clearTick = env.clearInterval || (win.clearInterval ? win.clearInterval.bind(win) : null);
    const v = validateData(data);
    const main = doc.getElementById("mh-main");
    if (!v.ok) {
      main.appendChild(h(doc, "p", { class: "status error", role: "alert", text: "The data file for this page is not valid, so nothing is shown. First problem: " + v.errors[0] }));
      return { ok: false, errors: v.errors };
    }
    const store = createKeyStore({ now: now, idleMinutes: data.byok.idle_minutes, warnMinutes: data.byok.idle_warn_minutes });
    const provider = data.byok.provider_model;
    const live = doc.getElementById("mh-live");
    function say(text) { live.textContent = ""; live.textContent = store.redact(text); }
    function field(id) { return doc.getElementById(id); }

    const body = field("mh-body");
    body.textContent = "";
    body.appendChild(h(doc, "h1", { id: "mh-hub-h", tabindex: "-1", text: data.page.title.text }));
    body.appendChild(h(doc, "p", { class: "mh-ruo", id: "mh-ruo", text: data.page.ruo.text }));
    body.appendChild(h(doc, "p", { class: "mh-banner", role: "note", id: "mh-preview", text: data.page.preview.text }));
    body.appendChild(h(doc, "p", { class: "meta", text: data.page.snapshot.text }));
    body.appendChild(h(doc, "p", { class: "mh-fact", id: "mh-today", text: data.page.what_today.text }));
    body.appendChild(h(doc, "nav", { "aria-label": "On this page", class: "mh-toc" }, h(doc, "ul", null,
      [["#mh-zones-h", "List of models and services"], ["#mh-cards-h", "Gate cards"], ["#mh-key-h", "Hold a key in this tab"], ["#mh-run-h", "Plan the run"],
        ["#mh-afs-h", "AlphaFold Server link-out"], ["#mh-stamp-h", "Provenance stamp"], ["#mh-states-h", "Abstained and unavailable states"], ["#mh-gaps-h", "What this preview does not settle"]]
        .map(function (p) { return h(doc, "li", null, h(doc, "a", { href: p[0], text: p[1] })); }))));

    // legend of statuses
    const leg = h(doc, "section", { class: "mh-section", "aria-labelledby": "mh-legend-h" }, h(doc, "h2", { id: "mh-legend-h", text: "What the tags mean" }),
      h(doc, "p", { text: data.page.status_legend_intro.text }));
    const dl = h(doc, "dl", { class: "mh-legend" });
    STATUSES.forEach(function (k) { dl.appendChild(h(doc, "dt", null, tag(doc, k))); dl.appendChild(h(doc, "dd", { text: data.page.status_meaning[k].text })); });
    leg.appendChild(dl);
    body.appendChild(leg);

    // hub and cards
    const zones = h(doc, "section", { class: "mh-section", "aria-labelledby": "mh-zones-h" }, h(doc, "h2", { id: "mh-zones-h", text: "Models and services, by door" }), renderHub(doc, data));
    body.appendChild(zones);
    const cards = h(doc, "section", { class: "mh-section", "aria-labelledby": "mh-cards-h" }, h(doc, "h2", { id: "mh-cards-h", text: "Gate cards" }));
    data.entries.forEach(function (e) { cards.appendChild(renderCard(doc, gateCardModel(e, data))); });
    body.appendChild(cards);

    // key panel
    const keySec = h(doc, "section", { class: "mh-section", id: "mh-key", "aria-labelledby": "mh-key-h" });
    keySec.appendChild(h(doc, "h2", { id: "mh-key-h", text: data.byok.title.text }));
    keySec.appendChild(h(doc, "p", { class: "mh-ruo", text: data.page.ruo.text }));
    keySec.appendChild(h(doc, "p", { class: "mh-banner", role: "note", id: "mh-key-r1" }, h(doc, "strong", { text: data.byok.r1_truth.text })));
    [data.byok.lead].concat(data.byok.bullets).concat([data.byok.planned, data.byok.personal, data.byok.placeholder_note, data.byok.idle_note]).forEach(function (f) { keySec.appendChild(factPara(doc, "Note", f)); });
    const keyArea = h(doc, "div", { id: "mh-key-area" });
    keySec.appendChild(keyArea);
    body.appendChild(keySec);

    function renderKeyArea(focus) {
      keyArea.textContent = "";
      const st = store.status(provider);
      if (!st.held) {
        const form = h(doc, "form", { id: "mh-key-form", novalidate: true, method: "post", autocomplete: "off" });
        form.appendChild(h(doc, "label", { for: "mh-key-input", text: data.byok.label.text }));
        const input = h(doc, "input", { id: "mh-key-input", type: "password", autocomplete: "off", spellcheck: "false", autocapitalize: "off", autocorrect: "off",
          "aria-describedby": "mh-key-help mh-key-error" });
        form.appendChild(input);
        form.appendChild(h(doc, "p", { id: "mh-key-help", class: "meta", text: data.byok.help.text }));
        form.appendChild(h(doc, "p", { id: "mh-key-error", class: "mh-error", role: "alert" }));
        const show = h(doc, "input", { id: "mh-key-show", type: "checkbox" });
        form.appendChild(h(doc, "p", null, show, " ", h(doc, "label", { for: "mh-key-show", text: "Show characters" })));
        form.appendChild(h(doc, "p", null, h(doc, "button", { type: "submit", id: "mh-key-hold", class: "mh-btn", text: "Use this key in this tab" })));
        show.addEventListener("change", function () { input.setAttribute("type", show.checked ? "text" : "password"); });
        form.addEventListener("submit", function (ev) {
          ev.preventDefault();
          const r = store.hold(provider, input.value);
          if (!r.ok) {
            const err = field("mh-key-error");
            err.textContent = data.byok.empty_error.text;
            input.setAttribute("aria-invalid", "true");
            input.focus();
            return;
          }
          input.value = "";
          renderKeyArea("held");
          say(fill(data.byok.held_live.text, { model: provider }));
          setupTicker();
          refreshRun();
        });
        keyArea.appendChild(form);
        if (focus === "input") input.focus();
      } else {
        const d = new Date(st.addedAt);
        const hh = ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2);
        const line = h(doc, "p", { id: "mh-key-held", class: "mh-held", tabindex: "-1", text: fill(data.byok.held_template.text, { model: provider, time: hh, n: st.uses }) });
        keyArea.appendChild(line);
        keyArea.appendChild(h(doc, "p", null,
          h(doc, "button", { type: "button", id: "mh-key-extend", class: "mh-btn", text: "Extend by " + data.byok.idle_minutes + " minutes" }), " ",
          h(doc, "button", { type: "button", id: "mh-key-remove", class: "mh-btn", text: "Remove key" })));
        field("mh-key-extend").addEventListener("click", function () { store.extend(provider); say("The key will be kept for " + data.byok.idle_minutes + " more minutes."); });
        field("mh-key-remove").addEventListener("click", function () { store.remove(provider); renderKeyArea("input"); say(data.byok.removed_live.text); setupTicker(); refreshRun(); });
        if (focus === "held") line.focus();
      }
    }

    let ticker = null;
    function setupTicker() {
      if (ticker !== null && clearTick) { clearTick(ticker); ticker = null; }
      if (store.count() > 0 && setTick) {
        ticker = setTick(function () {
          store.tick().forEach(function (ev) {
            if (ev.type === "warn") say(data.byok.idle_warning.text);
            else { renderKeyArea("input"); say(data.byok.idle_expired.text); refreshRun(); }
          });
          if (store.count() === 0 && ticker !== null && clearTick) { clearTick(ticker); ticker = null; }
        }, 30000);
      }
    }

    // run plan and credits
    const run = h(doc, "section", { class: "mh-section", id: "mh-run", "aria-labelledby": "mh-run-h" });
    run.appendChild(h(doc, "h2", { id: "mh-run-h", text: data.run_plan.title.text }));
    run.appendChild(h(doc, "p", { class: "mh-ruo", text: data.page.ruo.text }));
    const rt = h(doc, "table", { class: "mh-table" }, h(doc, "caption", { text: "Steps in a run, and what each would cost or send" }));
    rt.appendChild(h(doc, "thead", null, h(doc, "tr", null, data.run_plan.columns.map(function (c) { return h(doc, "th", { scope: "col", text: c }); }))));
    const rb = h(doc, "tbody");
    data.run_plan.rows.forEach(function (r) {
      rb.appendChild(h(doc, "tr", null, h(doc, "th", { scope: "row", text: r.step.text }), h(doc, "td", { text: r.engine.text }),
        h(doc, "td", null, r.paid_by.text, " ", tag(doc, r.paid_by.status)), h(doc, "td", null, r.per_unit.text, " ", tag(doc, r.per_unit.status)),
        h(doc, "td", null, r.leaves.text, " ", tag(doc, r.leaves.status)), h(doc, "td", null, r.limit.text, " ", tag(doc, r.limit.status))));
    });
    rt.appendChild(rb);
    run.appendChild(scrollBox(doc, rt));
    run.appendChild(factPara(doc, "Also", data.run_plan.not_offered_row));
    const fs = h(doc, "fieldset", { class: "mh-fieldset" }, h(doc, "legend", { text: "Regulatory effect: what a run would need (nothing is sent)" }));
    fs.appendChild(h(doc, "p", null, h(doc, "label", { for: "mh-units", text: data.run_plan.units_label }), " ",
      h(doc, "input", { id: "mh-units", type: "number", min: "1", max: String(data.credits.max_units), step: "1", value: String(data.credits.default_units), inputmode: "numeric", autocomplete: "off" })));
    fs.appendChild(h(doc, "p", null, h(doc, "label", { for: "mh-tissue", text: data.run_plan.tissue_label }), " ", h(doc, "input", { id: "mh-tissue", type: "text", autocomplete: "off", spellcheck: "false" })));
    fs.appendChild(h(doc, "p", null, h(doc, "label", { for: "mh-cell", text: data.run_plan.cell_label }), " ", h(doc, "input", { id: "mh-cell", type: "text", autocomplete: "off", spellcheck: "false" })));
    run.appendChild(fs);
    run.appendChild(h(doc, "p", { id: "mh-run-why-h", class: "mh-label", text: "Why the run button is off:" }));
    run.appendChild(h(doc, "ul", { id: "mh-run-why", "aria-labelledby": "mh-run-why-h" }));
    run.appendChild(h(doc, "p", null, h(doc, "button", { type: "button", id: "mh-run-go", class: "mh-btn", disabled: true, "aria-describedby": "mh-run-why", text: data.run_plan.button_label })));

    const credits = h(doc, "div", { id: "mh-credits", hidden: true, "aria-labelledby": "mh-credits-h", role: "group" });
    run.appendChild(credits);
    body.appendChild(run);

    function refreshRun() {
      const ctx = { caseLoaded: false, keyHeld: store.has(provider), tissue: field("mh-tissue").value, cell: field("mh-cell").value };
      const res = runDisabledReasons(ctx, data);
      const ul = field("mh-run-why");
      ul.textContent = "";
      res.reasons.forEach(function (r) { ul.appendChild(h(doc, "li", { "data-reason": r.code, text: r.text })); });
      const btn = field("mh-run-go");
      btn.disabled = true;
    }

    function refreshCredits() {
      const sim = readSimState(storage, data.credits.sim_key);
      const units = field("mh-units").value;
      const pv = creditPreview(sim, units, data);
      credits.textContent = "";
      if (pv.state === "hidden") { credits.hidden = true; return pv; }
      credits.hidden = false;
      credits.appendChild(h(doc, "h3", { id: "mh-credits-h", text: data.credits.title.text }));
      credits.appendChild(h(doc, "p", { class: "mh-banner", role: "note", text: data.credits.banner.text }));
      credits.appendChild(factPara(doc, "About this section", data.credits.intro));
      if (pv.state === "signed_out") {
        credits.appendChild(h(doc, "p", { class: "mh-fact", id: "mh-credits-note", text: pv.note }));
      } else {
        const t = h(doc, "table", { class: "mh-table" }, h(doc, "caption", { text: "Simulated credit balances, spent in this order: promo, free, purchased" }));
        t.appendChild(h(doc, "thead", null, h(doc, "tr", null, ["Bucket", "Balance", "Can pay for"].map(function (c) { return h(doc, "th", { scope: "col", text: c }); }))));
        const tb = h(doc, "tbody");
        [["Promo", pv.balances.promo, data.credits.can_pay.promo.text], ["Free", pv.balances.free, data.credits.can_pay.free.text], ["Purchased", pv.balances.purchased, data.credits.can_pay.purchased.text]].forEach(function (r) {
          tb.appendChild(h(doc, "tr", null, h(doc, "th", { scope: "row", text: r[0] }), h(doc, "td", { text: String(r[1]) }), h(doc, "td", { text: r[2] })));
        });
        t.appendChild(tb);
        credits.appendChild(scrollBox(doc, t));
        credits.appendChild(h(doc, "p", { class: "mh-fact", id: "mh-credits-billing", text: pv.billingNote }));
        credits.appendChild(h(doc, "p", { class: "mh-fact", id: "mh-credits-hold" }, "Credits held at the start (the most this run can cost): ", h(doc, "strong", { text: String(pv.hold) }),
          " for " + pv.units + " variants at " + pv.perUnit + " credits each. ", tag(doc, "UNVERIFIED")));
        credits.appendChild(h(doc, "p", { class: "mh-fact", text: data.credits.example_price_note.text }));
        if (pv.refusal) credits.appendChild(h(doc, "p", { class: "mh-fact mh-refusal", id: "mh-credits-refusal", "data-code": pv.refusal.code, text: pv.refusal.text }));
        else credits.appendChild(h(doc, "p", { class: "mh-fact", id: "mh-credits-after", text: "Balance after the hold: promo " + pv.after.promo + ", free " + pv.after.free + ", purchased " + pv.after.purchased + "." }));
        credits.appendChild(factPara(doc, "Hold", data.credits.hold_note));
        credits.appendChild(factPara(doc, "Funding", data.credits.funding_rule));
      }
      credits.appendChild(h(doc, "p", null, h(doc, "button", { type: "button", id: "mh-credits-reread", class: "mh-btn", text: "Read the simulation again" })));
      field("mh-credits-reread").addEventListener("click", function () { refreshCredits(); say("Read the simulation again."); });
      return pv;
    }

    // AlphaFold Server card
    const afs = data.afs;
    const afsSec = h(doc, "section", { class: "mh-section", id: "mh-afs", "aria-labelledby": "mh-afs-h" });
    afsSec.appendChild(h(doc, "h2", { id: "mh-afs-h", text: afs.title.text }));
    afsSec.appendChild(h(doc, "p", { class: "mh-ruo", text: data.page.ruo.text }));
    afsSec.appendChild(factPara(doc, "What this does", afs.lead));
    afsSec.appendChild(factPara(doc, "Terms", afs.banner));
    afsSec.appendChild(factPara(doc, "Format", afs.format_note));
    afsSec.appendChild(h(doc, "p", null, h(doc, "label", { for: "mh-afs-seq", text: afs.sequence_label })));
    afsSec.appendChild(h(doc, "textarea", { id: "mh-afs-seq", rows: "4", cols: "60", spellcheck: "false", autocomplete: "off", "aria-describedby": "mh-afs-status" }));
    afsSec.appendChild(h(doc, "p", null,
      h(doc, "button", { type: "button", id: "mh-afs-example", class: "mh-btn", text: "Use the synthetic example" }), " ",
      h(doc, "button", { type: "button", id: "mh-afs-prepare", class: "mh-btn", text: "Prepare the text" })));
    afsSec.appendChild(factPara(doc, "Example", afs.example_note));
    afsSec.appendChild(h(doc, "p", { id: "mh-afs-status", class: "mh-fact", role: "status" }));
    afsSec.appendChild(h(doc, "p", null, h(doc, "label", { for: "mh-afs-out", text: "Prepared text (read only; copy it and paste it into the provider's page yourself)" })));
    afsSec.appendChild(h(doc, "textarea", { id: "mh-afs-out", rows: "6", cols: "60", readonly: true, spellcheck: "false" }));
    afsSec.appendChild(h(doc, "p", null, h(doc, "button", { type: "button", id: "mh-afs-copy", class: "mh-btn", text: "Copy the text" })));
    afsSec.appendChild(factPara(doc, "Size", afs.size_note));
    afsSec.appendChild(h(doc, "h3", { text: "Do it yourself" }));
    const ol = h(doc, "ol", { class: "mh-steps" });
    afs.steps.forEach(function (s) { ol.appendChild(h(doc, "li", null, s.text, " ", tag(doc, s.status))); });
    afsSec.appendChild(ol);
    const afEntry = entryById(data, "alphafold_server");
    const afLinks = h(doc, "ul", { class: "mh-links" });
    afEntry.links.forEach(function (l) { afLinks.appendChild(h(doc, "li", null, h(doc, "a", { href: l.url, rel: "noopener noreferrer", "data-linkout": "true", text: l.label }), " ", tag(doc, l.status))); });
    afsSec.appendChild(afLinks);
    afsSec.appendChild(factPara(doc, "Afterwards", afs.after));
    afsSec.appendChild(factPara(doc, "Cite", afs.abramson));
    body.appendChild(afsSec);

    body.appendChild(stampSection(doc, data));
    body.appendChild(statesSection(doc, data));

    const gaps = h(doc, "section", { class: "mh-section", id: "mh-gaps", "aria-labelledby": "mh-gaps-h" }, h(doc, "h2", { id: "mh-gaps-h", text: data.page.known_gaps_title.text }));
    const gl = h(doc, "ul");
    data.page.known_gaps.forEach(function (g) { gl.appendChild(h(doc, "li", null, g.text, " ", tag(doc, g.status))); });
    gaps.appendChild(gl);
    gaps.appendChild(h(doc, "p", { class: "meta", id: "mh-endorse", text: data.page.no_endorsement.text }));
    body.appendChild(gaps);

    // events
    field("mh-units").addEventListener("input", function () { refreshCredits(); });
    field("mh-tissue").addEventListener("input", refreshRun);
    field("mh-cell").addEventListener("input", refreshRun);
    field("mh-run-go").addEventListener("click", function (ev) { ev.preventDefault(); });
    const seqEl = field("mh-afs-seq"), outEl = field("mh-afs-out"), afStatus = field("mh-afs-status");
    field("mh-afs-example").addEventListener("click", function () { seqEl.value = afs.example_sequence; afStatus.textContent = "The synthetic example was put in the box."; });
    field("mh-afs-prepare").addEventListener("click", function () {
      const r = prepareAfSheet(seqEl.value, afs);
      if (!r.ok) { outEl.value = ""; afStatus.textContent = r.message; return; }
      outEl.value = r.sheet;
      afStatus.textContent = "Prepared text for " + r.residues + " residues. " + (r.overLimit ? afs.over_limit.text : "It is within the provider's per-job limit as far as this lower bound can tell.") + " Nothing was sent.";
    });
    field("mh-afs-copy").addEventListener("click", function () {
      if (!outEl.value) { afStatus.textContent = "Nothing to copy yet. Prepare the text first."; return; }
      const nav = win.navigator;
      if (nav && nav.clipboard && nav.clipboard.writeText) {
        nav.clipboard.writeText(outEl.value).then(function () { afStatus.textContent = "Copied. Paste it into the provider's page yourself."; },
          function () { outEl.focus(); outEl.select(); afStatus.textContent = "Could not copy automatically. The text is selected: copy it with your keyboard."; });
      } else { outEl.focus(); outEl.select(); afStatus.textContent = "The text is selected: copy it with your keyboard."; }
    });
    win.addEventListener("pagehide", function () { store.clear(); });

    renderKeyArea(null);
    refreshRun();
    refreshCredits();
    return { ok: true, store: store, refreshCredits: refreshCredits, refreshRun: refreshRun, renderKeyArea: renderKeyArea, say: say };
  }

  function boot() {
    const doc = root.document;
    if (!doc || !doc.getElementById("mh-main")) return null;
    if (!root.GenoarchModelHubData) return null;
    return initPage(doc, root.GenoarchModelHubData, { win: root });
  }
  if (typeof document !== "undefined" && root.document === document && !root.GenoarchModelHubNoBoot) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
  }

  return {
    SCHEMA: SCHEMA, SCHEMA_VERSION: SCHEMA_VERSION, STATUSES: STATUSES, DOOR_IDS: DOOR_IDS, MATRIX_IDS: MATRIX_IDS, NOT_CONNECTED: NOT_CONNECTED, REDACTED: REDACTED,
    validateData: validateData, hubModel: hubModel, gateCardModel: gateCardModel, cardSources: cardSources, entryById: entryById,
    createKeyStore: createKeyStore, looksLikeCredential: looksLikeCredential, runDisabledReasons: runDisabledReasons,
    readSimState: readSimState, creditPreview: creditPreview, prepareAfSheet: prepareAfSheet, fill: fill, initPage: initPage, renderCard: renderCard, renderHub: renderHub
  };
});
