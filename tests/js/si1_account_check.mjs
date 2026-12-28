// Tests of the account access refusals preview (web/si1_account.html, web/js/si1_account.js; IMP100, task SI1-T13, partly; screen SC19).
// Run: GENOARCH_JSDOM_PREFIX=<folder with node_modules/jsdom> node --test tests/js/si1_account_check.mjs      Every value here is SYNTHETIC.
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
const SRC = JSON.parse(fs.readFileSync(path.join(root, "web", "data", "si1_account.synthetic.json"), "utf8"));
const REGISTER = fs.readFileSync(path.join(root, "docs", "impl", "IMP35", "SI1_message_register.snapshot.tsv"), "utf8").split("\n").map((l) => l.split("\t"));
const blocks = SRC.sections.flatMap((s) => s.blocks);

// The register text is read here from the committed snapshot, not from the page, so the page's rows are compared with the register itself.
function registerText(id) {
  const head = REGISTER[0], row = REGISTER.find((r) => r[0] === id);
  return row[head.indexOf("exact text")];
}
function expected(block) {
  return registerText(block.message).replace(/\{([^{}]+)\}/g, (_, k) => String(block.values[k]));
}

test("the data names only register rows that exist, with exactly the values their placeholders ask for", () => {
  assert.deepEqual(SRC.messages_used, blocks.map((b) => b.message));
  assert.ok(blocks.length >= 3);
  for (const b of blocks) {
    assert.ok(registerText(b.message), b.message);
    const names = [...registerText(b.message).matchAll(/\{([^{}]+)\}/g)].map((m) => m[1]);
    assert.deepEqual(Object.keys(b.values || {}).sort(), [...new Set(names)].sort(), b.message);
  }
  assert.deepEqual(SRC.spec_screens, ["SC19"]);
  assert.deepEqual(SRC.tasks, ["SI1-T13"]);
});

maybe("every text is the register's sentence word for word with its synthetic values marked; there is no control that could act", async () => {
  const { doc, result, log, close } = await bootPage("account");
  assert.equal(result.ok, true, JSON.stringify(result.errors));
  assert.equal(doc.querySelector("h1").textContent, "Account");
  const shown = [...doc.querySelectorAll("p[data-message]")];
  assert.deepEqual(shown.map((p) => p.getAttribute("data-message")), blocks.map((b) => b.message));
  shown.forEach((p, i) => assert.equal(p.textContent, expected(blocks[i]), blocks[i].message));
  shown.forEach((p, i) => assert.equal(p.querySelectorAll(".s1-syn").length, Object.keys(blocks[i].values || {}).length, blocks[i].message));  // each filled value is marked
  assert.equal(doc.querySelectorAll("button, input, select, textarea, form").length, 0);
  assert.ok([...doc.querySelectorAll("a[href]")].every((a) => /^(#[a-z0-9-]+|[a-z]+\.html(#[a-z]+)?)$/.test(a.getAttribute("href"))));  // page anchors and the site's own pages only
  assert.equal(doc.getElementById("s1-ruo").textContent, Core.RUO_LINE);
  assert.equal(doc.getElementById("s1-synthetic").textContent, "SYNTHETIC, not a real person");
  const sec = doc.getElementById("s1-sec-items").textContent;
  for (const b of blocks) assert.ok(sec.includes("Register message " + b.message), b.message);
  assert.equal(shown.length, 12);
  assert.equal(shown[4].textContent, "This action must be done by you in a signed-in browser session, not by a script or key.");
  assert.equal(shown[11].textContent, "The terms changed on 2026-12-01. Read and accept version 2026-12 yourself to continue; no run was started.");
  assert.deepEqual([log.net, log.storage, log.console, log.opened, log.timers], [[], [], [], [], []]);
  close();
});

maybe("a wording-lint hit in a register row stops the page: nothing half-built is shown", async () => {
  const first = await bootPage("account");
  const data = JSON.parse(JSON.stringify(first.w.GenoarchSi1Data.account));
  first.close();
  data.messages[0].text += " The result is positive.";
  const { doc, result, close } = await bootPage("account", { data });
  assert.equal(result.ok, false);
  assert.equal(doc.getElementById("s1-body").textContent, Core.PREVIEW.start_failed);
  close();
});

maybe("canary, auto start-up and missing data", async () => {
  const { w, doc, log, close } = await bootPage("account");
  assert.deepEqual(canaryTour(w, doc, log), []);
  close();
  const a = await bootPage("account", { auto: true });
  assert.equal(a.doc.querySelector("h1").textContent, "Account");
  a.close();
  const b = await bootPage("account", { auto: true, noData: true });
  assert.equal(b.doc.getElementById("s1-body").textContent, Core.PREVIEW.start_failed);
  b.close();
});
