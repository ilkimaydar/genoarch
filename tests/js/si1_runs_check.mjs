// Tests of the run history, replay and compare preview (web/si1_runs.html, web/js/si1_runs.js; IMP100, task SI1-T11; screen SC14).
// Run: GENOARCH_JSDOM_PREFIX=<folder with node_modules/jsdom> node --test tests/js/si1_runs_check.mjs      Every run, hash and difference here is SYNTHETIC.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import path from "node:path";
import fs from "node:fs";
import { JSDOM, root, bootPage, canaryTour } from "./si1_harness.mjs";

const require = createRequire(import.meta.url);
const Core = require(path.join(root, "web", "js", "si1_core.js"));
globalThis.GenoarchSi1Core = Core;
const Runs = require(path.join(root, "web", "js", "si1_runs.js"));
const X = JSON.parse(fs.readFileSync(path.join(root, "web", "data", "si1_runs.synthetic.json"), "utf8")).extra;
const maybe = JSDOM ? test : (name) => test(name, { skip: "jsdom not found (set GENOARCH_JSDOM_PREFIX)" }, () => {});
const A = "run_df3125029a50", B = "run_5b0c7e19a4d2", C = "run_c8a1d3f6e072";

test("the verdict classes are counted from the rows, and the counts are the wireframe's", () => {
  assert.deepEqual(Runs.countVerdicts(X.replay.rows), { identical: 3, tolerance: 1, reread: 1, differs: 1, unknown: 0 });
  assert.equal(Core.fillTemplate(X.replay.summary, Runs.countVerdicts(X.replay.rows)), "Replay finished. 3 identical, 1 within tolerance, 1 stored output re-read and not re-run, 1 differs.");
  assert.deepEqual(Runs.countVerdicts([{ verdict: "identical" }, { verdict: "cannot" }, { verdict: "__proto__" }, {}]), { identical: 1, tolerance: 0, reread: 0, differs: 0, unknown: 3 });
  assert.deepEqual(Runs.CLASSES, ["identical", "tolerance", "reread", "differs"]);
});

test("a tolerance verdict always shows its bound; a row with no bound or an unknown class is not a verdict", () => {
  const v = X.replay.verdicts;
  assert.equal(Runs.verdictText({ verdict: "tolerance", bound: "3.07e-15" }, v), "Within tolerance. Largest relative difference 3.07e-15.");
  assert.equal(Runs.verdictText({ verdict: "tolerance" }, v), null);
  assert.equal(Runs.verdictText({ verdict: "tolerance", bound: "" }, v), null);
  assert.equal(Runs.verdictText({ verdict: "cannot" }, v), null);
  assert.equal(Runs.verdictText({ verdict: "constructor" }, v), null);
  assert.equal(Runs.verdictText({ verdict: "differs" }, v), "Differs. See the differences");
  assert.equal(Runs.verdictText({ verdict: "reread" }, v), "Stored output re-read, not re-run");
});

test("two ticked runs make a pair whatever the order; inputs that differ are marked from the values, not from a stored flag", () => {
  assert.equal(Runs.pairKey(A, B), Runs.pairKey(B, A));
  assert.notEqual(Runs.pairKey(A, B), Runs.pairKey(A, C));
  assert.deepEqual([Runs.selection([]).ready, Runs.selection([A]).ready, Runs.selection([A, B]).ready, Runs.selection([A, B, C]).ready], [false, false, true, false]);
  assert.deepEqual(Runs.inputsRows(X.compare).map((r) => [r.cells[0], r.differs]), [["Case record (hash)", false], ["Run policy (hash)", false], ["HPO annotations", true], ["HPO ontology", true], ["gnomAD", false]]);
});

const names = (doc, el) => (el.getAttribute("aria-labelledby") || "").split(/\s+/).map((i) => doc.getElementById(i).textContent).join(" ");
const tick = (w, doc, id) => { const b = doc.getElementById("s1-pick-" + id); b.checked = !b.checked; b.dispatchEvent(new w.Event("change", { bubbles: true })); };

