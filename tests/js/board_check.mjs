// Node tests for the case board preview (IMP35): the data schema and its mutation tests, templates, the register copied word for word, the status rules,
// the cards, filtering and wording. No DOM and no jsdom. Run: node --test tests/js/board_check.mjs
// Nothing here touches the network; every case in the data is SYNTHETIC.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const require = createRequire(import.meta.url);
const B = require(path.join(root, "web", "js", "board.js"));
const DATA = require(path.join(root, "web", "js", "board_data.js"));
const clone = (x) => JSON.parse(JSON.stringify(x));
const read = (...p) => fs.readFileSync(path.join(root, ...p), "utf8");

// The register, read again here with plain string splitting (not the generator's reader).
const TSV_PATH = path.join("docs", "impl", "IMP35", "SI1_message_register.snapshot.tsv");
const TSV = read(TSV_PATH);
const REG = TSV.split("\n").filter((l) => l.length).map((l) => l.split("\t"));
const REG_HEAD = REG.shift();
const NO_TEXT = "[NO EXACT TEXT IN SPEC]";
const ROAD = JSON.parse(read("web", "data", "roadmap.json"));
const APP = read("web", "js", "app.js");
const ownFill = (text, values) => text.replace(/\{([A-Za-z_][A-Za-z0-9_]*)\}/g, (m, n) => (Object.prototype.hasOwnProperty.call(values, n) ? String(values[n]) : m));
const sentences = (t) => t.split(/(?<=[.!?])\s+/).filter((s) => s.trim());

// ------------------------------------------------------------------ the data and its validator
test("the embedded data passes its own validator", () => {
  const r = B.validateData(DATA);
  assert.deepEqual(r.errors, []);
  assert.equal(r.ok, true);
});

