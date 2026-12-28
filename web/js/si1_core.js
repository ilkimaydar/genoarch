/* Genoarch SI1 screens, shared core (IMP100, spec SI1 sections 2, 4.7, 4.10 and 5; tasks SI1-T01 and SI1-T02).
 *
 * Research use only. Every page that uses this file is a preview: it is connected to nothing, calls no server, holds no account, no credits and no real case,
 * and starts no step. Every case, number, date and hash on those pages is SYNTHETIC. The data of a screen is embedded in the page by a generated script, so the
 * page needs no request.
 *
 * Each visible string of a screen carries a source: a register message id (the text is the register's, word for word), a section of the SI1 spec, a wireframe of
 * the spec's examples, or PREVIEW (the few fixed preview sentences listed below). validateScreen refuses data that breaks a rule and names the place, never the
 * text. Text goes into the page with createTextNode and textContent only; there is no markup sink in this file. The pure functions run under Node for the tests.
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchSi1Core = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const SCHEMA = "genoarch-si1-screen";
  const SCHEMA_VERSION = "1.0";
  const RUO_LINE = "Research use only. Not a medical device. Not for diagnosis.";
  const SYNTHETIC_NOTICE = "SYNTHETIC, not a real person";
  const USABLE = ["LIVE", "SPECIFIED"];
  const WIREFRAMES = ["case_board", "abstained_card", "consent_gate", "asof_control", "evidence_drawer", "run_replay_diff"];
  const SCREEN_IDS = ["gate", "evidence", "asof", "runs", "plan", "review", "export", "account"];
  const CONTROL_KINDS = ["button", "action", "checkbox", "radio", "text", "select"];
  const FORBIDDEN_KEYS = ["__proto__", "constructor", "prototype"];

  // The only sentences of kind PREVIEW. They say what this page is and is not; nothing else on a screen is written for the preview.
  const PREVIEW = {
    banner: "Preview. This page is connected to nothing and calls no server. Every case, number, date and hash on it is synthetic.",
    footer: "Preview. Connected to nothing.",
    not_connected: "not connected",
    inert: "Nothing was recorded or started. This page is connected to nothing.",
    one_pair: "This preview holds a comparison for one pair of runs only.",
    noscript: "This page needs JavaScript: its content is read from data embedded in the page. It makes no network request. Research use only.",
    start_failed: "This page could not start: its embedded data failed its own check. Nothing was loaded. Research use only."
  };
  const PREVIEW_TEXTS = Object.keys(PREVIEW).map(function (k) { return PREVIEW[k]; });

  // Wording lint, a stand-in for the SL10 lint that SI1 section 5 item 7 reuses (it is not the production guard). A hit is a word that a screen must not print.
  // A sentence on the exact list below may carry the words, because it denies them (the fixed notice and the method card's own scope sentence).
  const LINT = [
    ["positive", /\bpositives?\b/i], ["negative", /\bnegatives?\b/i], ["ruled out", /\bruled[- ]out\b/i], ["healthy", /\bhealthy\b/i],
    ["diagnosis", /\bdiagnos(?:is|es|e|ed|ing|tic)\b/i], ["treatment", /\btreatments?\b|\btreat(?:s|ed|ing)? (?:the |a |an )?(?:patients?|disease|condition|person)\b/i], ["dose", /\b(?:doses?|dosage|dosing|mg|mcg)\b/i],
    ["patient-ready", /\bpatient[- ]ready\b/i], ["clinical", /\bclinical(?:ly)?\b/i], ["safe", /\bsafe(?:ly|ty)?\b/i],
    ["advice", /\b(?:you should|we recommend|advice|advise)\b/i], ["cure", /\bcure[sd]?\b/i], ["pathogenic", /\bpathogenic\b/i]
  ];
  const ALLOWED_SENTENCES = [RUO_LINE, "clinical diagnosis or treatment decisions", "This dossier states no efficacy, dosing, eligibility or treatment recommendation."];

  function isObj(x) { return x !== null && typeof x === "object" && !Array.isArray(x); }
  function isStr(x) { return typeof x === "string" && x.trim().length > 0; }
  function has(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }

  function lintText(text) {
    let t = String(text);
    ALLOWED_SENTENCES.forEach(function (s) { t = t.split(s).join(" "); t = t.split(s.charAt(0).toUpperCase() + s.slice(1)).join(" "); });
    return LINT.filter(function (r) { return r[1].test(t); }).map(function (r) { return r[0]; });
  }

  function sourceKind(src) {
    if (typeof src !== "string") return null;
    if (/^SI1-M\d{3}$/.test(src)) return "register";
    if (/^SI1 \d+(?:\.\d+)?$/.test(src)) return "spec";
    const m = /^SI1 wireframe ([a-z_]+)$/.exec(src);
    if (m && WIREFRAMES.indexOf(m[1]) >= 0) return "wireframe";
    if (src === "PREVIEW") return "preview";
    return null;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Templates: the register's text is the template. A {token} is filled only from the values a block gives; an unfilled token stays visible.

  function splitPlaceholders(text) {
    const out = [];
    let last = 0;
    String(text).replace(/\{[^{}]*\}/g, function (m, at) {
      if (at > last) out.push({ t: "text", v: text.slice(last, at) });
      out.push({ t: "ph", v: m, name: m.slice(1, -1) });
      last = at + m.length;
      return m;
    });
    if (last < text.length) out.push({ t: "text", v: text.slice(last) });
    return out;
  }

  function placeholderNames(text) {
    const names = [];
    splitPlaceholders(text).forEach(function (s) { if (s.t === "ph" && names.indexOf(s.name) < 0) names.push(s.name); });
    return names;
  }

  function fillSegments(text, values) {
    const vals = values || {};
    return splitPlaceholders(text).map(function (s) {
      if (s.t === "ph" && has(vals, s.name)) return { t: "syn", v: String(vals[s.name]), name: s.name };
      return s;
    });
  }

  function fillTemplate(text, values) {
    return fillSegments(text, values).map(function (s) { return s.v; }).join("");
  }

  function messageIndex(data) {
    const idx = {};
    (Array.isArray(data && data.messages) ? data.messages : []).forEach(function (m) { if (isObj(m) && isStr(m.id)) idx[m.id] = m; });
    return idx;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Validation. Closed vocabularies, no extra keys, no prototype keys, every string with a source, every message a usable register row.

  const BLOCK_KEYS = {
    text: ["type", "text", "source", "cls"], message: ["type", "message", "values"], kv: ["type", "items"], list: ["type", "items"],
    table: ["type", "id", "caption", "headers", "rows"], disclosure: ["type", "id", "summary", "blocks"], group: ["type", "id", "heading", "kind", "blocks"],
    control: ["type", "kind", "id", "name", "label", "legend", "hint", "options", "maxlength", "announce"], slot: ["type", "id", "label"]
  };

  // Calls fn(path, string) for every string leaf and reports a prototype key anywhere in the tree.
  function leaves(node, path, fn, errors) {
    if (Array.isArray(node)) { node.forEach(function (x, i) { leaves(x, path + "[" + i + "]", fn, errors); }); return; }
    if (isObj(node)) {
      Object.keys(node).forEach(function (k) { if (FORBIDDEN_KEYS.indexOf(k) >= 0) errors.push(path + ": key " + k + " is not allowed"); else leaves(node[k], path + "." + k, fn, errors); });
      return;
    }
    if (typeof node === "string") fn(path, node);
  }

  function checkKeys(o, allowed, path, errors) {
    Object.keys(o).forEach(function (k) {
      if (FORBIDDEN_KEYS.indexOf(k) >= 0) errors.push(path + ": key " + k + " is not allowed");
      else if (allowed.indexOf(k) < 0) errors.push(path + ": extra key " + k);
    });
  }

  function checkTextObj(t, path, errors) {
    if (!isObj(t)) { errors.push(path + ": not an object"); return; }
    checkKeys(t, ["text", "source", "cls"], path, errors);
    if (!isStr(t.text)) { errors.push(path + ": text missing or empty"); return; }
    const kind = sourceKind(t.source);
    if (!kind || kind === "register") errors.push(path + ": source is not a spec section, a wireframe or PREVIEW");
    if (kind === "preview" && PREVIEW_TEXTS.indexOf(t.text) < 0) errors.push(path + ": a PREVIEW text must be one of the fixed preview sentences");
    lintText(t.text).forEach(function (rule) { errors.push(path + ": wording rule " + rule); });
  }

  function checkMessageRef(b, path, idx, errors) {
    if (!isObj(b) || !isStr(b.message)) { errors.push(path + ": message id missing"); return; }
    checkKeys(b, ["type", "message", "values"], path, errors);
    const m = idx[b.message];
    if (!m) { errors.push(path + ": message " + b.message + " is not in the embedded register rows"); return; }
    const vals = isObj(b.values) ? b.values : {};
    const names = placeholderNames(m.text);
    names.filter(function (n) { return !has(vals, n); }).forEach(function () { errors.push(path + ": unfilled placeholder in " + m.id); });
    Object.keys(vals).filter(function (k) { return names.indexOf(k) < 0; }).forEach(function () { errors.push(path + ": a value is not a placeholder of " + m.id); });
    Object.keys(vals).forEach(function (k) { lintText(String(vals[k])).forEach(function (rule) { errors.push(path + ": wording rule " + rule + " in a value"); }); });
  }

  function checkCell(c, path, idx, errors) {
    if (isObj(c) && has(c, "message")) checkMessageRef(c, path, idx, errors); else checkTextObj(c, path, errors);
  }

  function checkBlocks(blocks, path, idx, errors, depth) {
    if (!Array.isArray(blocks) || !blocks.length) { errors.push(path + ": blocks missing or empty"); return; }
    if (depth > 4) { errors.push(path + ": nested too deep"); return; }
    blocks.forEach(function (b, i) {
      const p = path + "[" + i + "]";
      if (!isObj(b) || !has(BLOCK_KEYS, b.type)) { errors.push(p + ": unknown block type"); return; }
      checkKeys(b, BLOCK_KEYS[b.type], p, errors);
      if (b.type === "text") checkTextObj({ text: b.text, source: b.source }, p, errors);
      else if (b.type === "message") checkMessageRef(b, p, idx, errors);
      else if (b.type === "kv" || b.type === "list") {
        if (!Array.isArray(b.items) || !b.items.length) { errors.push(p + ": items missing"); return; }
        b.items.forEach(function (it, j) {
          if (b.type === "kv") { if (!isObj(it)) { errors.push(p + ".items[" + j + "]: not an object"); return; } checkKeys(it, ["label", "text"], p + ".items[" + j + "]", errors); checkTextObj(it.label, p + ".items[" + j + "].label", errors); checkCell(it.text, p + ".items[" + j + "].text", idx, errors); } else checkCell(it, p + ".items[" + j + "]", idx, errors);
        });
      } else if (b.type === "table") {
        if (!isStr(b.id)) errors.push(p + ": id missing");
        checkTextObj(b.caption, p + ".caption", errors);
        if (!Array.isArray(b.headers) || !b.headers.length) errors.push(p + ": headers missing"); else b.headers.forEach(function (x, j) { checkTextObj(x, p + ".headers[" + j + "]", errors); });
        if (!Array.isArray(b.rows) || !b.rows.length) { errors.push(p + ": rows missing"); return; }
        b.rows.forEach(function (r, j) {
          const cells = Array.isArray(r) ? r : (isObj(r) ? r.cells : null);
          if (isObj(r)) checkKeys(r, ["id", "cells", "differs"], p + ".rows[" + j + "]", errors);
          if (!Array.isArray(cells) || cells.length !== (b.headers || []).length) { errors.push(p + ".rows[" + j + "]: cells must match the headers"); return; }
          cells.forEach(function (c, k) { checkCell(c, p + ".rows[" + j + "][" + k + "]", idx, errors); });
        });
      } else if (b.type === "disclosure") { checkTextObj(b.summary, p + ".summary", errors); checkBlocks(b.blocks, p + ".blocks", idx, errors, depth + 1); }
      else if (b.type === "group") { checkTextObj(b.heading, p + ".heading", errors); checkBlocks(b.blocks, p + ".blocks", idx, errors, depth + 1); }
      else if (b.type === "slot") { if (!isStr(b.id)) errors.push(p + ": id missing"); if (b.label) checkTextObj(b.label, p + ".label", errors); }
      else if (b.type === "control") {
        if (CONTROL_KINDS.indexOf(b.kind) < 0) errors.push(p + ": control kind is not one of " + CONTROL_KINDS.join(", "));
        if (b.kind === "radio") { if (!isStr(b.name)) errors.push(p + ": radio name missing"); checkTextObj(b.legend, p + ".legend", errors); } else { if (!isStr(b.id)) errors.push(p + ": id missing"); checkTextObj(b.label, p + ".label", errors); }
        if (b.hint) checkTextObj(b.hint, p + ".hint", errors);
        if (b.announce) checkTextObj(b.announce, p + ".announce", errors);
        if (b.kind === "radio" || b.kind === "select") {
          if (!Array.isArray(b.options) || !b.options.length) errors.push(p + ": options missing");
          else if (b.options.filter(function (o) { return isObj(o) && o.checked === true; }).length > 1) errors.push(p + ": more than one option is declared checked");
          else b.options.forEach(function (o, j) { if (!isObj(o) || !isStr(o.id)) errors.push(p + ".options[" + j + "]: id missing"); else { checkKeys(o, ["id", "label", "detail", "checked"], p + ".options[" + j + "]", errors); if (has(o, "checked") && o.checked !== true) errors.push(p + ".options[" + j + "]: checked must be true or absent"); checkTextObj(o.label, p + ".options[" + j + "].label", errors); if (o.detail) checkTextObj(o.detail, p + ".options[" + j + "].detail", errors); } });
        }
      }
    });
  }

  function validateScreen(data) {
    const errors = [];
    if (!isObj(data)) return { ok: false, errors: ["data is not an object"] };
    checkKeys(data, ["schema", "schema_version", "synthetic_notice", "screen", "spec_screens", "tasks", "page", "sections", "messages", "messages_used", "extra"], "data", errors);
    if (data.schema !== SCHEMA) errors.push("schema must be " + SCHEMA);
    if (data.schema_version !== SCHEMA_VERSION) errors.push("schema_version must be " + SCHEMA_VERSION);
    if (data.synthetic_notice !== SYNTHETIC_NOTICE) errors.push("synthetic_notice must be the fixed notice line");
    if (SCREEN_IDS.indexOf(data.screen) < 0) errors.push("screen is not one of " + SCREEN_IDS.join(", "));
    const idx = messageIndex(data);
    const rows = Array.isArray(data.messages) ? data.messages : [];
    if (rows.length !== Object.keys(idx).length) errors.push("messages: duplicate or missing id");
    rows.forEach(function (m, i) {
      const p = "messages[" + i + "]";
      if (!isObj(m)) { errors.push(p + ": not an object"); return; }
      checkKeys(m, ["id", "code", "text", "status", "spec", "step"], p, errors);
      if (!/^SI1-M\d{3}$/.test(String(m.id))) errors.push(p + ": id is not SI1-Mnnn");
      if (USABLE.indexOf(m.status) < 0) errors.push(p + ": status must be one of " + USABLE.join(", ") + " to be used on a screen");
      if (!isStr(m.text)) errors.push(p + ": text missing");
      else lintText(m.text).forEach(function (rule) { errors.push(p + ": wording rule " + rule); });
    });
    const page = isObj(data.page) ? data.page : {};
    ["title", "ruo", "lede", "case"].forEach(function (k) { checkTextObj(page[k], "page." + k, errors); });
    if (isObj(page.ruo) && page.ruo.text !== RUO_LINE) errors.push("page.ruo must be the research-use-only line");
    if (has(data, "extra")) {
      const ek = isObj(data.extra) ? sourceKind(data.extra.source) : null;
      if (ek !== "spec" && ek !== "wireframe") errors.push("extra: needs a source that is a spec section or a wireframe");
      leaves(data.extra, "extra", function (path, s) { lintText(s).forEach(function (rule) { errors.push(path + ": wording rule " + rule); }); }, errors);
    }
    if (!Array.isArray(data.sections) || !data.sections.length) errors.push("sections missing");
    else data.sections.forEach(function (s, i) {
      const p = "sections[" + i + "]";
      if (!isObj(s) || !/^[a-z][a-z0-9-]*$/.test(String(s.id))) { errors.push(p + ": id must be lower-case words with hyphens"); return; }
      checkKeys(s, ["id", "heading", "blocks"], p, errors);
      checkTextObj(s.heading, p + ".heading", errors);
      checkBlocks(s.blocks, p + ".blocks", idx, errors, 0);
    });
    return { ok: errors.length === 0, errors: errors };
  }

  // Every {text, source} object and every embedded register row of a screen, in reading order; the tests use it to check sources and wording.
  function walkStrings(data) {
    const out = [];
    function visit(node, path) {
      if (Array.isArray(node)) { node.forEach(function (x, i) { visit(x, path + "[" + i + "]"); }); return; }
      if (!isObj(node)) return;
      if (isStr(node.text) && has(node, "source") && path.indexOf("messages") !== 0) out.push({ path: path, text: node.text, source: node.source });
      Object.keys(node).forEach(function (k) { if (k !== "values") visit(node[k], path ? path + "." + k : k); });
    }
    visit({ page: data.page, sections: data.sections, extra: data.extra }, "");
    return out;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // DOM

  function makeH(doc) {
    return function h(tag, attrs, kids) {
      const e = doc.createElement(tag);
      Object.keys(attrs || {}).forEach(function (k) {
        const v = attrs[k];
        if (v === false || v === null || v === undefined) return;
        if (k === "text") e.textContent = v; else e.setAttribute(k, v === true ? "" : String(v));
      });
      (kids || []).forEach(function (c) { if (c !== null && c !== undefined) e.appendChild(typeof c === "string" ? doc.createTextNode(c) : c); });
      return e;
    };
  }

  function statusNode(doc, text) {
    const p = doc.createElement("p");
    p.className = "s1-status";
    p.setAttribute("role", "status");
    p.textContent = text;
    return p;
  }

  function initScreen(doc, data, hooks) {
    const o = hooks || {};
    const body = doc.getElementById("s1-body");
    const live = doc.getElementById("s1-live");
    if (!body) return { ok: false, errors: ["no #s1-body"] };
    const check = validateScreen(data);
    if (!check.ok) { body.appendChild(statusNode(doc, PREVIEW.start_failed)); return { ok: false, errors: check.errors }; }
    const h = makeH(doc);
    const idx = messageIndex(data);
    const els = {};
    function say(msg) { if (!live) return; live.textContent = ""; live.textContent = msg; }
    const ctx = { doc: doc, h: h, data: data, idx: idx, els: els, say: say };

    function segmentsNode(tag, segs) {
      const e = h(tag);
      segs.forEach(function (s) { if (s.t === "text") e.appendChild(doc.createTextNode(s.v)); else e.appendChild(h("span", { class: s.t === "syn" ? "s1-syn" : "s1-ph", "data-name": s.name, text: s.v })); });
      return e;
    }
    function msgCell(c, tag) {
      const m = idx[c.message];
      const n = segmentsNode(tag || "span", fillSegments(m.text, c.values));
      n.setAttribute("data-message", m.id);
      return n;
    }
    function cell(c) { return has(c, "message") ? msgCell(c, "span") : h("span", { "data-source": sourceKind(c.source), text: c.text }); }
    function inertButton(label, id, announce) {
      const b = h("button", { type: "button", class: "s1-btn", "aria-disabled": "true", id: id ? "s1-" + id : false }, [label + " ", h("span", { class: "s1-nc", text: "(" + PREVIEW.not_connected + ")" })]);
      b.addEventListener("click", function (ev) { ev.preventDefault(); say(announce || PREVIEW.inert); });
      return b;
    }
    function scroller(label, child) { return h("div", { class: "s1-scroll", role: "region", "aria-label": label, tabindex: "0" }, [child]); }

    function renderBlock(parent, b) {
      if (b.type === "text") { parent.appendChild(h("p", { class: b.cls ? "s1-" + b.cls : false, "data-source": sourceKind(b.source), text: b.text })); return; }
      if (b.type === "message") {
        const m = idx[b.message];
        const wrap = h("div", { class: "s1-block" });
        const p = segmentsNode("p", fillSegments(m.text, b.values));
        p.setAttribute("data-message", m.id);
        wrap.appendChild(p);
        const names = Object.keys(b.values || {});
        wrap.appendChild(h("p", { class: "s1-note", text: "Register message " + m.id + (names.length ? ". Filled values (SYNTHETIC): " + names.join(", ") + "." : ", word for word.") }));
        parent.appendChild(wrap);
        return;
      }
      if (b.type === "kv") {
        const dl = h("dl", { class: "s1-kv" });
        b.items.forEach(function (it) { dl.appendChild(h("dt", { text: it.label.text })); dl.appendChild(h("dd", {}, [cell(it.text)])); });
        parent.appendChild(dl);
        return;
      }
      if (b.type === "list") { const ul = h("ul", { class: "s1-list" }); b.items.forEach(function (it) { ul.appendChild(h("li", {}, [cell(it)])); }); parent.appendChild(ul); return; }
      if (b.type === "table") {
        const t = h("table", { class: "s1-table", id: "s1-tbl-" + b.id }, [h("caption", { text: b.caption.text })]);
        t.appendChild(h("thead", {}, [h("tr", {}, b.headers.map(function (x) { return h("th", { scope: "col", text: x.text }); }))]));
        const tb = h("tbody");
        b.rows.forEach(function (r, j) {
          const cells = Array.isArray(r) ? r : r.cells;
          const tr = h("tr", { id: !Array.isArray(r) && r.id ? "s1-row-" + r.id : false, "data-differs": !Array.isArray(r) && r.differs ? "true" : false });
          cells.forEach(function (c, k) { tr.appendChild(h(k === 0 ? "th" : "td", k === 0 ? { scope: "row" } : {}, [cell(c)])); });
          tb.appendChild(tr);
          els["row:" + b.id + ":" + (Array.isArray(r) || !r.id ? j : r.id)] = tr;
        });
        t.appendChild(tb);
        els["table:" + b.id] = t;
        parent.appendChild(scroller(b.caption.text, t));
        return;
      }
      if (b.type === "disclosure") {
        const d = h("details", { class: "s1-details", id: b.id ? "s1-" + b.id : false }, [h("summary", { text: b.summary.text })]);
        b.blocks.forEach(function (x) { renderBlock(d, x); });
        parent.appendChild(d);
        return;
      }
      if (b.type === "group") {
        const g = h("section", { class: "s1-group", "data-kind": b.kind || false, id: b.id ? "s1-" + b.id : false, "aria-labelledby": b.id ? "s1-" + b.id + "-h" : false }, [h("h3", { id: b.id ? "s1-" + b.id + "-h" : false, text: b.heading.text })]);
        b.blocks.forEach(function (x) { renderBlock(g, x); });
        parent.appendChild(g);
        if (b.id) els["group:" + b.id] = g;
        return;
      }
      if (b.type === "slot") { const s = h("div", { class: "s1-slot", id: "s1-slot-" + b.id, role: "status", "aria-label": b.label ? b.label.text : false }); parent.appendChild(s); els["slot:" + b.id] = s; return; }
      if (b.type === "control") { parent.appendChild(controlNode(b)); }
    }

    function controlNode(b) {
      if (b.kind === "action") {
        // A button the screen script wires to a local, harmless step (open a panel, check a typed value). It is never a binding act: those are "button" kind and stay inert.
        const x = h("button", { type: "button", class: "s1-btn", id: "s1-" + b.id, text: b.label.text });
        els["control:" + b.id] = x;
        return h("div", { class: "s1-actions" }, [x]);
      }
      if (b.kind === "button") {
        const a = h("div", { class: "s1-actions" });
        const x = inertButton(b.label.text, b.id, b.announce ? b.announce.text : null);
        a.appendChild(x);
        els["control:" + b.id] = x;
        return a;
      }
      if (b.kind === "radio") {
        const fs = h("fieldset", { id: "s1-" + b.name }, [h("legend", { text: b.legend.text })]);
        if (b.hint) fs.appendChild(h("p", { class: "s1-note", text: b.hint.text }));
        els["radios:" + b.name] = [];
        b.options.forEach(function (op) {
          const id = "s1-" + b.name + "-" + op.id;
          const inp = h("input", { type: "radio", name: b.name, id: id, value: op.id, checked: op.checked === true ? "checked" : false });
          els["radios:" + b.name].push(inp);
          fs.appendChild(h("div", { class: "s1-choice" }, [inp, h("label", { for: id, text: op.label.text + (op.detail ? " " + op.detail.text : "") })]));
        });
        els["control:" + b.name] = fs;
        return fs;
      }
      const id = "s1-" + b.id;
      const field = h("div", { class: "s1-field" });
      let inp;
      if (b.kind === "checkbox") {
        inp = h("input", { type: "checkbox", id: id });
        field.className = "s1-choice";
        field.appendChild(inp);
        field.appendChild(h("label", { for: id, text: b.label.text }));
      } else if (b.kind === "select") {
        inp = h("select", { id: id }, [h("option", { value: "", text: "" })].concat(b.options.map(function (op) { return h("option", { value: op.id, text: op.label.text }); })));
        field.appendChild(h("label", { for: id, text: b.label.text }));
        field.appendChild(inp);
      } else {
        inp = h("input", { type: "text", id: id, autocomplete: "off", spellcheck: "false", maxlength: b.maxlength || 64 });
        field.appendChild(h("label", { for: id, text: b.label.text }));
        field.appendChild(inp);
      }
      if (b.hint) { const hid = id + "-hint"; field.appendChild(h("p", { class: "s1-note", id: hid, text: b.hint.text })); inp.setAttribute("aria-describedby", hid); }
      els["control:" + b.id] = inp;
      return field;
    }

    body.appendChild(h("section", { id: "s1-head", "aria-labelledby": "s1-title" }, [
      h("h1", { id: "s1-title", text: data.page.title.text }),
      h("p", { id: "s1-ruo", class: "s1-ruo", text: data.page.ruo.text }),
      h("p", { id: "s1-preview", class: "s1-banner", text: PREVIEW.banner }),
      h("p", { id: "s1-synthetic", class: "s1-synthetic", text: SYNTHETIC_NOTICE }),
      h("p", { class: "s1-lede", text: data.page.lede.text }),
      h("p", { class: "s1-note", text: data.page.case.text }),
      h("nav", { class: "s1-toc", "aria-label": "On this page" }, [h("ul", {}, data.sections.map(function (s) { return h("li", {}, [h("a", { href: "#s1-sec-" + s.id, text: s.heading.text })]); }))])
    ]));
    data.sections.forEach(function (s) {
      const sec = h("section", { id: "s1-sec-" + s.id, "aria-labelledby": "s1-sec-" + s.id + "-h", tabindex: "-1" }, [h("h2", { id: "s1-sec-" + s.id + "-h", text: s.heading.text })]);
      s.blocks.forEach(function (b) { renderBlock(sec, b); });
      body.appendChild(sec);
      els["section:" + s.id] = sec;
    });
    ctx.inertButton = inertButton;
    ctx.segmentsNode = segmentsNode;
    if (typeof o.afterRender === "function") {
      // A screen script that cannot wire its page (for example data that passed the shape check but not the script's own) leaves nothing half-built: the body holds the could-not-start sentence only.
      try { o.afterRender(ctx); } catch (err) {
        while (body.firstChild) body.removeChild(body.firstChild);
        body.appendChild(statusNode(doc, PREVIEW.start_failed));
        return { ok: false, errors: ["the screen script could not wire the page: " + String(err && err.message)] };
      }
    }
    say("Loaded. " + data.page.title.text + ". " + PREVIEW.footer);
    return { ok: true, errors: [], ctx: ctx, say: say };
  }

  // Start-up: the page script names its screen. A missing or unreadable data object writes the could-not-start sentence into the page (VER17 lesson V17-IMP35-001).
  function boot(name, hooks) {
    const doc = root.document;
    if (!doc) return null;
    const body = doc.getElementById("s1-body");
    if (!body) return null;
    const all = root.GenoarchSi1Data;
    const data = isObj(all) && has(all, name) ? all[name] : null;
    if (!isObj(data)) { body.appendChild(statusNode(doc, PREVIEW.start_failed)); return { ok: false, errors: ["no embedded data for " + name] }; }
    return initScreen(doc, data, hooks);
  }

  function autoBoot(name, hooks) {
    if (typeof document === "undefined" || root.document !== document || root.GenoarchSi1NoBoot) return;
    function go() { boot(name, hooks); }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
  }

  return {
    SCHEMA: SCHEMA, SCHEMA_VERSION: SCHEMA_VERSION, RUO_LINE: RUO_LINE, SYNTHETIC_NOTICE: SYNTHETIC_NOTICE, USABLE: USABLE, WIREFRAMES: WIREFRAMES, SCREEN_IDS: SCREEN_IDS,
    PREVIEW: PREVIEW, PREVIEW_TEXTS: PREVIEW_TEXTS, ALLOWED_SENTENCES: ALLOWED_SENTENCES, LINT_RULES: LINT.map(function (r) { return r[0]; }),
    lintText: lintText, sourceKind: sourceKind, splitPlaceholders: splitPlaceholders, placeholderNames: placeholderNames, fillSegments: fillSegments, fillTemplate: fillTemplate,
    messageIndex: messageIndex, validateScreen: validateScreen, walkStrings: walkStrings, initScreen: initScreen, boot: boot, autoBoot: autoBoot
  };
});