maybe("the history lists the three runs, newest first, each box named by its column and its run; nothing is ticked and Compare is off", async () => {
  const { doc, result, log, close } = await bootPage("runs");
  assert.equal(result.ok, true, JSON.stringify(result.errors));
  assert.equal(doc.querySelector("h1").textContent, "Runs of case SYN-0001");
  const t = doc.getElementById("s1-tbl-history");
  assert.equal(t.querySelector("caption").textContent, "Newest first.");
  assert.deepEqual([...t.querySelectorAll("thead th")].map((c) => c.textContent), ["Select", "Run", "Started", "Knowledge as of", "Result", "Credits settled", "Board state"]);
  const rows = [...t.querySelectorAll("tbody tr")];
  assert.deepEqual(rows.map((r) => r.querySelector("th").textContent), [A, B, C]);
  assert.deepEqual(rows[1].querySelectorAll("td")[2].textContent, "2024-06-01, approximate (stale)");
  assert.deepEqual([...rows[0].querySelectorAll("td")].slice(3).map((c) => c.textContent), ["Partly complete: 4 answered, 1 declined, 1 not allowed", "12", "Current"]);
  assert.equal(names(doc, doc.getElementById("s1-pick-" + A)), "Select " + A);
  assert.ok(rows.every((r) => r.querySelector("input[type=checkbox]").checked === false));
  const compare = doc.getElementById("s1-compare");
  assert.equal(compare.disabled, true);
  assert.equal(compare.textContent, "Compare");
  assert.equal(doc.getElementById("s1-selected-status").textContent, "");
  assert.equal(t.closest(".s1-scroll").getAttribute("aria-label"), "Newest first.");
  assert.deepEqual([log.net, log.storage, log.console, log.opened, log.timers], [[], [], [], [], []]);
  close();
});

maybe("ticking two runs turns Compare on with the plural-safe label and the status line; a third box waits; un-ticking turns it off", async () => {
  const { w, doc, close } = await bootPage("runs");
  const compare = doc.getElementById("s1-compare"), status = doc.getElementById("s1-selected-status");
  tick(w, doc, B);
  assert.equal(compare.disabled, true);
  assert.equal(compare.textContent, "Compare");
  assert.equal(status.textContent, "");  // never "1 runs selected"
  tick(w, doc, A);
  assert.equal(compare.disabled, false);
  assert.equal(compare.textContent, "Compare the 2 selected runs");
  assert.equal(status.textContent, "2 runs selected. Nothing runs when you compare; it only reads the two records.");
  assert.equal(doc.getElementById("s1-pick-" + C).disabled, true);
  assert.equal(doc.getElementById("s1-pick-" + A).disabled, false);
  tick(w, doc, B);
  assert.equal(compare.disabled, true);
  assert.equal(compare.textContent, "Compare");
  assert.equal(doc.getElementById("s1-pick-" + C).disabled, false);
  assert.equal(status.textContent, "");
  close();
});

