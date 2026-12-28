// Accessibility and failure-state checks for web/index.html + web/js/*.js under jsdom (IMP13).
// Usage: node tests/js/a11y_check.mjs <scenario> <spec.json>      (prints one JSON object on stdout)
//
// Like tests/js/dom_check.mjs, this boots the real page from web/ with a stubbed network, and nothing else is reachable. It is a separate file so that
// the accessibility scenarios do not touch the harness the other groups share. jsdom is not a dependency of the repository (see tests/js/conftest.py);
// the pytest wrappers skip with a message when it is absent.
//
// What it can and cannot say. jsdom has no layout engine and no assistive technology: no box is measured, no focus order is computed by the browser and
// nothing is spoken. The tab order below is computed from the DOM by the rules of the HTML standard (tabindex, disabled, hidden, closed details, one tab
// stop per radio group), which is a model of what a browser does, not a measurement of it. tools/ of the work folder holds the real-browser run
// (Chrome for Testing, real Tab key presses) that agrees with this model on the counts the tests pin.
//
// Inputs are the synthetic HPO ids of the mini fixture or the SYNTHETIC lists in tests/fixtures/a11y_terms_synthetic.json; no patient data is used.
import { createHash } from "node:crypto";
import { exportTextWithoutFittedValues } from "./golden_compat.mjs";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const here = dirname(fileURLToPath(import.meta.url));
const ROOT = join(here, "..", "..");
// GENOARCH_WEB_DIR points the harness at another copy of web/ (the pre-change export used to make the "before" fixtures); the default is this tree's web/.
const WEB = process.env.GENOARCH_WEB_DIR || join(ROOT, "web");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const text = (el) => (el ? el.textContent.replace(/\s+/g, " ").trim() : null);
const sha256 = (s) => createHash("sha256").update(s).digest("hex");

function jsdomModule() {
  const prefix = process.env.GENOARCH_JSDOM_PREFIX || "/tmp/imp08_jsdom";
  return createRequire(join(prefix, "noop.js"))("jsdom");
}
const response = (body, status) => new Response(body, { status: status === undefined ? 200 : status });

// What data/calibration.json looks like to the page: "ok" (the committed file), "missing" (HTTP 404), "network" (fetch rejects), "not_json".
function calibrationResponse(spec) {
  const kind = spec.calibration || "ok";
  if (kind === "ok") return response(readFileSync(join(WEB, "data", "calibration.json")));
  if (kind === "missing") return response("not found", 404);
  if (kind === "network") throw new TypeError("Failed to fetch");
  if (kind === "not_json") return response("<!doctype html><title>x</title>", 200);
  throw new Error("unknown calibration kind " + kind);
}

// The index as the page fetches it. Modes: "ok" (spec.indexPath), "http404", "http500", "network" (fetch rejects), "garbage" (200 with bytes that are not
// gzip but start with the gzip magic number, so the decoder fails), "truncated" (the first part of the real file).
function indexResponse(mode, indexPath) {
  if (mode === "ok") return response(readFileSync(indexPath));
  if (mode === "http404") return response("not found", 404);
  if (mode === "http500") return response("server error", 500);
  if (mode === "network") throw new TypeError("Failed to fetch");
  if (mode === "garbage") return response(Buffer.from([0x1f, 0x8b, 8, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]));
  if (mode === "truncated") { const all = readFileSync(indexPath); return response(all.subarray(0, Math.floor(all.length / 3))); }
  throw new Error("unknown index mode " + mode);
}

// The stylesheet as the page gets it. With spec.resolveVars the custom properties are replaced by their values, because jsdom does not resolve var() in
// getComputedStyle; the contrast sweep needs the real colours.
function stylesheetText() {
  return readFileSync(join(WEB, "css", "app.css"), "utf8");
}
function resolveCssVars(css) {
  const tokens = {};
  for (const m of css.matchAll(/(--[a-z0-9-]+)\s*:\s*([^;]+);/g)) tokens[m[1]] = m[2].trim();
  const sub = (s) => s.replace(/var\(\s*(--[a-z0-9-]+)\s*(?:,[^)]*)?\)/g, (_, name) => (tokens[name] !== undefined ? tokens[name] : "var(" + name + ")"));
  let out = css;
  for (let i = 0; i < 4; i++) out = sub(out);
  return out;
}