const MUTATIONS = [
  ["wrong schema name", (d) => { d.schema = "other"; }, /schema must be/],
  ["wrong schema version", (d) => { d.schema_version = "2.0"; }, /schema_version/],
  ["research-use-only line altered", (d) => { d.page.ruo.text = "Research use only."; }, /research-use-only line/],
  ["page text without a source", (d) => { d.page.preview.source = ""; }, /page\.preview: source missing/],
  ["a card with an unknown state", (d) => { d.cards[0].state = "glowing"; }, /state is not one of the eight/],
  ["a card part outside the anatomy", (d) => { d.cards[0].parts.mood = [{ text: "x", source: "y" }]; }, /not a part of the card/],
  ["a card block without a source", (d) => { d.cards[0].parts.verdict[0].source = ""; }, /source missing/],
  ["an empty part", (d) => { d.cards[0].parts.evidence = []; }, /empty/],
  ["a card that uses a held message", (d) => { d.cards[2].parts.banner = [{ message: "SI1-M031", values: { gene: "g", disease: "d", p1: "1", tau: "2", alpha: "3", next_evidence: "x" }, source: "register" }]; }, /may not be used on a card/],
  ["a card that uses a row with no text", (d) => { d.cards[2].parts.banner = [{ message: "SI1-M043", values: {}, source: "register" }]; }, /may not be used on a card/],
  ["a card that uses a changed Step 1 message", (d) => { d.cards[2].parts.banner = [{ message: "SI1-M005", values: {}, source: "register" }]; }, /may not be used on a card/],
  ["a card that uses a message that is not in the register", (d) => { d.cards[2].parts.banner = [{ message: "SI1-M999", values: {}, source: "register" }]; }, /not in the register/],
  ["a placeholder left unfilled", (d) => { delete d.cards[2].parts.banner[0].values.lb; }, /unfilled placeholder lb/],
  ["a value for a name the message does not have", (d) => { d.cards[2].parts.banner[0].values.extra = "1"; }, /value extra is not a placeholder/],
  ["an action that links off the site", (d) => { d.cards[4].parts.actions[0].href = "https://example.invalid/x"; }, /this site only/],
  ["an action without a kind", (d) => { d.cards[0].parts.actions[0].kind = "submit"; }, /action needs a kind/],
  ["the states out of order", (d) => { d.states.reverse(); }, /states must be/],
  ["the part order changed", (d) => { d.part_order.reverse(); }, /part_order must be/],
  ["a not-connected row that says connected", (d) => { d.not_connected[0].state = "Connected"; }, /not_connected\[0\]/],
  ["no not-connected rows", (d) => { d.not_connected = []; }, /not_connected missing/],
  ["a summary line that does not say not connected", (d) => { d.summary[0].text = "Class C0."; }, /summary\[0\]/],
  ["a duplicate message id", (d) => { d.messages[1].id = d.messages[0].id; }, /duplicate or missing id/],
  ["a malformed message id", (d) => { d.messages[0].id = "M1"; }, /id is not SI1-Mnnn/],
  ["a status outside the five", (d) => { d.messages[0].status = "TRUE"; }, /status is not one of/],
  ["NO_TEXT on a row that has text", (d) => { d.messages.find((m) => m.status === "SPECIFIED").status = "NO_TEXT"; }, /NO_TEXT must be exactly/],
  ["text on a row that is NO_TEXT", (d) => { d.messages.find((m) => m.status === "NO_TEXT").text = "invented"; }, /NO_TEXT must be exactly/],
  ["a status without a reason", (d) => { d.messages[0].status_reason = ""; }, /status_reason missing/],
  ["register counts that do not match the rows", (d) => { d.register.rows = 173; }, /register\.rows/],
  ["status counts that do not match the rows", (d) => { d.register.by_status.LIVE += 1; }, /by_status/],
  // V17-IMP35-002: every lookup table that the page indexes while drawing must exist and hold what is looked up in it.
  ["a status id that messages use missing from the statuses table", (d) => { d.statuses = d.statuses.filter((s) => s.id !== "HELD"); }, /statuses must be/],
  ["a status without its meaning", (d) => { d.statuses[0].meaning = ""; }, /statuses\[0\]/],
  ["no statuses table", (d) => { delete d.statuses; }, /statuses must be/],
  ["a part of the card without its label", (d) => { delete d.part_labels.evidence; }, /part_labels must name every part/],
  ["no part labels", (d) => { delete d.part_labels; }, /part_labels must name every part/],
  ["a state without its labels", (d) => { delete d.states[1].labels; }, /states\[1\]: labels, border, from and shows/],
  ["a state with an empty border word", (d) => { d.states[2].border = ""; }, /states\[2\]/],
  ["a message without its step", (d) => { delete d.messages[3].step; }, /messages\[3\]: step, audience, code, note and tags/],
  ["a message whose tags are not a list", (d) => { d.messages[4].tags = "x"; }, /messages\[4\]: step, audience, code, note and tags/],
  ["no run controls", (d) => { delete d.run_controls; }, /run_controls: announce, hint and buttons/],
  ["a run button without a label", (d) => { delete d.run_controls.buttons[0].label; }, /run_controls: announce, hint and buttons/],
  ["no list of roadmap steps", (d) => { delete d.steps; }, /roadmap and steps/],
  ["a roadmap step without its release", (d) => { delete d.steps[2].release; }, /roadmap and steps/],
  ["no roadmap caveat", (d) => { delete d.roadmap.caveat; }, /roadmap and steps/],
  ["no state note", (d) => { delete d.state_note; }, /state_note missing/],
  ["no summary list", (d) => { delete d.summary; }, /summary missing/],
  ["no cards list", (d) => { delete d.cards; }, /cards missing/],
  ["a card without an id", (d) => { delete d.cards[0].id; }, /cards\[0\]: id is required/],
];
for (const [name, mutate, expect] of MUTATIONS) {
  test(`mutation: ${name} is refused`, () => {
    const d = clone(DATA);
    mutate(d);
    const r = B.validateData(d);
    assert.equal(r.ok, false);
    assert.ok(r.errors.some((e) => expect.test(e)), r.errors.join(" | "));
  });
}
test("a non-object is refused", () => { assert.equal(B.validateData(null).ok, false); assert.equal(B.validateData([]).ok, false); });