maybe("comparing the stored pair lists inputs first, then the items that differ, with the inputs that could explain each; it scores nothing", async () => {
  const { w, doc, log, close } = await bootPage("runs");
  tick(w, doc, B); tick(w, doc, A);  // ticked in the opposite order: the record decides left and right
  doc.getElementById("s1-compare").click();
  const res = doc.getElementById("s1-slot-compare-result");
  assert.equal(doc.getElementById("s1-compare-line").textContent, "Left: run_df3125029a50 (latest releases). Right: run_5b0c7e19a4d2 (as of 2024-06-01, approximate).");
  assert.ok(res.textContent.includes("The comparison lists differences. It does not score them or say which run is better."));
  const heads = [...res.querySelectorAll("h3")].map((e) => e.textContent);
  assert.deepEqual(heads, ["What was different going in", "What came out differently, by step"]);  // inputs before outputs
  const inp = [...doc.querySelectorAll("#s1-tbl-inputs tbody tr")];
  assert.deepEqual(inp.map((r) => [...r.children].map((c) => c.textContent)), [
    ["Case record (hash)", "7e41b0c9d3a2", "7e41b0c9d3a2", "Same"], ["Run policy (hash)", "b19f4a6c0e58", "b19f4a6c0e58", "Same"],
    ["HPO annotations", "v2026-09-02", "v2024-04-26", "Different"], ["HPO ontology", "v2026-09-01", "v2024-04-26", "Different"], ["gnomAD", "v4.1", "v4.1", "Same"]]);
  assert.deepEqual(inp.map((r) => r.getAttribute("data-differs")), [null, null, "true", "true", null]);
  const out = [...doc.querySelectorAll("#s1-tbl-outputs tbody tr")].map((r) => [...r.children].map((c) => c.textContent));
  assert.deepEqual(out, [["Step 1", "Top-ranked disease", "DISEASE_A", "DISEASE_B", "HPO annotations, HPO ontology"], ["Step 1", "Confidence in top-ranked disease", "0.91", "0.62", "HPO annotations, HPO ontology"],
    ["Step 6", "Status", "Answered", "Declined to answer: calibration gate", "HPO annotations"]]);
  assert.ok(res.textContent.includes('shown as a difference of status, never as "missing"'));
  assert.ok(!/\bscore[sd]?\b.*\b\d/.test(res.textContent.replace("It does not score them", "")));
  assert.equal(doc.getElementById("s1-live").textContent, "Left: run_df3125029a50 (latest releases). Right: run_5b0c7e19a4d2 (as of 2024-06-01, approximate).");
  assert.deepEqual([log.net, log.storage], [[], []]);
  close();
});

maybe("any other pair says the preview holds one comparison only, and shows no table", async () => {
  const { w, doc, close } = await bootPage("runs");
  tick(w, doc, A); tick(w, doc, C);
  doc.getElementById("s1-compare").click();
  const res = doc.getElementById("s1-slot-compare-result");
  assert.equal(res.textContent, Core.PREVIEW.one_pair);
  assert.equal(res.querySelectorAll("table").length, 0);
  tick(w, doc, C);  // changing the selection clears the answer
  assert.equal(res.textContent, "");
  close();
});

maybe("the replay report: six steps, each verdict in words with its bound, the summary counted from the rows, and the standing sentences", async () => {
  const { doc, close } = await bootPage("runs");
  assert.equal(doc.getElementById("s1-replay-summary").textContent, "Replay finished. 3 identical, 1 within tolerance, 1 stored output re-read and not re-run, 1 differs.");
  const t = doc.getElementById("s1-tbl-replay");
  assert.equal(t.querySelector("caption").textContent, "Replay of run_df3125029a50 on its own pins.");
  const rows = [...t.querySelectorAll("tbody tr")].map((r) => [...r.children].map((c) => c.textContent));
  assert.deepEqual(rows.map((r) => [r[0], r[4]]), [["Step 3: Annotation and filtering", "Identical"], ["Step 5: Reconciliation", "Within tolerance. Largest relative difference 3.07e-15."],
    ["Step 6: Mechanism evidence", "Identical"], ["Step 8: Routing", "Identical"], ["Step 9: Target assessment", "Stored output re-read, not re-run"], ["Step 4: Pathogenicity", "Differs. See the differences"]]);
  assert.deepEqual(rows[1], ["Step 5: Reconciliation", "Tolerance: numbers must agree within 1e-12 (relative).", "0eb77abc988a", "6ddf1d0ca83b", "Within tolerance. Largest relative difference 3.07e-15."]);
  assert.equal(doc.getElementById("s1-replay-5").getAttribute("data-differs"), "true");  // a difference is marked in words and by border, not by colour alone
  const sec = doc.getElementById("s1-sec-report").textContent;
  assert.ok(sec.includes("Reproduced is not the same as valid. A replay shows that the same inputs gave the same output; it does not show that the output is right."));
  assert.ok(sec.includes("Hashes are shortened to 12 characters; invented values."));
  assert.equal(doc.querySelector("[data-message=SI1-M133]").textContent, "This stored run cannot be re-run exactly. ExampleDB release R12 is no longer available from its publisher and no copy is held. The stored result is unchanged. Supply a file whose SHA-256 starts 0f3a9c51d2e7, or accept a new run on the nearest release, labelled approximate.");
  close();
});