async function bootPage(spec) {
  const { JSDOM, VirtualConsole, requestInterceptor } = jsdomModule();
  const html = readFileSync(join(WEB, "index.html"), "utf8");
  const errors = [], requests = [], clipboard = [], consoleLines = [];
  const vc = new VirtualConsole();
  vc.on("jsdomError", (e) => errors.push(String((e && e.message) || e)));
  vc.on("error", (...a) => { const line = a.map(String).join(" "); errors.push(line); consoleLines.push("error: " + line); });
  vc.on("warn", (...a) => consoleLines.push("warn: " + a.map(String).join(" ")));
  const scripting = spec.scripting !== false;
  // Only the page's own scripts and stylesheet are answered, from web/; every other request is an empty 404, so no socket is ever opened.
  const intercept = requestInterceptor((request) => {
    const m = new URL(request.url).pathname.match(/\/(js\/[a-z0-9]+\.js|css\/app\.css)$/);
    if (m) {
      if (m[1].endsWith(".js")) return new Response(readFileSync(join(WEB, m[1])), { status: 200, headers: { "Content-Type": "application/javascript" } });
      return new Response(spec.resolveVars ? resolveCssVars(stylesheetText()) : stylesheetText(), { status: 200, headers: { "Content-Type": "text/css" } });
    }
    return new Response("not found", { status: 404 });
  });
  const mode = { index: spec.index || "ok", method: spec.method || "ok" };
  const fakeFetch = async (url, init) => {
    const u = String(url).replace(/^https?:\/\/[^/]+\//, "").split(/[?#]/)[0];
    requests.push({ url: u, cache: (init && init.cache) || null });
    if (u === "data/index.json.gz") return indexResponse(mode.index, spec.indexPath);
    if (u === "data/calibration.json") return calibrationResponse(spec);
    if (u === "data/method_card.json") return mode.method === "ok" ? response(readFileSync(join(WEB, "data", "method_card.json"))) : response("not found", 404);
    if (u === "data/literature.json") return spec.literature ? response(JSON.stringify(spec.literature)) : response("not found", 404);
    return response("not found", 404); // includes "health": there is no API server here
  };
  const dom = new JSDOM(html, {
    url: "http://127.0.0.1:8765/index.html" + (spec.hash || ""), runScripts: scripting ? "dangerously" : undefined, resources: scripting ? { interceptors: [intercept] } : undefined,
    pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(window) {
      if (!scripting) return;
      window.fetch = fakeFetch;
      const copied = ["Blob", "Response", "TextEncoder", "TextDecoder", "ReadableStream"].concat(spec.noDecompression ? [] : ["DecompressionStream"]);
      for (const k of copied) window[k] = globalThis[k];
      window.scrollTo = () => {};
      Object.defineProperty(window.navigator, "clipboard", { value: { writeText: async (t) => { clipboard.push(String(t)); } }, configurable: true });
    },
  });
  const { window } = dom, { document } = window;
  const page = { window, document, errors, requests, clipboard, consoleLines, mode, renders: 0 };
  page.q = (sel) => document.querySelector(sel);
  page.qa = (sel) => Array.from(document.querySelectorAll(sel));
  page.waitFor = async (fn, ms = 15000, what = "condition") => {
    const t0 = Date.now();
    for (;;) {
      const v = fn(); if (v) return v;
      if (Date.now() - t0 > ms) throw new Error("timeout waiting for " + what);
      await sleep(15);
    }
  };
  page.click = (el) => { if (el.focus) el.focus(); el.click(); }; // a keyboard activation: the control has focus and the click has detail 0
  page.paste = (txt) => {
    const input = document.getElementById("term-search");
    const ev = new window.Event("paste", { bubbles: true, cancelable: true });
    Object.defineProperty(ev, "clipboardData", { value: { getData: () => txt } });
    input.dispatchEvent(ev);
    return ev.defaultPrevented;
  };
  page.settled = () => { const s = document.getElementById("status"); return !/^Analyzing/.test(s.textContent); };
  page.analysis = async (action) => {
    const before = page.renders;
    action();
    await page.waitFor(() => (page.renders > before || document.getElementById("status").classList.contains("error")) && page.settled(), 30000, "analysis");
    await sleep(5);
  };
  const summary = document.getElementById("summary");
  if (summary) new window.MutationObserver(() => { page.renders++; }).observe(summary, { childList: true });
  page.booted = async () => {
    await page.waitFor(() => /HPO/.test(document.getElementById("footer-versions").textContent) || document.getElementById("status").classList.contains("error"), 40000, "boot");
    // IMP12 (F05): the page starts with an empty list. The scenarios written for the old start choose the first example here (integration step, INT02).
    const first = document.querySelector('[data-example="marfan"]');
    if (document.getElementById("results").hidden && first && !spec.empty && !document.getElementById("status").classList.contains("error") && !/present=/.test(spec.hash || "")) {
      await page.analysis(() => page.click(first));
    }
    if (!document.getElementById("results").hidden) await page.waitFor(page.settled, 8000, "first analysis");
    await sleep(40);
  };
  page.setTerms = async (ids) => { await page.analysis(() => { page.click(document.getElementById("clear-terms")); page.paste(ids.join(" ")); }); };
  // The control that sets term k (its index in the list) to a status: a radio input since IMP13 F25, a button before it. Both carry data-k and data-status.
  page.statusControl = (k, status) => page.q(`#term-list [data-k="${k}"][data-status="${status}"]`);
  page.exportText = async () => {
    const n = clipboard.length;
    page.click(document.getElementById("copy-json"));
    await page.waitFor(() => clipboard.length > n, 5000, "clipboard write");
    return clipboard[clipboard.length - 1];
  };
  page.close = () => window.close();
  return page;
}

// ------------------------------------------------------------------ the tab order, from the DOM
// One entry per Tab stop in document order, by the rules of the HTML standard that matter here: elements with tabindex below 0, disabled controls, hidden
// subtrees (the hidden attribute, inert, display none), the content of a closed details (its first summary stays a stop) and input type hidden are not
// stops; the radios of one group (same name, same form) are a single stop, the checked one, or the first when none is checked.
function describe(el) {
  const id = el.id ? "#" + el.id : "", cls = el.className && typeof el.className === "string" ? "." + el.className.trim().split(/\s+/).join(".") : "";
  const label = el.getAttribute("aria-label") || (el.tagName === "INPUT" ? (el.value || el.name || "") : text(el)) || "";
  return `${el.tagName.toLowerCase()}${id}${cls}${label ? ` "${label.slice(0, 40)}"` : ""}`;
}
function tabSequence(window) {
  const d = window.document;
  const cands = Array.from(d.querySelectorAll('a[href], area[href], button, input, select, textarea, summary, iframe, [tabindex], [contenteditable]:not([contenteditable="false"])'));
  const notRendered = (el) => {
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      if (n.hasAttribute("hidden") || n.hasAttribute("inert")) return true;
      if (window.getComputedStyle(n).display === "none") return true;
      if (n.tagName === "DETAILS" && !n.open) { // a closed details renders only its first summary
        const sum = Array.from(n.children).find((c) => c.tagName === "SUMMARY");
        if (!(sum && sum.contains(el))) return true;
      }
    }
    return false;
  };
  const positive = [], stops = [];
  const radioGroups = new Map(), groupOf = new Map();
  for (const el of cands) {
    const tag = el.tagName;
    if (el.matches(":disabled") || notRendered(el)) continue;
    if (tag === "INPUT" && el.type === "hidden") continue;
    if (tag === "SUMMARY") { const det = el.parentElement; if (!det || det.tagName !== "DETAILS" || Array.from(det.children).find((c) => c.tagName === "SUMMARY") !== el) continue; }
    const ti = el.getAttribute("tabindex");
    if (ti !== null && /^\s*-?\d+\s*$/.test(ti)) { const n = parseInt(ti, 10); if (n < 0) continue; if (n > 0) positive.push(describe(el)); }
    else if (ti !== null && !/^(A|AREA|BUTTON|INPUT|SELECT|TEXTAREA|SUMMARY|IFRAME)$/.test(tag)) continue; // an unparsable tabindex on a non-native element
    if (tag === "INPUT" && el.type === "radio" && el.name) {
      const key = (el.form ? "form:" + Array.from(d.forms).indexOf(el.form) : "doc") + "|" + el.name;
      if (!radioGroups.has(key)) radioGroups.set(key, []);
      radioGroups.get(key).push(el);
      groupOf.set(el, key);
    }
    stops.push(el);
  }
  const chosen = new Map();
  for (const [key, members] of radioGroups) chosen.set(key, members.find((r) => r.checked) || members[0]);
  const seq = stops.filter((el) => !(groupOf.has(el) && chosen.get(groupOf.get(el)) !== el));
  return { seq, positive, radioGroups: radioGroups.size };
}
// Tab presses from `from` to the first stop that satisfies `inside` (the stop that is `n` presses away is the nth stop after `from`).
function pressesTo(seq, from, inside) {
  const at = seq.indexOf(from);
  if (at < 0) return null;
  for (let i = at + 1; i < seq.length; i++) if (inside(seq[i])) return i - at;
  return null;
}
function tabReport(page) {
  const d = page.document, { seq, positive, radioGroups } = tabSequence(page.window), search = d.getElementById("term-search");
  const inList = seq.filter((el) => el.closest("#term-list"));
  const firstResult = seq.find((el, i) => i > seq.indexOf(search) && el.closest("#results"));
  const skip = d.getElementById("skip-results");
  return {
    total_stops: seq.length, from_search_to_results: pressesTo(seq, search, (el) => !!el.closest("#results")), first_result_stop: firstResult ? describe(firstResult) : null,
    stops_in_term_list: inList.length, term_rows: page.qa("#term-list li").length, radio_groups: radioGroups, positive_tabindex: positive,
    stop_after_search: seq[seq.indexOf(search) + 1] ? describe(seq[seq.indexOf(search) + 1]) : null,
    skip_link_presses_from_search: skip ? pressesTo(seq, search, (el) => el === skip) : null,
    from_top_to_search: seq.indexOf(search),
    list_stops: inList.map(describe).slice(0, 12),
  };
}