// ------------------------------------------------------------------ templates
test("splitPlaceholders: plain text, one token, two tokens, nested braces, empty string", () => {
  assert.deepEqual(B.splitPlaceholders("no tokens"), [{ t: "text", v: "no tokens" }]);
  assert.deepEqual(B.splitPlaceholders("a {x} b"), [{ t: "text", v: "a " }, { t: "ph", v: "{x}" }, { t: "text", v: " b" }]);
  assert.deepEqual(B.splitPlaceholders("{x}{y}").map((s) => s.v), ["{x}", "{y}"]);
  assert.equal(B.splitPlaceholders("{is absent | conflicts ({classes})}").map((s) => s.v).join(""), "{is absent | conflicts ({classes})}");
  assert.deepEqual(B.splitPlaceholders(""), []);
});
test("fillTemplate fills only the names given and leaves every other token visible", () => {
  assert.equal(B.fillTemplate("a {x} {y}", { x: "1" }), "a 1 {y}");
  assert.equal(B.fillTemplate("a {x}", {}), "a {x}");
  assert.equal(B.fillTemplate("{1 - alpha}", { alpha: "x" }), "{1 - alpha}", "a token that is an expression is not a name");
  assert.equal(B.fillTemplate("{x}", { x: "{y}" }), "{y}", "a value is not read again as a token");
});
test("fillSegments marks the filled parts as synthetic with the name", () => {
  const segs = B.fillSegments("a {x} b", { x: "7" });
  assert.deepEqual(segs[1], { t: "syn", v: "7", name: "x" });
});
test("placeholderNames lists named tokens once and skips expressions", () => {
  assert.deepEqual(B.placeholderNames("{a} {b} {a} {1 - alpha} {12 characters}"), ["a", "b"]);
});
test("with no values, the segments of every message join back to its exact text", () => {
  for (const m of DATA.messages) assert.equal(B.fillTemplate(m.text, {}), m.text, m.id);
});
test("the glyph rule turns the outbound-arrow glyph into the word link and changes nothing else", () => {
  const rule = DATA.glyph_rule;
  assert.equal(B.shown("OMIM:154700 \u2197", rule), "OMIM:154700 link");
  assert.equal(B.shown("plain", rule), "plain");
  const touched = DATA.messages.filter((m) => B.shown(m.text, rule) !== m.text).map((m) => m.id);
  assert.deepEqual(touched, ["SI1-M155"]);
});

// ------------------------------------------------------------------ the register, word for word
test("the register snapshot has the eight columns and 174 rows; 150 have text and 24 have none", () => {
  assert.deepEqual(REG_HEAD, ["id", "source spec and section", "code", "exact text", "trigger", "step or layer", "audience", "plain-language note"]);
  assert.equal(REG.length, 174);
  assert.equal(REG.filter((r) => r[3] !== NO_TEXT).length, 150);
  assert.equal(REG.filter((r) => r[3] === NO_TEXT).length, 24);
});
test("the data holds one message per register row, in order, with the text word for word", () => {
  assert.equal(DATA.messages.length, REG.length);
  REG.forEach((r, i) => {
    const m = DATA.messages[i];
    assert.equal(m.id, r[0]);
    assert.equal(m.spec, r[1]);
    assert.equal(m.code, r[2]);
    assert.equal(m.text, r[3] === NO_TEXT ? "" : r[3], r[0]);
    assert.equal(m.trigger, r[4]);
    assert.equal(m.step, r[5]);
    assert.equal(m.audience, r[6]);
  });
});
test("the digest in the data is the SHA-256 of the snapshot file", () => {
  assert.equal(DATA.register.source_digest, crypto.createHash("sha256").update(fs.readFileSync(path.join(root, TSV_PATH))).digest("hex"));
  assert.equal(DATA.register.file, TSV_PATH.split(path.sep).join("/"));
});
test("when the planning copy of the register is present it is the same file", (t) => {
  // The planning folder is not part of the repository: GENOARCH_PLANNING_DIR names the folder that holds stages/.
  const dir = process.env.GENOARCH_PLANNING_DIR || "";
  const planned = dir ? path.join(dir, "stages", "SI1_message_register.tsv") : "";
  if (!planned || !fs.existsSync(planned)) { t.skip("GENOARCH_PLANNING_DIR is not set, or the planned register is not in it (stages/SI1_message_register.tsv)"); return; }
  assert.equal(crypto.createHash("sha256").update(fs.readFileSync(planned)).digest("hex"), DATA.register.source_digest);
});
test("no message text is invented: every placeholder name in the data comes from the text", () => {
  for (const m of DATA.messages) assert.deepEqual(m.placeholders, B.placeholderNames(m.text), m.id);
});

