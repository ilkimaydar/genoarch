/* Genoarch case board preview, release R1 (IMP35, spec SI1).
 *
 * Research use only. This page is connected to nothing: it calls no server, holds no account, no credits and no real case, and runs no step.
 * The case it shows (SYN-0001) is SYNTHETIC. Every sentence a visitor reads comes from web/js/board_data.js, which tests/js/make_board_data.py
 * builds from the SI1 message register (message text word for word), the roadmap data (step names and status) and labelled strings.
 *
 * No network code of any kind, no write to browser storage, cookies, the address or history, and no console output: a test reads this file to prove it.
 * Text goes into the page with createTextNode and textContent only. The pure functions run under Node for the tests; initPage needs a DOM.
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchBoard = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const SCHEMA = "genoarch-board";
  const SCHEMA_VERSION = "1.0";
  const STATUS_IDS = ["LIVE", "CHANGED", "SPECIFIED", "HELD", "NO_TEXT"];
  const USABLE_ON_A_CARD = ["LIVE", "SPECIFIED"];
  const STATE_IDS = ["not_run", "running", "done", "abstained", "blocked", "failed", "stale", "superseded"];
  const PART_ORDER = ["where", "banner", "verdict", "not_mean", "confidence", "evidence", "would_change", "method", "actions", "technical", "provenance"];
  const KV_PARTS = ["verdict", "not_mean", "confidence", "evidence", "would_change", "method"];
  const NOT_CONNECTED = "Not connected";
  const PLACEHOLDER = /\{[^{}]*\}/g;
  const NAMED = /^\{([A-Za-z_][A-Za-z0-9_]*)\}$/;
  const ID_RX = /^SI1-M\d{3}$/;

  function isObj(x) { return x !== null && typeof x === "object" && !Array.isArray(x); }
  function isStr(x) { return typeof x === "string" && x.trim().length > 0; }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Templates. The register's text is the template; {name} tokens are filled only from the values a card gives, and anything unfilled stays visible.

  function splitPlaceholders(text) {
    const out = [];
    let last = 0;
    String(text).replace(PLACEHOLDER, function (m, at) {
      if (at > last) out.push({ t: "text", v: text.slice(last, at) });
      out.push({ t: "ph", v: m });
      last = at + m.length;
      return m;
    });
    if (last < text.length) out.push({ t: "text", v: text.slice(last) });
    return out;
  }

  function fillSegments(text, values) {
    const vals = values || {};
    return splitPlaceholders(text).map(function (seg) {
      if (seg.t !== "ph") return seg;
      const m = NAMED.exec(seg.v);
      if (m && Object.prototype.hasOwnProperty.call(vals, m[1])) return { t: "syn", v: String(vals[m[1]]), name: m[1] };
      return seg;
    });
  }

  function fillTemplate(text, values) {
    return fillSegments(text, values).map(function (s) { return s.v; }).join("");
  }

  function placeholderNames(text) {
    const names = [];
    splitPlaceholders(text).forEach(function (seg) {
      const m = seg.t === "ph" ? NAMED.exec(seg.v) : null;
      if (m && names.indexOf(m[1]) < 0) names.push(m[1]);
    });
    return names;
  }

  function shown(text, rule) {
    return rule && rule.from ? String(text).split(rule.from).join(rule.to) : String(text);
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Data schema validator. A text field is {text, source}; a card block is a text field or {message, values, source}.

  function messageIndex(data) {
    const idx = {};
    (Array.isArray(data.messages) ? data.messages : []).forEach(function (m) { if (isObj(m) && isStr(m.id)) idx[m.id] = m; });
    return idx;
  }

  function checkText(f, path, errors) {
    if (!isObj(f)) { errors.push(path + ": not an object"); return; }
    if (!isStr(f.text)) errors.push(path + ": text missing or empty");
    if (!isStr(f.source)) errors.push(path + ": source missing");
  }

  function validateData(data) {
    const errors = [];
    if (!isObj(data)) return { ok: false, errors: ["data is not an object"] };
    if (data.schema !== SCHEMA) errors.push("schema must be " + SCHEMA);
    if (data.schema_version !== SCHEMA_VERSION) errors.push("schema_version must be " + SCHEMA_VERSION);
    ["title", "ruo", "preview", "lede", "case", "synthetic_values"].forEach(function (k) { checkText(isObj(data.page) ? data.page[k] : null, "page." + k, errors); });
    if (isObj(data.page) && data.page.ruo && data.page.ruo.text !== "Research use only. Not a medical device. Not for diagnosis.") errors.push("page.ruo must be the research-use-only line");
    const idx = messageIndex(data);
    const messages = Array.isArray(data.messages) ? data.messages : [];
    if (messages.length !== Object.keys(idx).length) errors.push("messages: duplicate or missing id");
    const counts = {};
    messages.forEach(function (m, i) {
      const p = "messages[" + i + "]";
      if (!isObj(m)) { errors.push(p + ": not an object"); return; }
      if (!ID_RX.test(String(m.id))) errors.push(p + ": id is not SI1-Mnnn");
      if (STATUS_IDS.indexOf(m.status) < 0) errors.push(p + ": status is not one of " + STATUS_IDS.join(", "));
      if ((m.status === "NO_TEXT") !== (m.text === "")) errors.push(p + ": NO_TEXT must be exactly the rows with no text");
      if (!isStr(m.status_reason)) errors.push(p + ": status_reason missing");
      if (!isStr(m.step) || !isStr(m.audience) || !isStr(m.code) || typeof m.note !== "string" || !Array.isArray(m.tags)) errors.push(p + ": step, audience, code, note and tags are required");
      counts[m.status] = (counts[m.status] || 0) + 1;
    });
    if (isObj(data.register)) {
      if (data.register.rows !== messages.length) errors.push("register.rows does not equal the number of messages");
      if (JSON.stringify(data.register.by_status) !== JSON.stringify(counts)) errors.push("register.by_status does not equal the counts of the messages");
    } else errors.push("register missing");
    if (!Array.isArray(data.states) || data.states.map(function (s) { return s && s.id; }).join() !== STATE_IDS.join()) errors.push("states must be " + STATE_IDS.join(", ") + " in this order");
    (Array.isArray(data.states) ? data.states : []).forEach(function (s, i) {
      if (!isObj(s) || !Array.isArray(s.labels) || !s.labels.length || !s.labels.every(isStr) || !isStr(s.border) || !isStr(s.from) || !isStr(s.shows)) errors.push("states[" + i + "]: labels, border, from and shows are required");
    });
    if (JSON.stringify(data.part_order) !== JSON.stringify(PART_ORDER)) errors.push("part_order must be " + PART_ORDER.join(", "));
    // The tables that the page indexes while it draws (V17-IMP35-002): each must be there and hold every id that is looked up in it, or the page refuses to start.
    const statuses = Array.isArray(data.statuses) ? data.statuses : [];
    if (statuses.map(function (s) { return s && s.id; }).join() !== STATUS_IDS.join()) errors.push("statuses must be " + STATUS_IDS.join(", ") + " in this order");
    statuses.forEach(function (s, i) { if (!isObj(s) || !isStr(s.label) || !isStr(s.meaning)) errors.push("statuses[" + i + "]: label and meaning are required"); });
    if (!isObj(data.part_labels) || PART_ORDER.some(function (name) { return !isStr(data.part_labels[name]); })) errors.push("part_labels must name every part of the card: " + PART_ORDER.join(", "));
    const rc = data.run_controls;
    if (!isObj(rc) || !isStr(rc.announce) || !isObj(rc.hint) || !isStr(rc.hint.text) || !Array.isArray(rc.buttons) || !rc.buttons.every(function (b) { return isObj(b) && isStr(b.id) && isStr(b.label); })) errors.push("run_controls: announce, hint and buttons (id and label) are required");
    if (!isStr(data.state_note)) errors.push("state_note missing");
    if (!isObj(data.roadmap) || !isStr(data.roadmap.caveat) || !isStr(data.roadmap.as_of) || !Array.isArray(data.steps) || !data.steps.every(function (s) { return isObj(s) && isStr(s.id) && isStr(s.name) && isStr(s.status) && isStr(s.release); })) errors.push("roadmap and steps: caveat, as_of and, for each step, id, name, status and release are required");
    if (!Array.isArray(data.summary)) errors.push("summary missing");
    if (!Array.isArray(data.cards)) errors.push("cards missing");
    (Array.isArray(data.not_connected) ? data.not_connected : []).forEach(function (r, i) {
      if (!isObj(r) || !isStr(r.item) || r.state !== NOT_CONNECTED || !isStr(r.detail) || !isStr(r.source)) errors.push("not_connected[" + i + "]: item, state 'Not connected', detail and source are required");
    });
    if (!Array.isArray(data.not_connected) || !data.not_connected.length) errors.push("not_connected missing");
    (Array.isArray(data.summary) ? data.summary : []).forEach(function (r, i) {
      if (!isObj(r) || !isStr(r.label) || !/^Not connected\./.test(String(r.text)) || !isStr(r.source)) errors.push("summary[" + i + "]: label, source and a text that starts 'Not connected.' are required");
    });
    (Array.isArray(data.cards) ? data.cards : []).forEach(function (c, i) {
      const p = "cards[" + i + "]";
      if (!isObj(c)) { errors.push(p + ": not an object"); return; }
      if (STATE_IDS.indexOf(c.state) < 0) errors.push(p + ": state is not one of the eight");
      if (!isStr(c.heading) || !isStr(c.label)) errors.push(p + ": heading and label are required");
      if (!isStr(c.id)) errors.push(p + ": id is required");
      checkText(c.where, p + ".where", errors);
      if (!isObj(c.parts)) { errors.push(p + ".parts missing"); return; }
      Object.keys(c.parts).forEach(function (part) {
        if (PART_ORDER.indexOf(part) < 0 || part === "where") { errors.push(p + ".parts." + part + ": not a part of the card"); return; }
        if (!Array.isArray(c.parts[part]) || !c.parts[part].length) { errors.push(p + ".parts." + part + ": empty"); return; }
        c.parts[part].forEach(function (b, j) {
          const bp = p + ".parts." + part + "[" + j + "]";
          if (!isObj(b)) { errors.push(bp + ": not an object"); return; }
          if (part === "actions") {
            if (["button", "link"].indexOf(b.kind) < 0 || !isStr(b.label) || !isStr(b.source)) errors.push(bp + ": action needs a kind, a label and a source");
            if (b.kind === "link" && !/^[a-z]+\.html(#[a-z-]+)?$/.test(String(b.href))) errors.push(bp + ": a link goes to a page of this site only");
            return;
          }
          if ("message" in b) {
            const m = idx[b.message];
            if (!m) { errors.push(bp + ": message " + b.message + " is not in the register"); return; }
            if (USABLE_ON_A_CARD.indexOf(m.status) < 0) errors.push(bp + ": message " + m.id + " is " + m.status + " and may not be used on a card");
            const missing = placeholderNames(m.text).filter(function (n) { return !Object.prototype.hasOwnProperty.call(b.values || {}, n); });
            if (missing.length) errors.push(bp + ": unfilled placeholder " + missing.join(", "));
            Object.keys(b.values || {}).forEach(function (k) { if (placeholderNames(m.text).indexOf(k) < 0) errors.push(bp + ": value " + k + " is not a placeholder of " + m.id); });
          } else checkText(b, bp, errors);
        });
      });
    });
    return { ok: errors.length === 0, errors: errors, counts: counts };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Pure models the page and the tests share.

  function blockModel(block, data, idx) {
    if ("message" in block) {
      const m = idx[block.message];
      const names = Object.keys(block.values || {});
      return { kind: "message", id: m.id, code: m.code, segments: fillSegments(shown(m.text, data.glyph_rule), block.values), plain: fillTemplate(shown(m.text, data.glyph_rule), block.values), filled: names };
    }
    return { kind: "text", segments: [{ t: "text", v: block.text }], plain: block.text, filled: [] };
  }

  function cardModel(card, data) {
    const idx = messageIndex(data);
    const parts = [{ part: "where", label: data.part_labels.where, blocks: [{ kind: "text", segments: [{ t: "text", v: card.where.text }], plain: card.where.text, filled: [] }] }];
    PART_ORDER.forEach(function (name) {
      if (name === "where" || !card.parts[name]) return;
      parts.push({
        part: name, label: data.part_labels[name],
        blocks: name === "actions" ? card.parts[name].map(function (a) { return { kind: "action", action: a, plain: a.label }; }) : card.parts[name].map(function (b) { return blockModel(b, data, idx); })
      });
    });
    return { id: card.id, heading: card.heading, state: card.state, label: card.label, older: !!card.older, parts: parts };
  }

  function stateSummary(cards) {
    const order = [];
    const count = {};
    cards.forEach(function (c) { if (!(c.label in count)) { count[c.label] = 0; order.push(c.label); } count[c.label] += 1; });
    return cards.length + " synthetic cards: " + order.map(function (l) { return count[l] + " " + l; }).join(", ") + ".";
  }

  function statusCounts(messages) {
    const c = {};
    messages.forEach(function (m) { c[m.status] = (c[m.status] || 0) + 1; });
    return c;
  }

  function haystack(m) { return [m.id, m.code, m.text, m.trigger, m.step, m.audience, m.note, m.spec, m.status_reason].join(" \n").toLowerCase(); }

  function filterMessages(messages, opts) {
    const o = opts || {};
    const words = String(o.query || "").toLowerCase().split(/\s+/).filter(Boolean);
    return messages.filter(function (m) {
      if (o.status && m.status !== o.status) return false;
      const h = haystack(m);
      return words.every(function (w) { return h.indexOf(w) >= 0; });
    }).map(function (m) { return m.id; });
  }

  function countSentence(n, total) { return "Showing " + n + " of " + total + " messages."; }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // DOM

  function initPage(doc, data, opts) {
    const o = opts || {};
    const check = validateData(data);
    const body = doc.getElementById("bd-body");
    const live = doc.getElementById("bd-live");
    if (!body) return { ok: false, errors: ["no #bd-body"] };
    if (!check.ok) {
      const p = doc.createElement("p");
      p.className = "bd-status";
      p.textContent = "This page could not start: its embedded data failed its own check. Nothing was loaded. Research use only.";
      body.appendChild(p);
      return { ok: false, errors: check.errors };
    }
    const idx = messageIndex(data);

    function h(tag, attrs, kids) {
      const e = doc.createElement(tag);
      Object.keys(attrs || {}).forEach(function (k) {
        const v = attrs[k];
        if (v === false || v === null || v === undefined) return;
        if (k === "text") e.textContent = v; else e.setAttribute(k, v === true ? "" : String(v));
      });
      (kids || []).forEach(function (c) { if (c !== null && c !== undefined) e.appendChild(typeof c === "string" ? doc.createTextNode(c) : c); });
      return e;
    }
    function say(msg) {
      if (!live) return;
      live.textContent = "";
      live.textContent = msg;
    }
    function segmentsNode(tag, segs, cls) {
      const e = h(tag, cls ? { class: cls } : {});
      segs.forEach(function (s) {
        if (s.t === "text") e.appendChild(doc.createTextNode(s.v));
        else e.appendChild(h("span", { class: s.t === "syn" ? "bd-syn" : "bd-ph", "data-name": s.name || false, text: s.v }));
      });
      return e;
    }
    // A table in its own scroll region, with its caption in a paragraph above the region. Inside the region a caption is as wide as the table and is
    // cut off on a narrow screen; above it the caption wraps at the width of the page. The table is named by that paragraph (aria-labelledby).
    let captions = 0;
    function scrolledTable(label, caption, headers, rows, cls) {
      captions += 1;
      const id = "bd-cap-" + captions;
      const t = h("table", { class: "bd-table" + (cls ? " " + cls : ""), "aria-labelledby": id });
      t.appendChild(h("thead", {}, [h("tr", {}, headers.map(function (x) { return h("th", { scope: "col", text: x }); }))]));
      const tb = h("tbody");
      rows.forEach(function (r) { tb.appendChild(r); });
      t.appendChild(tb);
      const box = doc.createDocumentFragment();
      box.appendChild(h("p", { class: "bd-caption", id: id, text: caption }));
      box.appendChild(h("div", { class: "bd-scroll", role: "region", "aria-label": label, tabindex: "0" }, [t]));
      return box;
    }
    function inactiveButton(label) {
      const b = h("button", { type: "button", class: "bd-btn", "aria-disabled": "true", "aria-describedby": "bd-inactive-hint" }, [label + " ", h("span", { class: "bd-nc", text: "(" + NOT_CONNECTED.toLowerCase() + ")" })]);
      b.addEventListener("click", function (ev) { ev.preventDefault(); say(data.run_controls.announce); });
      return b;
    }

    // ---- head
    const head = h("section", { id: "bd-head", "aria-labelledby": "bd-title" }, [
      h("h1", { id: "bd-title", text: data.page.title.text }),
      h("p", { id: "bd-ruo", class: "bd-ruo", text: data.page.ruo.text }),
      h("p", { id: "bd-preview", class: "bd-banner", text: data.page.preview.text }),
      h("p", { class: "bd-lede", text: data.page.lede.text }),
      h("p", { class: "bd-note", text: data.page.synthetic_values.text }),
      h("p", { id: "bd-inactive-hint", class: "bd-note", text: "Buttons marked (not connected) do nothing when pressed except say so." }),
      h("nav", { class: "bd-toc", "aria-label": "On this page" }, [h("ul", {}, [
        ["#bd-nc", "What is not connected"], ["#bd-steps", "The synthetic cards"], ["#bd-roadmap", "Steps and roadmap status"], ["#bd-catalogue", "Message catalogue"]
      ].map(function (x) { return h("li", {}, [h("a", { href: x[0], text: x[1] })]); }))])
    ]);
    body.appendChild(head);

    // ---- what is not connected
    const nc = h("section", { id: "bd-nc", "aria-labelledby": "bd-nc-title", tabindex: "-1" }, [h("h2", { id: "bd-nc-title", text: "What is not connected" })]);
    nc.appendChild(h("p", { class: "bd-note", text: "Each row names a part of the full design that this page does not have. The state is a word in every row." }));
    nc.appendChild(scrolledTable("Parts of the design that are not connected", "Parts of the SI1 design and their state in this preview.", ["Part", "State", "What this means here"],
      data.not_connected.map(function (r) {
        return h("tr", { "data-nc": r.state }, [h("th", { scope: "row", text: r.item }), h("td", {}, [h("strong", { class: "bd-nc", text: r.state })]), h("td", { text: r.detail })]);
      })));
    body.appendChild(nc);

    // ---- case summary and run controls
    const sum = h("section", { id: "bd-summary", "aria-labelledby": "bd-sum-title" }, [h("h2", { id: "bd-sum-title", text: data.page.case.text })]);
    const dl = h("dl", { class: "bd-kv" });
    data.summary.forEach(function (r) { dl.appendChild(h("dt", { text: r.label })); dl.appendChild(h("dd", { text: r.text })); });
    sum.appendChild(dl);
    body.appendChild(sum);

    const ctl = h("section", { id: "bd-controls", "aria-labelledby": "bd-ctl-title" }, [h("h2", { id: "bd-ctl-title", text: "Run controls" }), h("p", { class: "bd-note", text: data.run_controls.hint.text })]);
    const row = h("div", { class: "bd-actions" });
    data.run_controls.buttons.forEach(function (b) { const x = inactiveButton(b.label); x.id = "bd-" + b.id; row.appendChild(x); });
    ctl.appendChild(row);
    const legend = h("details", { class: "bd-details", id: "bd-legend" }, [h("summary", { text: "What the state labels mean" })]);
    legend.appendChild(scrolledTable("Card states", "Eight card states. Every state has a text label and a border style.", ["State", "Label", "Border", "From", "Shows"],
      data.states.map(function (s) {
        return h("tr", { "data-state": s.id }, [h("th", { scope: "row", text: s.id.replace("_", " ") }), h("td", { text: s.labels.join(", ") }), h("td", { text: s.border }), h("td", { text: s.from }), h("td", { text: s.shows })]);
      })));
    legend.appendChild(h("p", { class: "bd-note", text: data.state_note }));
    ctl.appendChild(legend);
    body.appendChild(ctl);

    // ---- cards
    const steps = h("section", { id: "bd-steps", "aria-labelledby": "bd-steps-title", tabindex: "-1" }, [h("h2", { id: "bd-steps-title", text: "The synthetic cards" })]);
    steps.appendChild(h("p", { id: "bd-cards-summary", class: "bd-note", text: stateSummary(data.cards) }));
    let olderOpen = false;
    data.cards.forEach(function (c) {
      const m = cardModel(c, data);
      if (m.older && !olderOpen) {
        olderOpen = true;
        steps.appendChild(h("h2", { id: "bd-older-title", class: "bd-h2-inline", text: "Older run view (read only)" }));
        steps.appendChild(h("p", { class: "bd-note", text: "Shown only when an earlier run is opened from the run history. The board itself shows the latest run of each step." }));
      }
      const sec = h("section", { class: "bd-card", id: "bd-card-" + m.id, "data-state": m.state, "data-card": m.id, "aria-labelledby": "bd-h-" + m.id });
      sec.appendChild(h("header", {}, [h("h3", { id: "bd-h-" + m.id, text: m.heading }), h("p", { class: "bd-state" }, [h("span", { class: "sr-only", text: "State: " }), m.label])]));
      let open = null;
      m.parts.forEach(function (p) {
        const isKv = KV_PARTS.indexOf(p.part) >= 0 || p.part === "provenance";
        if (!isKv) open = null;
        if (p.part === "where") { sec.appendChild(h("p", { class: "bd-where", "data-part": "where", text: p.blocks[0].plain })); return; }
        if (p.part === "banner") {
          const g = h("div", { class: "bd-panel", role: "group", "aria-label": p.label, "data-part": "banner" });
          p.blocks.forEach(function (b) { g.appendChild(blockNode(b)); });
          sec.appendChild(g);
          return;
        }
        if (p.part === "actions") {
          const a = h("div", { class: "bd-actions", "data-part": "actions" });
          p.blocks.forEach(function (b) {
            if (b.action.kind === "link") a.appendChild(h("a", { class: "bd-btn", href: b.action.href, text: b.action.label }));
            else a.appendChild(inactiveButton(b.action.label));
          });
          sec.appendChild(a);
          return;
        }
        if (p.part === "technical") {
          const d = h("details", { class: "bd-details", "data-part": "technical" }, [h("summary", { text: p.label })]);
          p.blocks.forEach(function (b) { d.appendChild(blockNode(b)); });
          sec.appendChild(d);
          return;
        }
        if (!open) { open = h("dl", { class: "bd-kv", "data-part": "kv" }); sec.appendChild(open); }
        open.appendChild(h("dt", { text: p.label, "data-part": p.part }));
        const dd = h("dd");
        p.blocks.forEach(function (b) { dd.appendChild(blockNode(b)); });
        open.appendChild(dd);
      });
      steps.appendChild(sec);
    });
    function blockNode(b) {
      const wrap = h("div", { class: "bd-block" });
      wrap.appendChild(segmentsNode("p", b.segments));
      if (b.kind === "message") {
        wrap.appendChild(h("p", { class: "bd-note", text: "Register message " + b.id + (b.filled.length ? ". Filled values (SYNTHETIC): " + b.filled.join(", ") + "." : ", word for word.") }));
      }
      return wrap;
    }
    body.appendChild(steps);

    // ---- roadmap table
    const road = h("section", { id: "bd-roadmap", "aria-labelledby": "bd-road-title", tabindex: "-1" }, [h("h2", { id: "bd-road-title", text: "Steps and roadmap status" })]);
    road.appendChild(h("p", { class: "bd-note", text: data.roadmap.caveat }));
    road.appendChild(scrolledTable("Steps and roadmap status, table", "Every step of the roadmap, its status there and whether this page connects to it. Source: web/data/roadmap.json, as of " + data.roadmap.as_of + ".",
      ["Step", "Name", "Roadmap status", "Release", "Connected to this page"], data.steps.map(function (s) {
        return h("tr", { "data-step": s.id }, [h("th", { scope: "row", text: s.id }), h("td", { text: s.name }), h("td", { text: s.status + (s.detail ? " (" + s.detail + ")" : "") }), h("td", { text: s.release }), h("td", {}, [h("span", { class: "bd-nc", text: "No" })])]);
      })));
    body.appendChild(road);

    // ---- catalogue
    const total = data.messages.length;
    const cat = h("section", { id: "bd-catalogue", "aria-labelledby": "bd-cat-title", tabindex: "-1" }, [h("h2", { id: "bd-cat-title", text: "Message catalogue (" + total + " messages)" })]);
    cat.appendChild(h("p", { class: "bd-note", text: "Every row of the SI1 message register, with its text word for word and a status that says whether the text is true today. Texts are specimens: nothing on this page produces them. {name} marks a value the full design would fill in." }));
    const counts = statusCounts(data.messages);
    const sl = h("dl", { class: "bd-kv", id: "bd-status-legend" });
    data.statuses.forEach(function (s) { sl.appendChild(h("dt", { text: s.label + " (" + (counts[s.id] || 0) + ")" })); sl.appendChild(h("dd", { text: s.meaning })); });
    cat.appendChild(sl);
    const selOpts = [h("option", { value: "", text: "All statuses (" + total + ")" })];
    data.statuses.forEach(function (s) { selOpts.push(h("option", { value: s.id, text: s.label + " (" + (counts[s.id] || 0) + ")" })); });
    const q = h("input", { id: "bd-q", type: "search", autocomplete: "off", spellcheck: "false" });
    const sel = h("select", { id: "bd-status" }, selOpts);
    const clear = h("button", { type: "button", class: "bd-btn", id: "bd-clear", text: "Clear filters" });
    const count = h("p", { id: "bd-count", class: "bd-count", role: "status", "aria-live": "polite", text: countSentence(total, total) });
    cat.appendChild(h("div", { class: "bd-filters", role: "search", "aria-label": "Filter the message catalogue" }, [
      h("div", { class: "bd-field" }, [h("label", { for: "bd-q", text: "Search the messages" }), q]),
      h("div", { class: "bd-field" }, [h("label", { for: "bd-status", text: "Status today" }), sel]),
      clear
    ]));
    cat.appendChild(count);
    const rows = [];
    data.messages.forEach(function (m) {
      const textCell = h("td", { class: "bd-text" });
      if (m.status === "NO_TEXT") textCell.appendChild(h("span", { class: "bd-none", text: "No exact text in the spec." }));
      else textCell.appendChild(segmentsNode("span", splitPlaceholders(shown(m.text, data.glyph_rule))));
      const label = data.statuses.filter(function (s) { return s.id === m.status; })[0].label;
      const tr = h("tr", { "data-id": m.id, "data-status": m.status }, [
        h("th", { scope: "row", class: "bd-mono", text: m.id }),
        h("td", {}, [m.step, h("br"), h("span", { class: "bd-note", text: "Audience: " + m.audience })]),
        h("td", { class: "bd-mono", text: m.code }),
        textCell,
        h("td", {}, [h("strong", { text: label }), h("br"), h("span", { class: "bd-note", text: m.status_reason })]),
        h("td", { class: "bd-note", text: (m.tags.length ? "[" + m.tags.join(", ") + "] " : "") + m.note })
      ]);
      rows.push({ id: m.id, node: tr });
    });
    cat.appendChild(scrolledTable("Message catalogue table", "Messages of the SI1 register: id, where it comes from, code, text, status today and the register's note.",
      ["ID", "Where", "Code", "Text", "Status today", "Register note"], rows.map(function (r) { return r.node; }), "bd-cat-table"));
    body.appendChild(cat);

    function applyFilter() {
      const ids = filterMessages(data.messages, { query: q.value, status: sel.value });
      const keep = {};
      ids.forEach(function (id) { keep[id] = true; });
      rows.forEach(function (r) { r.node.hidden = !keep[r.id]; });
      const prev = count.textContent;
      count.textContent = countSentence(ids.length, total) + (ids.length === 0 ? " Nothing matches: clear the filters to see all." : "");
      return { shown: ids.length, changed: prev !== count.textContent };
    }
    q.addEventListener("input", applyFilter);
    sel.addEventListener("change", applyFilter);
    clear.addEventListener("click", function () { q.value = ""; sel.value = ""; applyFilter(); q.focus(); });

    say("Board loaded. " + stateSummary(data.cards) + " Preview: connected to nothing. " + countSentence(total, total));
    return { ok: true, say: say, applyFilter: applyFilter, check: check, idx: idx, options: o };
  }

  function boot() {
    const doc = root.document;
    if (!doc || !doc.getElementById("bd-main")) return null;
    // A data file that is gone (404), does not parse or left no global is the same failure as data that fails its check: initPage says so in the main area (V17-IMP35-001).
    return initPage(doc, root.GenoarchBoardData, { win: root });
  }
  if (typeof document !== "undefined" && root.document === document && !root.GenoarchBoardNoBoot) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
  }

  return {
    SCHEMA: SCHEMA, SCHEMA_VERSION: SCHEMA_VERSION, STATUS_IDS: STATUS_IDS, STATE_IDS: STATE_IDS, PART_ORDER: PART_ORDER, USABLE_ON_A_CARD: USABLE_ON_A_CARD, NOT_CONNECTED: NOT_CONNECTED,
    validateData: validateData, splitPlaceholders: splitPlaceholders, fillSegments: fillSegments, fillTemplate: fillTemplate, placeholderNames: placeholderNames, shown: shown,
    messageIndex: messageIndex, cardModel: cardModel, stateSummary: stateSummary, statusCounts: statusCounts, filterMessages: filterMessages, countSentence: countSentence, initPage: initPage
  };
});
