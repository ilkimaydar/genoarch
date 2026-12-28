// Tests of the dossier refusals and release confirmation preview (web/si1_export.html, web/js/si1_export.js; IMP100, task SI1-T10, partly; screens SC17 and SC18).
// Run: GENOARCH_JSDOM_PREFIX=<folder with node_modules/jsdom> node --test tests/js/si1_export_check.mjs      Every pointer and value here is SYNTHETIC.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import path from "node:path";
import fs from "node:fs";
import { JSDOM, root, bootPage, canaryTour } from "./si1_harness.mjs";

const require = createRequire(import.meta.url);
const Core = require(path.join(root, "web", "js", "si1_core.js"));
globalThis.GenoarchSi1Core = Core;
const maybe = JSDOM ? test : (name) => test(name, { skip: "jsdom not found (set GENOARCH_JSDOM_PREFIX)" }, () => {});
const SRC = JSON.parse(fs.readFileSync(path.join(root, "web", "data", "si1_export.synthetic.json"), "utf8"));
const REGISTER = fs.readFileSync(path.join(root, "docs", "impl", "IMP35", "SI1_message_register.snapshot.tsv"), "utf8").split("\n").map((l) => l.split("\t"));
const IDS = [...Array(12).keys()].map((i) => `SI1-M${String(67 + i).padStart(3, "0")}`).concat(["SI1-M146"]);

// The register text is read here from the committed snapshot, not from the page, so the page's rows are compared with the register itself.
function registerText(id) {
  const head = REGISTER[0], row = REGISTER.find((r) => r[0] === id);
  return row[head.indexOf("exact text")];
}
function expected(block) {
  return registerText(block.message).replace(/\{([^{}]+)\}/g, (_, k) => String(block.values[k]));
}
const blocks = SRC.sections.flatMap((s) => s.blocks);

test("the data names exactly the twelve dossier refusals and the release confirmation, in the register's order", () => {
  assert.deepEqual(SRC.messages_used, IDS);
  assert.deepEqual(blocks.map((b) => b.message), IDS);
  for (const b of blocks) {
    const names = [...registerText(b.message).matchAll(/\{([^{}]+)\}/g)].map((m) => m[1]);
    assert.deepEqual(Object.keys(b.values || {}).sort(), [...new Set(names)].sort(), b.message);
  }
});

maybe("every refusal is the register's sentence word for word with its synthetic values marked; nothing can be exported or confirmed here", async () => {
  const { doc, result, log, close } = await bootPage("export");
  assert.equal(result.ok, true, JSON.stringify(result.errors));
  assert.equal(doc.querySelector("h1").textContent, "Dossier");
  const shown = [...doc.querySelectorAll("p[data-message]")];
  assert.deepEqual(shown.map((p) => p.getAttribute("data-message")), IDS);
  shown.forEach((p, i) => assert.equal(p.textContent, expected(blocks[i]), IDS[i]));
  assert.ok(shown.slice(0, 12).every((p) => p.textContent.startsWith("Dossier not assembled:")));
  assert.equal(shown[0].textContent, "Dossier not assembled: the research-use-only notice is missing or altered. Nothing was exported.");
  assert.ok(shown[6].textContent.endsWith("This dossier states no efficacy, dosing, eligibility or treatment recommendation."));
  assert.equal(shown[12].textContent, "Nothing was sent. This action covers one case, one version and one destination; confirm it for DESTINATION_A to prepare the file.");
  shown.forEach((p, i) => assert.equal(p.querySelectorAll(".s1-syn").length, Object.keys(blocks[i].values || {}).length, IDS[i]));  // each filled value is marked
  assert.equal(doc.querySelectorAll("button, input, select, textarea, form").length, 0);  // no export, no confirm, no field
  assert.ok([...doc.querySelectorAll("a[href]")].every((a) => /^(#[a-z0-9-]+|[a-z]+\.html(#[a-z]+)?)$/.test(a.getAttribute("href"))));  // page anchors and the site's own pages only
  assert.ok(doc.querySelector('a[href="#s1-sec-refused"]') && doc.querySelector('a[href="#s1-sec-release"]'));
  assert.ok(doc.getElementById("s1-sec-refused").textContent.includes("Register message SI1-M069. Filled values (SYNTHETIC): n, m, pointer."));
  assert.ok(doc.getElementById("s1-sec-refused").textContent.includes("Register message SI1-M067, word for word."));
  assert.deepEqual([log.net, log.storage, log.console, log.opened, log.timers], [[], [], [], [], []]);
  close();
});

maybe("a refusal text with a banned word that the register does not carry cannot be added: the lint still stops an altered sentence", async () => {
  const first = await bootPage("export");
  const data = JSON.parse(JSON.stringify(first.w.GenoarchSi1Data.export));
  first.close();
  data.messages.find((m) => m.id === "SI1-M073").text = data.messages.find((m) => m.id === "SI1-M073").text.replace("This dossier states no efficacy, dosing, eligibility or treatment recommendation.", "This dossier states a dosing recommendation.");
  const { doc, result, close } = await bootPage("export", { data });
  assert.equal(result.ok, false);
  assert.equal(doc.getElementById("s1-body").textContent, Core.PREVIEW.start_failed);
  close();
});

maybe("canary, auto start-up and missing data", async () => {
  const { w, doc, log, close } = await bootPage("export");
  assert.deepEqual(canaryTour(w, doc, log), []);
  close();
  const a = await bootPage("export", { auto: true });
  assert.equal(a.doc.querySelector("h1").textContent, "Dossier");
  a.close();
  const b = await bootPage("export", { auto: true, noData: true });
  assert.equal(b.doc.getElementById("s1-body").textContent, Core.PREVIEW.start_failed);
  b.close();
});