// ------------------------------------------------------------------ status rules ("true today")
const HELD_IDS = ["SI1-M003", "SI1-M031", "SI1-M041", "SI1-M085", "SI1-M134", "SI1-M138", "SI1-M153", "SI1-M157", "SI1-M163"];
const fragmentsOf = (text) => text.split(/\{[^{}]*\}/).map((f) => f.trim()).filter((f) => f.length >= 6);
test("every row has exactly one of the five statuses and the counts add up", () => {
  const c = B.statusCounts(DATA.messages);
  assert.equal(Object.values(c).reduce((a, b) => a + b, 0), 174);
  assert.deepEqual(c, DATA.register.by_status);
  for (const m of DATA.messages) assert.ok(B.STATUS_IDS.includes(m.status), m.id);
});
test("NO_TEXT is exactly the 24 rows with no text in the register", () => {
  const gaps = REG.filter((r) => r[3] === NO_TEXT).map((r) => r[0]);
  assert.deepEqual(DATA.messages.filter((m) => m.status === "NO_TEXT").map((m) => m.id), gaps);
});
test("LIVE rows are found word for word in the live Step 1 script, and CHANGED rows are not", () => {
  const step1 = DATA.messages.filter((m) => m.spec.startsWith("repo web/js/app.js"));
  assert.equal(step1.length, 7);
  for (const m of step1) {
    const found = fragmentsOf(m.text).every((f) => APP.includes(f));
    assert.equal(m.status, found ? "LIVE" : "CHANGED", m.id);
  }
  assert.deepEqual(step1.filter((m) => m.status === "LIVE").map((m) => m.id), ["SI1-M006", "SI1-M009", "SI1-M010"]);
  assert.deepEqual(step1.filter((m) => m.status === "CHANGED").map((m) => m.id), ["SI1-M004", "SI1-M005", "SI1-M007", "SI1-M008"]);
});
test("only Step 1 rows can be LIVE or CHANGED", () => {
  for (const m of DATA.messages) if (m.status === "LIVE" || m.status === "CHANGED") assert.ok(m.spec.startsWith("repo web/js/app.js"), m.id);
});
test("HELD is the nine named rows, each with a reason that cites a conflict tag, a wording rule or says it is an example", () => {
  assert.deepEqual(DATA.messages.filter((m) => m.status === "HELD").map((m) => m.id), HELD_IDS);
  for (const m of DATA.messages.filter((x) => x.status === "HELD")) assert.match(m.status_reason, /\(K\d+\)|\(SCOPE02-\d+\)|example/i, m.id);
});
test("every other row with text is SPECIFIED, so the page claims no connection for it", () => {
  const rest = DATA.messages.filter((m) => !["NO_TEXT", "LIVE", "CHANGED", "HELD"].includes(m.status));
  assert.equal(rest.length, 174 - 24 - 3 - 4 - 9);
  for (const m of rest) { assert.equal(m.status, "SPECIFIED"); assert.match(m.status_reason, /nothing connected to this page produces it/i); }
});
test("the 79.5 percent of the Step 1 number label is the repository's own figure", () => {
  const m = DATA.messages.find((x) => x.id === "SI1-M149");
  assert.equal(m.text, "latest-release, 79.5% own-source overlap");
  const card = JSON.parse(read("web", "data", "method_card.json"));
  const text = JSON.stringify(card);
  const found = /for ([\d,]+) of the ([\d,]+) test cases \(79\.5%\)/.exec(text);
  assert.ok(found, "the method card states the overlap");
  const [a, b] = [Number(found[1].replace(/,/g, "")), Number(found[2].replace(/,/g, ""))];
  assert.equal((100 * a / b).toFixed(1), "79.5");
  assert.equal(m.status, "SPECIFIED", "the live page does not print the fixed phrase, so it is not LIVE");
});