// ------------------------------------------------------------------ scenarios
const SCENARIOS = {};

// Boot on spec.indexPath, replace the phenotype list by each list of spec.lists ({ name: [ids] }) in turn, and report the tab order each time.
SCENARIOS.tab_stops = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const out = { lists: {} };
  for (const [name, ids] of Object.entries(spec.lists)) {
    await page.setTerms(ids);
    out.lists[name] = tabReport(page);
  }
  out.page_errors = page.errors;
  page.close();
  return out;
};

// What the page shows for each patient of spec.patients ({name, present, absent}): the ranked rows as text, the summary, and the export text (hash and size
// plus the top of both rankings in readable form). Used to show that a change of markup or script leaves every number and every rank as it was.
SCENARIOS.page_ranking = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, out = {};
  for (const p of spec.patients) {
    await page.setTerms(p.present.concat(p.absent || [])); // the paste adds every id as present; the absent ones are then marked on the page
    if (p.absent && p.absent.length) {
      const rows = page.qa("#term-list li");
      await page.analysis(() => {
        for (const id of p.absent) {
          const k = rows.findIndex((li) => text(li.querySelector(".t-id")) === id);
          if (k < 0) throw new Error("absent term not in the list: " + id);
          page.click(page.statusControl(k, "absent"));
        }
      });
    }
    const rowsText = (sel) => page.qa(sel + " tr").map((r) => text(r));
    const exp = exportTextWithoutFittedValues(await page.exportText()); // without settings.fitted_values (SCOPE02-008); see golden_compat.mjs
    out[p.name] = { genes: rowsText("#gene-list"), diseases: rowsText("#disease-list"), next: rowsText("#next-list"), hypotheses: rowsText("#hyp-list"),
      summary: text(d.getElementById("summary")), status: d.getElementById("results").dataset.status || null,
      export_sha256: sha256(exp), export_bytes: Buffer.byteLength(exp), terms_in_list: page.qa("#term-list li").length };
  }
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F25: "Skip to results": where the link is, and where focus goes with results shown and with none.
SCENARIOS.skip_results = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, w = page.window, link = d.getElementById("skip-results"), out = {};
  const where = () => ({ active: d.activeElement ? describe(d.activeElement) : null, active_id: d.activeElement ? d.activeElement.id : null, hash: w.location.hash, title: d.title,
    views: page.qa(".view").filter((v) => !v.hidden).map((v) => v.dataset.view) });
  const press = () => { const ev = new w.MouseEvent("click", { bubbles: true, cancelable: true }); link.dispatchEvent(ev); return ev.defaultPrevented; };
  const FOLLOWING = w.Node.DOCUMENT_POSITION_FOLLOWING;
  out.link = link ? { text: text(link), href: link.getAttribute("href"), inside_search: !!link.closest(".search"),
    after_input: !!(d.getElementById("term-search").compareDocumentPosition(link) & FOLLOWING), before_term_list: !!(link.compareDocumentPosition(d.getElementById("term-list")) & FOLLOWING),
    before_results: !!(link.compareDocumentPosition(d.getElementById("results")) & FOLLOWING) } : null;
  out.before = where();
  out.results_visible = !d.getElementById("results").hidden;
  if (link) { link.focus(); out.prevented_shown = press(); out.shown = where(); }
  d.getElementById("term-search").focus();
  page.click(d.getElementById("clear-terms"));
  await page.waitFor(() => d.getElementById("results").hidden, 5000, "results hidden");
  out.results_hidden_now = d.getElementById("results").hidden;
  out.status_text = text(d.getElementById("status"));
  if (link) { link.focus(); out.prevented_hidden = press(); out.hidden_state = where(); }
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F25: the Present and Absent options of each row, and what a keyboard activation of one does to focus and to the list.
SCENARIOS.status_options = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, out = {};
  await page.setTerms(spec.terms);
  const groups = () => page.qa("#term-list li").map((li) => {
    const grp = li.querySelector(".seg");
    return { group_role: grp.getAttribute("role"), group_label: grp.getAttribute("aria-label"), name: text(li.querySelector(".t-name")),
      options: Array.from(grp.querySelectorAll("input")).map((i) => ({ type: i.type, name: i.name, value: i.value, status: i.dataset.status, k: i.dataset.k, checked: i.checked,
        label: text(i.closest("label")), described_by: i.getAttribute("aria-describedby") })),
      pressed_buttons: li.querySelectorAll("button[aria-pressed]").length, row_absent: li.classList.contains("is-absent") };
  });
  out.groups = groups();
  const k = 1, term = out.groups[k].name;
  await page.analysis(() => page.click(page.statusControl(k, "absent"))); // a keyboard activation: the control has focus and the click has detail 0
  out.after_absent = { active: describe(d.activeElement), is_absent_control: d.activeElement === page.statusControl(k, "absent"), checked: page.statusControl(k, "absent").checked,
    present_checked: page.statusControl(k, "present").checked, groups: groups(), counts: text(d.getElementById("term-count")) };
  await page.analysis(() => page.click(page.statusControl(k, "present")));
  out.after_present = { is_present_control: d.activeElement === page.statusControl(k, "present"), checked: page.statusControl(k, "present").checked, groups: groups(), counts: text(d.getElementById("term-count")) };
  // a mouse click: a click event with detail 1 on the option; the list changes but focus is not moved by the page
  await page.analysis(() => page.statusControl(k, "absent").dispatchEvent(new page.window.MouseEvent("click", { bubbles: true, cancelable: true, detail: 1 })));
  out.after_mouse = { groups: groups(), counts: text(d.getElementById("term-count")) };
  out.term = term;
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F26: what the page says when the phenotype list changes. Reports the live-region attributes and the text of the hidden list status after each action.
SCENARIOS.list_status = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, out = { steps: {} }, status = () => d.getElementById("list-status");
  const names = () => page.qa("#term-list .t-name").map((x) => text(x));
  out.list_aria_live = d.getElementById("term-list").getAttribute("aria-live");
  out.status_attrs = { role: status().getAttribute("role"), live: status().getAttribute("aria-live"), atomic: status().getAttribute("aria-atomic"), sr_only: status().classList.contains("sr-only") };
  await page.setTerms(spec.terms);
  await sleep(120);
  out.after_paste = { list_status: text(status()), input_status: text(d.getElementById("input-status")), names: names() };
  const step = async (name, action, wait) => { await action(); await sleep(wait || 150); out.steps[name] = { list_status: text(status()), input_status: text(d.getElementById("input-status")), count: text(d.getElementById("term-count")), names: names() }; };
  const second = names()[1];
  await step("absent", () => page.analysis(() => page.click(page.statusControl(1, "absent"))));
  await step("present", () => page.analysis(() => page.click(page.statusControl(1, "present"))));
  await step("remove", () => page.analysis(() => page.click(page.q("#term-list .remove"))));
  await step("example", () => page.analysis(() => page.click(page.q('[data-example="seizures"]'))));
  await step("clear", () => { page.click(d.getElementById("clear-terms")); return sleep(10); });
  out.second = second;
  // the search box: the line under it carries the count of suggestions and "No match" (since IMP10 F08), it is a polite live region
  const input = d.getElementById("term-search"), line = d.getElementById("input-status");
  const type = async (v) => { input.value = v; input.dispatchEvent(new page.window.Event("input", { bubbles: true })); await sleep(600); return text(line); };
  out.search = { role: line.getAttribute("role"), live: line.getAttribute("aria-live"), many: await type(spec.query_many), none: await type("qqqzzzxx") };
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F28: every rendered text node of the five views, with its colour and its background as the stylesheet gives them (custom properties resolved, because
// jsdom does not resolve var()). Returns the distinct foreground/background pairs with a sample text and the views and states they were seen in.
SCENARIOS.contrast_sweep = async (spec) => {
  const out = { pairs: {}, states: [] };
  const record = (page, label) => {
    const w = page.window, d = page.document;
    const parse = (c) => { const m = String(c).match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(",").map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
    const bgOf = (el) => { for (let n = el; n && n.nodeType === 1; n = n.parentElement) { const c = parse(w.getComputedStyle(n).backgroundColor); if (c && c[3] > 0) return c; } return [255, 255, 255, 1]; };
    const rendered = (el) => { for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      if (n.hasAttribute("hidden") || n.matches("script, style, noscript, svg") || w.getComputedStyle(n).display === "none") return false;
      if (n.tagName === "DETAILS" && !n.open) { const sum = Array.from(n.children).find((c) => c.tagName === "SUMMARY"); if (!(sum && sum.contains(el))) return false; } }
      return !el.closest(".sr-only"); };
    const walker = d.createTreeWalker(d.body, w.NodeFilter.SHOW_TEXT);
    for (let n; (n = walker.nextNode());) {
      const t = n.nodeValue.replace(/\s+/g, " ").trim();
      if (!t) continue;
      const el = n.parentElement;
      if (!el || !rendered(el)) continue;
      const fg = parse(w.getComputedStyle(el).color), bg = bgOf(el);
      if (!fg) continue;
      const key = fg.slice(0, 3).join(",") + "|" + bg.slice(0, 3).join(",");
      const e = out.pairs[key] || (out.pairs[key] = { fg: fg.slice(0, 3), bg: bg.slice(0, 3), n: 0, sample: t.slice(0, 40), where: el.tagName.toLowerCase() + (el.className ? "." + String(el.className).trim().split(/\s+/)[0] : ""), seen_in: [] });
      e.n++; if (!e.seen_in.includes(label)) e.seen_in.push(label);
    }
    out.states.push(label);
  };
  const page = await bootPage(Object.assign({}, spec, { resolveVars: true }));
  await page.booted();
  const d = page.document, w = page.window;
  d.querySelector("details.settings").open = true;
  record(page, "analyze: answered, settings open");
  page.click(d.getElementById("make-link")); await sleep(20); // the link box and its note
  page.click(page.q('#disease-list [data-exclude="0"]')); await sleep(400); // a ruled-out disease: the Ruled out list
  record(page, "analyze: link box, ruled-out list");
  await page.setTerms(spec.abstain_terms);
  record(page, "analyze: abstained");
  await page.setTerms(spec.abstain_terms.concat(spec.extra_terms || []));
  await page.analysis(() => page.click(page.statusControl(0, "absent")));
  record(page, "analyze: with an absent term");
  for (const route of ["method", "literature", "about", "legal"]) {
    w.location.hash = "#" + route; await sleep(300); record(page, route);
  }
  out.page_errors = page.errors;
  page.close();
  // the failure look of the status line: a boot with a blocked index
  const failed = await bootPage(Object.assign({}, spec, { resolveVars: true, index: "http404" }));
  await failed.booted();
  record(failed, "analyze: load failure");
  out.page_errors = out.page_errors.concat(failed.errors);
  failed.close();
  return out;
};

// F29: the size the stylesheet declares for the controls of a term row. jsdom has no layout engine, so no box is measured here: these are the declared
// (computed-style) minimum and fixed sizes of the real elements on the page, resolved through the cascade. The measured boxes are from a real browser.
SCENARIOS.target_sizes = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const w = page.window, d = page.document;
  await page.setTerms(spec.terms);
  const sizes = (el) => { const c = w.getComputedStyle(el); return { min_width: c.minWidth, min_height: c.minHeight, width: c.width, height: c.height, box_sizing: c.boxSizing }; };
  const first = d.querySelector("#term-list li");
  const rect = first.querySelector(".remove").getBoundingClientRect();
  const out = { remove: sizes(first.querySelector(".remove")), option: sizes(first.querySelector(".seg-opt")), input: sizes(first.querySelector(".seg-opt input")),
    rows: page.qa("#term-list li").length, removes: page.qa("#term-list .remove").length, options: page.qa("#term-list .seg-opt").length,
    layout_available: rect.width > 0 || rect.height > 0 };
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F34: a failed load (spec.index: "http404", "http500", "network", "garbage", "truncated"; spec.noDecompression; spec.calibration: "missing"), what the page then
// offers, and a retry once the failure is gone (the index mode is switched to "ok" first when spec.recover is true).
SCENARIOS.failure_state = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, byId = (id) => d.getElementById(id);
  const controls = () => page.qa(".panel input, .panel select, .panel button, .panel textarea");
  const view = () => ({ status: text(byId("status")), status_error: byId("status").classList.contains("error"), data_line: text(byId("data-line")), input_status: text(byId("input-status")),
    controls: controls().length, disabled: controls().filter((c) => c.disabled).length, search_disabled: byId("term-search").disabled,
    examples_disabled: page.qa("#example-buttons button").map((b) => b.disabled), retry_hidden: byId("load-retry").hidden, retry_text: text(byId("retry-load")),
    active: d.activeElement ? d.activeElement.id : null, results_hidden: byId("results").hidden, raw_detail: /Detail:|Failed to fetch/.test(text(byId("status")) + text(byId("data-line"))) });
  const out = { failed: view(), index_requests: page.requests.filter((r) => r.url === "data/index.json.gz").length };
  if (spec.focus_search_first) { /* handled by the caller: boot already ran */ }
  if (spec.recover) {
    page.mode.index = "ok"; if (spec.calibration) spec.calibration = "ok";
    byId("retry-load").focus();
    byId("retry-load").click();
    // IMP12 (F05): the page starts with an empty list, so a successful Retry draws no ranking and page.analysis would wait for one that never comes. A user sees
    // the load end when the Retry button is gone, the inputs are on and the status is not an error; wait for that, then check what the page offers.
    await page.waitFor(() => byId("load-retry").hidden && !byId("term-search").disabled && !byId("status").classList.contains("error") && /HPO/.test(text(byId("footer-versions"))), 20000, "the retry to finish");
    await sleep(60);
    out.recovered = view();
    out.requests = page.requests.filter((r) => r.url === "data/index.json.gz").map((r) => r.cache);
    out.terms = page.qa("#term-list li").length;
    // the recovered page works end to end: choosing an example (the first-use buttons are on again) gives a ranking
    const example = d.querySelector('[data-example="marfan"]');
    out.example_enabled = !!example && !example.disabled;
    if (out.example_enabled) { await page.analysis(() => page.click(example)); out.after_example = { terms: page.qa("#term-list li").length, results_hidden: byId("results").hidden, status_error: byId("status").classList.contains("error") }; }
  }
  out.console = page.consoleLines.filter((l) => /^warn/.test(l)).length;
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F34: JavaScript off. The page is parsed with scripting disabled (no script runs), so the contents of <noscript> are real elements; what is hidden is
// what the stylesheet in the noscript block hides.
SCENARIOS.no_script = async (spec) => {
  const page = await bootPage(Object.assign({}, spec, { scripting: false }));
  const d = page.document, w = page.window, shown = (sel) => { const el = d.querySelector(sel); return !!el && w.getComputedStyle(el).display !== "none" && !el.hidden; };
  const out = { loading_texts_shown: ["#data-line", "#status", "#lit-status", "#method-body"].filter(shown), workspace_shown: shown(".workspace"),
    noscript_messages: page.qa("noscript p").map((p) => ({ text: text(p), shown: w.getComputedStyle(p).display !== "none" })),
    head_noscript_style: !!d.querySelector("head noscript style, head style") };
  page.close();
  return out;
};

// F30: the Literature view in pages (spec.literature holds the SYNTHETIC records). Walks the pager and reports rows, count line, pagers and focus.
SCENARIOS.literature_pages = async (spec) => {
  const page = await bootPage(Object.assign({}, spec, { hash: "#literature" }));
  await page.booted();
  const d = page.document, w = page.window, byId = (id) => d.getElementById(id);
  await page.waitFor(() => page.qa("#lit-rows tr").length > 0, 10000, "literature rows");
  const view = () => ({ rows: page.qa("#lit-rows tr").length, first: text(page.q("#lit-rows tr .lit-ref")), count: text(byId("lit-count")), live: byId("lit-count").getAttribute("aria-live"),
    top_hidden: byId("lit-pager-top").hidden, bottom_hidden: byId("lit-pager-bottom").hidden, top_text: text(byId("lit-pager-top")),
    disabled: ["prev", "next"].map((dir) => { const b = page.q(`#lit-pager-top [data-lit-dir="${dir}"]`); return b ? b.getAttribute("aria-disabled") : null; }),
    active: d.activeElement ? (d.activeElement.id || describe(d.activeElement)) : null, links: page.qa("#lit-rows a").length, interactive: page.qa("#lit-table a, #lit-table button").length });
  const out = { first_page: view() };
  const next = (where) => page.click(page.q(`#lit-pager-${where} [data-lit-dir="next"]`));
  const prev = (where) => page.click(page.q(`#lit-pager-${where} [data-lit-dir="prev"]`));
  next("top"); await sleep(20); out.second_page = view();
  next("bottom"); await sleep(20); out.last_page = view();
  next("bottom"); await sleep(20); out.past_the_end = view(); // the button is aria-disabled: nothing happens, focus stays or goes to the table
  prev("bottom"); await sleep(20); out.back_one = view();
  page.click(page.q('#lit-table th button[data-sort="year"]')); await sleep(20); out.sorted = view(); // a new sort goes back to the first page
  const q = byId("lit-q"); q.value = "record 12"; q.dispatchEvent(new w.Event("input", { bubbles: true })); await sleep(20);
  out.filtered = view(); // a new filter goes back to the first page
  q.value = ""; q.dispatchEvent(new w.Event("input", { bubbles: true })); await sleep(20);
  const skip = byId("lit-skip"), ev = new w.MouseEvent("click", { bubbles: true, cancelable: true }); skip.dispatchEvent(ev);
  out.skip = { prevented: ev.defaultPrevented, active: d.activeElement.id, after_table: !!(byId("lit-table").compareDocumentPosition(byId("lit-after")) & w.Node.DOCUMENT_POSITION_FOLLOWING),
    before_table: !!(skip.compareDocumentPosition(byId("lit-table")) & w.Node.DOCUMENT_POSITION_FOLLOWING), hash: w.location.hash };
  out.copy = { csv: text(byId("lit-copy-csv")), ris: text(byId("lit-copy-ris")) };
  out.page_errors = page.errors;
  page.close();
  return out;
};

async function main() {
  const [name, specPath] = process.argv.slice(2);
  const spec = specPath ? JSON.parse(readFileSync(specPath, "utf8")) : {};
  if (!SCENARIOS[name]) throw new Error("unknown scenario " + name);
  const out = await SCENARIOS[name](spec);
  // jsdom keeps timers alive, so the process ends here; it waits for the write to finish first (a pipe takes only 64 KB at once).
  process.stdout.write(JSON.stringify(out), () => process.exit(0));
}
main().catch((e) => { process.stderr.write(String((e && e.stack) || e) + "\n"); process.exit(1); });