maybe("replay and as-of are two separate actions; both buttons are inert and start nothing", async () => {
  const { doc, log, close } = await bootPage("runs");
  const rows = [...doc.querySelectorAll("#s1-tbl-actions tbody tr")];
  assert.equal(rows.length, 2);
  assert.deepEqual(rows.map((r) => r.querySelector("th").textContent), ["Replay", "Run again as of another day"]);
  const [replay, asof] = [doc.getElementById("s1-action-replay"), doc.getElementById("s1-action-asof")];
  assert.ok(replay.textContent.startsWith("Replay run_df3125029a50 "));
  assert.ok(asof.textContent.startsWith("Choose a day "));
  assert.notEqual(replay, asof);
  const before = doc.getElementById("s1-tbl-history").outerHTML;
  for (const b of [replay, asof]) { b.click(); assert.equal(b.getAttribute("aria-disabled"), "true"); assert.equal(doc.getElementById("s1-live").textContent, Core.PREVIEW.inert); }
  assert.equal(doc.getElementById("s1-tbl-history").outerHTML, before);
  assert.equal(doc.getElementById("s1-sec-actions").textContent.includes("starts only when you confirm"), true);
  assert.deepEqual([log.net, log.storage, log.opened], [[], [], []]);
  close();
});

maybe("the older-run banner and the third-party verification text are shown; the register text is word for word", async () => {
  const { doc, close } = await bootPage("runs");
  const older = doc.getElementById("s1-older");
  assert.ok(older.textContent.includes("You are reading run_5b0c7e19a4d2. It was replaced by run_df3125029a50 on 2026-12-23 and is shown read-only."));
  assert.equal(doc.getElementById("s1-open-board").getAttribute("aria-disabled"), "true");
  assert.equal(doc.querySelector("[data-message=SI1-M159]").textContent, "This run used a case you do not have. Verify the record, or replay on a public or synthetic input.");
  assert.ok(doc.getElementById("s1-sec-others").textContent.includes("planned for the second release"));
  close();
});

maybe("data that the script cannot wire (an unknown verdict class) leaves only the could-not-start sentence", async () => {
  const first = await bootPage("runs");
  const data = JSON.parse(JSON.stringify(first.w.GenoarchSi1Data.runs));
  first.close();
  data.extra.replay.rows[0].verdict = "cannot";
  const { doc, result, close } = await bootPage("runs", { data });
  assert.equal(result.ok, false);
  assert.equal(doc.getElementById("s1-body").textContent, Core.PREVIEW.start_failed);
  assert.equal(doc.querySelectorAll("table, button").length, 0);
  close();
});

maybe("canary and structure: nothing leaves the page; tables have captions and row headers", async () => {
  const { w, doc, log, close } = await bootPage("runs");
  tick(w, doc, A); tick(w, doc, B);
  doc.getElementById("s1-compare").click();
  assert.deepEqual(canaryTour(w, doc, log), []);
  for (const t of doc.querySelectorAll("table")) { assert.ok(t.querySelector("caption"), t.id); assert.ok(t.querySelector("tbody th[scope=row]"), t.id); }
  close();
});

maybe("auto start-up and missing data", async () => {
  const a = await bootPage("runs", { auto: true });
  assert.equal(a.doc.querySelector("h1").textContent, "Runs of case SYN-0001");
  assert.ok(a.doc.getElementById("s1-compare"));
  a.close();
  const b = await bootPage("runs", { auto: true, noData: true });
  assert.equal(b.doc.getElementById("s1-body").textContent, Core.PREVIEW.start_failed);
  b.close();
});