// ------------------------------------------------------------------ cards
test("there are eight cards and each of the eight states appears exactly once", () => {
  assert.equal(DATA.cards.length, 8);
  assert.deepEqual(DATA.cards.map((c) => c.state).sort(), [...B.STATE_IDS].sort());
});
test("each card's label is one of the labels of its state in the states table", () => {
  const byId = Object.fromEntries(DATA.states.map((s) => [s.id, s]));
  for (const c of DATA.cards) assert.ok(byId[c.state].labels.includes(c.label), c.id);
});
test("each card heading is the roadmap's own step name and its where line states the roadmap's status", () => {
  const rows = Object.fromEntries(ROAD.rows.filter((r) => r.kind === "Step").map((r) => [r.id, r]));
  for (const c of DATA.cards) {
    const r = rows[c.step];
    assert.ok(c.heading.startsWith(`Step ${c.step}. ${r.name}`), c.id);
    assert.ok(c.where.text.includes(`Roadmap status of this step: ${r.status}`), c.id);
    assert.ok(c.where.text.includes("SYNTHETIC card: nothing ran here."), c.id);
  }
});
test("cardModel lists the parts in the fixed order, never reordered, and always starts with the where line", () => {
  for (const c of DATA.cards) {
    const m = B.cardModel(c, DATA);
    const names = m.parts.map((p) => p.part);
    assert.equal(names[0], "where");
    const idx = names.map((n) => B.PART_ORDER.indexOf(n));
    assert.ok(idx.every((v, i) => v >= 0 && (i === 0 || v > idx[i - 1])), `${c.id}: ${names.join(",")}`);
  }
});
test("a card uses only messages that are LIVE or SPECIFIED, filled for every placeholder", () => {
  const idx = B.messageIndex(DATA);
  for (const c of DATA.cards) for (const blocks of Object.values(c.parts)) for (const b of blocks) {
    if (!("message" in b)) continue;
    const m = idx[b.message];
    assert.ok(B.USABLE_ON_A_CARD.includes(m.status), `${c.id} ${m.id}`);
    assert.deepEqual(Object.keys(b.values).sort(), B.placeholderNames(m.text).sort(), `${c.id} ${m.id}`);
  }
});
test("the text of a message block equals the register text filled by an independent filler", () => {
  const idx = B.messageIndex(DATA);
  for (const c of DATA.cards) {
    const model = B.cardModel(c, DATA);
    for (const p of model.parts) for (const [i, blk] of p.blocks.entries()) {
      if (blk.kind !== "message") continue;
      const src = c.parts[p.part][i];
      assert.equal(blk.plain, ownFill(B.shown(idx[src.message].text, DATA.glyph_rule), src.values), `${c.id} ${src.message}`);
      assert.ok(!/\{[A-Za-z_]+\}/.test(blk.plain), `${c.id} leaves a token open`);
    }
  }
});
test("no card prints a real accuracy figure: the headline numbers and their strict partners appear nowhere in the data", () => {
  const flat = JSON.stringify(DATA);
  for (const n of ["0.613", "0.658", "0.232", "0.305", "61.3", "65.8", "23.2", "30.5"]) assert.ok(!flat.includes(n), n);
});
test("every card says it is synthetic and no card claims that anything ran", () => {
  for (const c of DATA.cards) {
    const model = B.cardModel(c, DATA);
    const all = model.parts.flatMap((p) => p.blocks.map((b) => b.plain)).join(" ");
    assert.match(all, /SYNTHETIC|synthetic|invented|Synthetic/, c.id);
    assert.ok(!/\b(?:ran at|finished at|completed)\b/i.test(all), c.id);
  }
});
test("the running card says nothing is running", () => {
  const model = B.cardModel(DATA.cards.find((c) => c.state === "running"), DATA);
  const all = model.parts.flatMap((p) => p.blocks.map((b) => b.plain)).join(" ");
  assert.match(all, /Synthetic: nothing is running/);
});
test("the declined card has both what it does not mean and what would change it", () => {
  const c = DATA.cards.find((x) => x.state === "abstained");
  assert.ok(c.parts.not_mean && c.parts.would_change);
  const model = B.cardModel(c, DATA);
  assert.match(model.parts.find((p) => p.part === "not_mean").blocks[0].plain, /does not mean that nothing is wrong/);
});
test("the stateSummary sentence counts every card by label", () => {
  assert.equal(B.stateSummary(DATA.cards), "8 synthetic cards: 1 Answered, 1 Out of date, 1 Declined to answer, 1 Ready, 1 Not allowed, 1 Error, 1 Running, 1 Replaced by a newer run.");
});

