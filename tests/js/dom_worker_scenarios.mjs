import { readFileSync } from "node:fs";
// DOM scenarios of the background analysis (F31), the download progress (F31), the build identifier (F36) and the small-screen helpers (F32).
// Registered by dom_check.mjs (SCENARIO_MODULES); the page tools come from there. Inputs are the HPO ids of the synthetic mini fixture (SYNTHETIC).
// The pytest wrappers are tests/js/test_worker_page.py and tests/js/test_small_screen.py.
export function register(SCENARIOS, T) {
  const { bootPage, text, snapshot, sleep, active } = T;
  const id = (page, x) => page.document.getElementById(x);
  const EXPORTS = ["download-json", "download-csv", "copy-json"];

  // Wait for the first ranking only: with a long idle time it stays provisional, which page.booted() would wait on.
  async function firstRanking(page) {
    const d = page.document;
    await page.waitFor(() => /HPO/.test(text(d.getElementById("footer-versions"))) || d.getElementById("status").classList.contains("error"), 20000, "boot");
    // IMP12 (F05): the page starts with an empty list; choose the first example, as the page did by itself before (integration step, INT02).
    const first = d.querySelector('[data-example="marfan"]');
    const hasLink = /present=/.test(String(d.defaultView && d.defaultView.location ? d.defaultView.location.hash : "")); // a deep link starts its own analysis
    if (!hasLink && d.getElementById("results").hidden && first && !d.getElementById("status").classList.contains("error")) page.click(first);
    await page.waitFor(() => !d.getElementById("results").hidden || d.getElementById("status").classList.contains("error"), 20000, "first ranking");
    await sleep(20);
  }
  const finalResult = (page, ms = 20000) => page.waitFor(() => { const r = id(page, "results"); return !r.hidden && r.dataset.status !== "pending"; }, ms, "the final result");
  const phenotypesRow = (page) => { const row = page.qa("#summary > div").find((x) => text(x.querySelector("dt")) === "Phenotypes"); return row ? text(row.querySelector("dd")) : ""; };

  // What a user sees of the provisional or the final result, as plain data.
  function look(page) {
    return Object.assign(snapshot(page), {
      data_status: id(page, "results").dataset.status || null,
      banner_hidden: id(page, "null-pending").hidden, banner_text: text(id(page, "null-pending-text")),
      run_button_hidden: id(page, "run-null").hidden, run_button_disabled: id(page, "run-null").getAttribute("aria-disabled"),
      null_status: text(id(page, "null-status")), export_disabled: EXPORTS.map((x) => id(page, x).getAttribute("aria-disabled")), copy_note: text(id(page, "copy-note")),
      active: active(page), z_cells: page.qa("#disease-list td.num").map((td) => text(td)).slice(0, 3), data_line: text(id(page, "data-line")),
    });
  }
  // A MutationObserver log of an element: [milliseconds since the start, text] at every change.
  function watchText(page, el, log) {
    const t0 = Date.now();
    new page.window.MutationObserver(() => { log.push([Date.now() - t0, text(el)]); }).observe(el, { childList: true, characterData: true, subtree: true });
  }

  // The first ranking is provisional (long idle time): what is on the page, what the export controls do, then the button runs the test.
  SCENARIOS.provisional_flow = async (spec) => {
    const page = await bootPage(Object.assign({ workers: true, idleMs: 600000 }, spec));
    // everything a user could read about the ranking while it is provisional, logged at every change
    const logs = { summary: [], announce: [], status: [], null_status: [], banner: [] };
    for (const [key, el] of [["summary", "summary"], ["announce", "result-announce"], ["status", "status"], ["null_status", "null-status"], ["banner", "null-pending-text"]]) {
      const node = id(page, el); // result-announce is made by the page at boot: watch the container until then
      if (node) watchText(page, node, logs[key]);
    }
    await firstRanking(page);
    watchText(page, id(page, "result-announce"), logs.announce);
    const d = page.document, out = {};
    out.provisional = look(page);
    const clips = page.clipboard.length, files = page.downloads.length;
    page.click(id(page, "copy-json")); await sleep(40);
    out.copy_refused = { note: text(id(page, "copy-note")), clipboard_added: page.clipboard.length - clips };
    page.click(id(page, "download-json")); page.click(id(page, "download-csv")); await sleep(40);
    out.download_refused = { files_added: page.downloads.length - files, note: text(id(page, "copy-note")) };
    page.click(d.querySelector("#disease-list .row-pick")); await sleep(10); // the evidence still works while the result is provisional
    out.evidence_rows = page.qa("#ev-table tbody tr").length;
    id(page, "run-null").focus();
    page.click(id(page, "run-null"));
    out.running = look(page);
    await finalResult(page); await sleep(40);
    out.final = look(page);
    out.export = await page.exportJson();
    out.logs = Object.fromEntries(Object.entries(logs).map(([k, v]) => [k, v.map((x) => x[1])]));
    out.page_errors = page.errors; page.close();
    return out;
  };

  // The idle time: a provisional result, then the test by itself, with the live region and the result's status logged.
  SCENARIOS.idle_flow = async (spec) => {
    const page = await bootPage(Object.assign({ workers: true, idleMs: 150 }, spec));
    const res = id(page, "results"), statuses = [], nullLog = [], t0 = Date.now();
    new page.window.MutationObserver(() => { const s = res.hidden ? "hidden" : res.dataset.status || null; if (!statuses.length || statuses[statuses.length - 1][1] !== s) statuses.push([Date.now() - t0, s]); })
      .observe(res, { attributes: true, attributeFilter: ["data-status", "hidden"] });
    watchText(page, id(page, "null-status"), nullLog);
    await firstRanking(page); await finalResult(page); await sleep(60);
    const out = { statuses: statuses.map((s) => s[1]), null_status_log: nullLog.map((l) => l[1]), final: look(page), idle_ms: page.window.GenoarchProgress.config.idleMs };
    out.page_errors = page.errors; page.close();
    return out;
  };

  // "Run the abstention test only when I press the button": a new list stays provisional, says so, and the button runs the test.
  SCENARIOS.manual_flow = async (spec) => {
    const page = await bootPage(Object.assign({ workers: true, idleMs: 60 }, spec));
    await page.booted();
    const out = {}, box = id(page, "null-manual");
    box.click(); // the Settings checkbox
    out.checkbox = { checked: box.checked, described_by: box.getAttribute("aria-describedby"), note: text(id(page, "null-manual-note")) };
    page.click(id(page, "clear-terms")); page.paste(spec.terms.join(" "));
    await page.waitFor(() => !id(page, "results").hidden && id(page, "results").dataset.status === "pending" && /^Provisional/.test(text(id(page, "null-status"))), 20000, "a provisional result in manual mode");
    await sleep(500); // well past the idle time
    out.waiting = look(page);
    page.click(id(page, "run-null"));
    await finalResult(page); await sleep(40);
    out.final = look(page);
    box.click(); // back to the automatic test
    out.unticked = box.checked;
    out.page_errors = page.errors; page.close();
    return out;
  };

  // An edit while the abstention test is running: the old test's result is dropped, the page ends on the final result of the new list.
  SCENARIOS.edit_flow = async (spec) => {
    const page = await bootPage(Object.assign({ workers: "slow", idleMs: 5 }, spec)); // a test that takes a while, so that the edit can come while it runs
    await page.booted();
    const out = { renders: [] };
    new page.window.MutationObserver(() => { out.renders.push(id(page, "results").dataset.status || null); }).observe(id(page, "results"), { attributes: true, attributeFilter: ["data-status"] });
    page.click(id(page, "clear-terms")); page.paste(spec.first.join(" "));
    await page.waitFor(() => /Computing abstention test/.test(text(id(page, "null-status"))), 20000, "the test of the first list");
    out.during = { null_status: text(id(page, "null-status")), banner: text(id(page, "null-pending-text")) };
    page.click(id(page, "clear-terms")); page.paste(spec.second.join(" ")); // the worker is busy with the first test
    const shown = () => page.qa("#term-list .t-id").map((x) => text(x)).sort().join(" ");
    await page.waitFor(() => shown() === spec.second.slice().sort().join(" ") && new RegExp(`^${spec.second.length} present`).test(phenotypesRow(page)) && id(page, "results").dataset.status !== "pending", 20000, "the final result of the second list");
    await sleep(60);
    out.export = await page.exportJson();
    out.final = look(page);
    out.page_errors = page.errors; page.close();
    return out;
  };

  // The export after each list, to compare the worker path with the main-thread path (the caller runs this twice, with and without spec.workers).
  SCENARIOS.export_lists = async (spec) => {
    const page = await bootPage(spec);
    await page.booted();
    const out = { docs: [await page.exportJson()] };
    for (const list of spec.lists) { await page.setTerms(list); out.docs.push(await page.exportJson()); }
    out.page_errors = page.errors; page.close();
    return out;
  };

  // The page on the main thread because the worker cannot be used (spec.workers: "throws", "script_error", "missing"), or because progress.js is blocked.
  SCENARIOS.fallback_flow = async (spec) => {
    const page = await bootPage(spec);
    await page.booted();
    const out = { look: look(page), has_progress: !!page.window.GenoarchProgress, footer: text(id(page, "footer-versions")) };
    out.export = await page.exportJson();
    await page.setTerms(spec.terms); // typing and pasting need the index tables on this thread
    out.after_paste = look(page);
    out.page_errors = page.errors; page.close();
    return out;
  };

  // The download of the index: the progress element, its text and the status line while the bytes arrive.
  SCENARIOS.progress_flow = async (spec) => {
    const page = await bootPage(spec);
    const box = id(page, "load-progress-box"), bar = id(page, "load-progress"), txt = id(page, "load-progress-text"), status = id(page, "status");
    const seen = [], statusLog = [];
    const grab = () => seen.push({ hidden: box.hidden, value: bar.hasAttribute("value") ? Number(bar.getAttribute("value")) : null, text: text(txt) });
    new page.window.MutationObserver(grab).observe(box, { attributes: true, subtree: true, childList: true, characterData: true });
    watchText(page, status, statusLog);
    await page.booted();
    const out = { seen, status_log: statusLog.map((l) => l[1]), hidden_at_end: box.hidden, bar_labelled_by: bar.getAttribute("aria-labelledby"), role: status.getAttribute("role"), final_status: text(status) };
    out.page_errors = page.errors; page.close();
    return out;
  };

  // The build identifier in the footer and in the export (F36).
  SCENARIOS.build_flow = async (spec) => {
    const page = await bootPage(spec);
    await page.booted();
    const out = { footer: text(id(page, "footer-versions")), requests: page.requests.filter((r) => /build/.test(r)) };
    const doc = await page.exportJson();
    out.export_commit = doc.provenance.tool_commit; out.tool_version = doc.provenance.tool_version;
    out.page_errors = page.errors; page.close();
    return out;
  };

  // F32 on a screen below 600 px (spec.narrow true) or above (false): the Jump to results bar and the foldable phenotype list.
  SCENARIOS.small_screen_flow = async (spec) => {
    const page = await bootPage(spec);
    const d = page.document, win = page.window, out = { steps: {} };
    const look2 = () => {
      const toggle = id(page, "toggle-terms"), fold = id(page, "term-fold"), bar = id(page, "jump-bar");
      return { bar_hidden: bar.hidden, bar_link: id(page, "jump-results").getAttribute("href"), toggle_hidden: toggle.hidden, toggle_text: text(toggle), expanded: toggle.getAttribute("aria-expanded"),
        controls: toggle.getAttribute("aria-controls"), controls_exist: !!d.getElementById(toggle.getAttribute("aria-controls")), collapsed: fold.classList.contains("is-collapsed"),
        fold_status: text(id(page, "fold-status")), term_rows: page.qa("#term-list li").length, active: active(page), results_hidden: id(page, "results").hidden,
        toggle_type: toggle.getAttribute("type"), toggle_tag: toggle.tagName };
    };
    out.before_boot = look2();
    await page.booted();
    out.steps.after_first_analysis = look2();
    page.click(id(page, "toggle-terms")); out.steps.after_toggle_open = look2();
    page.click(id(page, "toggle-terms")); out.steps.after_toggle_close = look2();
    page.click(id(page, "toggle-terms")); // open again, then a new list: the list is not folded again by the next ranking
    await page.analysis(() => { page.click(id(page, "clear-terms")); page.paste(spec.terms.join(" ")); });
    out.steps.after_edit_with_list_open = look2();
    const notPrevented = id(page, "jump-results").dispatchEvent(new win.MouseEvent("click", { bubbles: true, cancelable: true }));
    out.steps.after_jump = Object.assign(look2(), { default_prevented: !notPrevented, hash: win.location.hash });
    if (win.__setNarrow) { win.__setNarrow(!spec.narrow); out.steps.after_resize = look2(); win.__setNarrow(!!spec.narrow); out.steps.after_resize_back = look2(); }
    page.click(id(page, "clear-terms"));
    await page.waitFor(() => id(page, "results").hidden, 5000, "the results to go away with the last phenotype"); await sleep(30);
    out.steps.after_clear = look2();
    out.page_errors = page.errors; page.close();
    return out;
  };

  // F35: axe-core (a development dependency, spec.axePath) run on the booted page with a ranking on screen. jsdom has no layout, so the rules that need one
  // (colour contrast, target size) are not run here; they are what a real browser adds.
  SCENARIOS.axe_scan = async (spec) => {
    const page = await bootPage(spec);
    await page.booted();
    const w = page.window;
    w.eval(readFileSync(spec.axePath, "utf8"));
    const tags = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
    const res = await w.axe.run(w.document, { runOnly: { type: "tag", values: tags }, rules: { "color-contrast": { enabled: false }, "target-size": { enabled: false } } });
    const brief = (list) => list.map((v) => ({ id: v.id, impact: v.impact || null, nodes: v.nodes.length, targets: v.nodes.slice(0, 4).map((n) => n.target.join(" ")), help: v.help }));
    const out = { version: w.axe.version, violations: brief(res.violations), incomplete: brief(res.incomplete), passes: res.passes.length, page_errors: page.errors };
    page.close();
    return out;
  };

  // Focus inside the list when the first result comes in: the list is not folded from under the keyboard user.
  SCENARIOS.small_screen_focus = async (spec) => {
    const page = await bootPage(Object.assign({ narrow: true }, spec));
    const d = page.document;
    await page.waitFor(() => /HPO/.test(text(d.getElementById("footer-versions"))) || id(page, "status").classList.contains("error"), 20000, "boot");
    const ex = d.querySelector('[data-example="marfan"]'); if (ex && page.qa("#term-list li").length === 0) page.click(ex); // IMP12: the page starts empty (integration step, INT02)
    await page.waitFor(() => page.qa("#term-list li").length > 0 || id(page, "status").classList.contains("error"), 20000, "the example list");
    d.querySelector("#term-list button[data-status='absent']").focus(); // a keyboard user is inside the list
    await page.waitFor(() => !id(page, "results").hidden, 20000, "first ranking");
    await sleep(80);
    const fold = id(page, "term-fold");
    const out = { collapsed_while_focus_inside: fold.classList.contains("is-collapsed"), active: active(page), fold_status: text(id(page, "fold-status")) };
    d.getElementById("term-search").focus(); // focus leaves the list; the next ranking may fold it
    await page.analysis(() => { page.click(id(page, "clear-terms")); page.paste(spec.terms.join(" ")); });
    await sleep(40);
    out.later = { collapsed: fold.classList.contains("is-collapsed"), fold_status: text(id(page, "fold-status")), toggle: text(id(page, "toggle-terms")), active: active(page) };
    out.page_errors = page.errors; page.close();
    return out;
  };
}