// ------------------------------------------------------------------ what is not connected
test("every not-connected row and every summary line says Not connected", () => {
  for (const r of DATA.not_connected) assert.equal(r.state, "Not connected");
  for (const r of DATA.summary) assert.match(r.text, /^Not connected\./);
  assert.ok(DATA.not_connected.length >= 10);
});
test("the steps row reports the roadmap's own counts", () => {
  const counts = {};
  for (const r of ROAD.rows) counts[r.status] = (counts[r.status] || 0) + 1;
  assert.deepEqual(DATA.roadmap.counts.by_status, counts);
  const row = DATA.not_connected.find((r) => r.item === "Steps (all of them)");
  for (const [k, n] of Object.entries(counts)) assert.ok(row.detail.includes(`${n} ${k}`), k);
});
test("the data lists every step of the roadmap with the roadmap's name, status and release", () => {
  const steps = ROAD.rows.filter((r) => r.kind === "Step");
  assert.equal(DATA.steps.length, steps.length);
  steps.forEach((r, i) => { assert.equal(DATA.steps[i].name, r.name); assert.equal(DATA.steps[i].status, r.status); assert.equal(DATA.steps[i].release, r.release); });
  assert.equal(DATA.steps.filter((s) => s.status === "Built").length, 1);
});

// ------------------------------------------------------------------ filtering
test("filterMessages: no filter returns every id; a status returns that status; the words must all match", () => {
  assert.equal(B.filterMessages(DATA.messages, {}).length, 174);
  assert.deepEqual(B.filterMessages(DATA.messages, { status: "LIVE" }), ["SI1-M006", "SI1-M009", "SI1-M010"]);
  assert.equal(B.filterMessages(DATA.messages, { status: "NO_TEXT" }).length, 24);
  const both = B.filterMessages(DATA.messages, { query: "licence denied" });
  assert.ok(both.length > 0);
  for (const id of both) { const m = DATA.messages.find((x) => x.id === id); assert.ok(/licence/i.test(JSON.stringify(m)) && /denied/i.test(JSON.stringify(m)), id); }
});
test("filterMessages is not case sensitive, finds an id, and returns nothing for a word that is not there", () => {
  assert.ok(B.filterMessages(DATA.messages, { query: "SI1-m031" }).includes("SI1-M031"));
  assert.deepEqual(B.filterMessages(DATA.messages, { query: "zzzz-not-there" }), []);
  assert.deepEqual(B.filterMessages(DATA.messages, { query: "  " }).length, 174);
});
test("filterMessages with a status and a query narrows both ways", () => {
  const held = B.filterMessages(DATA.messages, { status: "HELD", query: "credits" });
  assert.ok(held.length >= 1 && held.every((id) => HELD_IDS.includes(id)));
});
test("countSentence reads the same way for 1, 0 and all", () => {
  assert.equal(B.countSentence(174, 174), "Showing 174 of 174 messages.");
  assert.equal(B.countSentence(0, 174), "Showing 0 of 174 messages.");
});

// ------------------------------------------------------------------ wording
const NEGATORS = /\b(?:no|not|never|nothing|none|cannot|can't|without|nor|neither|does not|do not|is not|are not|was not|were not|isn't|aren't)\b/i;
const RISKY = [/validated/i, /accurate/i, /clinical[- ]grade/i, /ai-powered/i, /likely pathogenic/i, /\bpositive\b/i, /\bnegative\b/i, /ruled out/i, /\bhealthy\b/i, /\bdose\b/i, /\btherapy\b/i, /\btreatment\b/i,
  /diagnos\w+/i, /clinical (?:use|decisions?|practice|care|validity|utility)/i, /medical (?:advice|decisions?)/i, /\breliable\b/i, /\bproven\b/i, /\bcure\b/i, /prescri\w+/i];
function pageOwnedStrings() {
  const out = [];
  const take = (x) => { if (x && typeof x.text === "string") out.push(x.text); };
  Object.values(DATA.page).forEach(take);
  DATA.not_connected.forEach((r) => out.push(r.item, r.detail));
  DATA.summary.forEach((r) => out.push(r.label, r.text));
  take(DATA.run_controls.hint); out.push(DATA.run_controls.announce, ...DATA.run_controls.buttons.map((b) => b.label));
  DATA.states.forEach((s) => out.push(...s.labels, s.from, s.shows, s.border));
  out.push(DATA.state_note, DATA.roadmap.caveat);
  DATA.statuses.forEach((s) => out.push(s.label, s.meaning));
  DATA.cards.forEach((c) => { out.push(c.heading, c.label, c.where.text); for (const blocks of Object.values(c.parts)) blocks.forEach((b) => { if (b.text) out.push(b.text); if (b.label) out.push(b.label); }); });
  DATA.messages.forEach((m) => out.push(m.status_reason));
  return out;
}
test("the strings this page owns use risky words only inside a sentence that denies or forbids them", () => {
  const bad = [];
  for (const t of pageOwnedStrings()) for (const s of sentences(t)) for (const rx of RISKY) if (rx.test(s) && !NEGATORS.test(s)) bad.push(s.slice(0, 120));
  assert.deepEqual(bad, []);
});
test("the wording check catches constructed claims and passes denials", () => {
  const hit = (s) => RISKY.some((rx) => rx.test(s)) && !NEGATORS.test(s);
  assert.ok(hit("This is a clinical-grade, accurate result."));
  assert.ok(hit("A positive finding means a diagnosis."));
  assert.ok(!hit("Not for diagnosis."));
  assert.ok(!hit("No class was issued."));
});
test("no register text and no page text uses the words the SI1 lint bans (positive, negative, ruled out, healthy and the others)", () => {
  const banned = /\b(?:positive|negative|ruled out|healthy|ai-powered|state of the art|clinical-grade)\b/i;
  for (const t of [...pageOwnedStrings(), ...DATA.messages.map((m) => m.text)]) assert.ok(!banned.test(t), t.slice(0, 80));
});
test("the word diagnosis occurs in the register only in the three rows that negate it", () => {
  const rows = DATA.messages.filter((m) => /diagnos/i.test(m.text)).map((m) => m.id);
  assert.deepEqual(rows, ["SI1-M031", "SI1-M084", "SI1-M085"]);
  for (const id of rows) { const t = DATA.messages.find((m) => m.id === id).text; assert.ok(sentences(t).filter((s) => /diagnos/i.test(s)).every((s) => NEGATORS.test(s)), id); }
});
test("the page never says it is connected, live or available", () => {
  const flat = pageOwnedStrings().join(" ");
  assert.ok(!/\bis now live\b|\bavailable today\b|\bconnected to (?:the )?(?:server|api|provider)\b/i.test(flat));
  assert.ok(/connected to nothing/i.test(DATA.page.preview.text));
});
test("no address, token shape or proxy name is in the data", () => {
  const flat = JSON.stringify(DATA);
  assert.ok(!/[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}/.test(flat));
  assert.ok(!new RegExp("\\b(?:ez" + "proxy|lib" + "proxy|oc" + "lc\\.org)\\b", "i").test(flat));
  assert.ok(!/https?:\/\//.test(flat));
});
