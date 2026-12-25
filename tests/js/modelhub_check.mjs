// Node tests for the models and services hub (IMP21): data schema, key handling, gate-card model, disabled-run reasons, credit preview, hand-off text.
// Run: node --test tests/js/modelhub_check.mjs   (no browser, no network, no jsdom). Any example key here is the obvious placeholder EXAMPLE-NOT-A-KEY.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const require = createRequire(import.meta.url);
const M = require(path.join(root, "web", "js", "modelhub.js"));
const DATA = JSON.parse(fs.readFileSync(path.join(root, "web", "data", "model_hub.json"), "utf8"));
const FIX = (n) => JSON.parse(fs.readFileSync(path.join(here, "fixtures", n), "utf8"));
const PLACEHOLDER = "EXAMPLE-NOT-A-KEY";
const clone = (x) => JSON.parse(JSON.stringify(x));

// ------------------------------------------------------------------ data schema
test("the committed data file is valid and every field has a source file and a status", () => {
  const v = M.validateData(DATA);
  assert.deepEqual(v.errors, []);
  assert.equal(v.ok, true);
  assert.ok(v.fields > 300, "fields checked: " + v.fields);
});

test("the embedded copy of the data equals the JSON file", () => {
  const embedded = require(path.join(root, "web", "js", "modelhub_data.js"));
  assert.deepEqual(embedded, DATA);
});

test("the five matrix entries and the other hosted models are all listed, in four doors in a fixed order", () => {
  const ids = DATA.entries.map((e) => e.id);
  for (const id of ["cellgemma_e4b", "alphagenome2_api", "alphafold_server", "medgemma2", "antigravity_science"]) assert.ok(ids.includes(id), id);
  for (const id of ["alphamissense_v3", "alphafold3_weights", "txgemma", "gemini_api", "colab_zerogpu", "alphagenome_weights_cloud", "unreviewed_services"]) assert.ok(ids.includes(id), id);
  assert.deepEqual(DATA.doors.map((d) => d.id), ["runs_here", "your_key", "elsewhere", "not_offered"]);
  assert.deepEqual(M.hubModel(DATA).map((z) => z.door.id), ["runs_here", "your_key", "elsewhere", "not_offered"]);
  assert.equal(M.hubModel(DATA).reduce((n, z) => n + z.rows.length, 0), DATA.entries.length);
});

const BREAKS = {
  "a field without a status": (d) => { delete d.entries[0].job.status; },
  "a status outside the three": (d) => { d.entries[0].job.status = "VERIFIED"; },
  "a field without a source": (d) => { d.entries[1].who_pays.source = ""; },
  "a source that is not a listed file": (d) => { d.entries[1].who_pays.source = "somewhere/else.md section 1"; },
  "an empty text": (d) => { d.entries[2].for_use.text = "  "; },
  "a link that is not https": (d) => { d.entries[3].links[0].url = "http://example.org/x"; },
  "a link with a query string": (d) => { d.entries[3].links[0].url = "https://example.org/x?sid=1"; },
  "an entry marked connected": (d) => { d.entries[3].connected = true; },
  "a status line that does not say NOT CONNECTED": (d) => { d.entries[3].status_line.text = "Connected."; },
  "a door that does not exist": (d) => { d.entries[3].door = "somewhere"; },
  "doors in another order": (d) => { d.doors.reverse(); },
  "a missing matrix entry": (d) => { d.entries.find((e) => e.id === "medgemma2").matrix = false; },
  "a duplicate id": (d) => { d.entries[1].id = d.entries[0].id; },
  "a missing optional field name": (d) => { delete d.entries[0].gated_weights; },
  "a changed status list": (d) => { d.statuses = ["VERIFIED_PRIMARY", "SECONDARY"]; },
  "a wrong schema name": (d) => { d.schema = "other"; },
  "a text with no source or status at all": (d) => { d.page.title = { text: "Models" }; },
  "a rules list that is not a list": (d) => { d.entries[0].rules = {}; }
};
for (const [name, mutate] of Object.entries(BREAKS)) {
  test("the validator refuses " + name, () => {
    const d = clone(DATA);
    mutate(d);
    const v = M.validateData(d);
    assert.equal(v.ok, false, name);
    assert.ok(v.errors.length >= 1);
  });
}
test("the validator refuses things that are not objects", () => {
  for (const x of [null, [], "x", 3]) assert.equal(M.validateData(x).ok, false);
});

// ------------------------------------------------------------------ keys
test("a held key is never returned: the store has no getter and its status holds no fragment", () => {
  let t = 1000;
  const s = M.createKeyStore({ now: () => t });
  assert.equal(s.hold("AlphaGenome 2", "  " + PLACEHOLDER + "  ").ok, true);
  assert.deepEqual(Object.keys(s).sort(), ["clear", "count", "extend", "has", "hold", "redact", "remove", "status", "tick"]);
  const st = s.status("AlphaGenome 2");
  assert.deepEqual(Object.keys(st).sort(), ["addedAt", "expiresAt", "held", "uses"]);
  assert.ok(!JSON.stringify([s, st]).includes("NOT-A-KEY"));
  assert.ok(!JSON.stringify([s, st]).includes(PLACEHOLDER.slice(-4)));
  assert.equal(Object.isFrozen(s), true);
});

test("empty, blank and non-string keys are refused and nothing is held", () => {
  const s = M.createKeyStore();
  for (const bad of ["", "   ", null, undefined, 12]) assert.equal(s.hold("P", bad).ok, false);
  assert.equal(s.hold("", PLACEHOLDER).ok, false);
  assert.equal(s.count(), 0);
});

test("every message passes through redaction: the held key and anything shaped like a credential is replaced", () => {
  const s = M.createKeyStore();
  s.hold("P", PLACEHOLDER);
  const msg = s.redact("Failed with " + PLACEHOLDER + " and again " + PLACEHOLDER + ".");
  assert.equal(msg, "Failed with [key removed] and again [key removed].");
  const shaped = ["hf", "_" + "a".repeat(20)].join("");
  assert.equal(s.redact("token " + shaped), "token [key removed]");
  assert.equal(s.redact("a plain sentence about task-based work"), "a plain sentence about task-based work");
  assert.equal(s.redact(undefined), "");
  assert.equal(s.redact(null), "");
});

test("removing a key, clearing the store and leaving the page all end the hold", () => {
  const s = M.createKeyStore();
  s.hold("A", PLACEHOLDER);
  s.hold("B", PLACEHOLDER + "-2");
  assert.equal(s.count(), 2);
  assert.equal(s.remove("A"), true);
  assert.equal(s.remove("A"), false);
  assert.equal(s.has("A"), false);
  assert.equal(s.redact(PLACEHOLDER + "-2"), "[key removed]");
  s.clear();
  assert.equal(s.count(), 0);
  assert.equal(s.redact(PLACEHOLDER + "-2"), PLACEHOLDER + "-2");
});

test("a key is warned about 5 minutes before the idle limit, removed at 60 minutes, and extending resets both", () => {
  let t = 0;
  const s = M.createKeyStore({ now: () => t, idleMinutes: 60, warnMinutes: 5 });
  s.hold("P", PLACEHOLDER);
  t = 54 * 60000; assert.deepEqual(s.tick(), []);
  t = 55 * 60000; assert.deepEqual(s.tick().map((e) => e.type), ["warn"]);
  assert.deepEqual(s.tick(), [], "one warning only");
  assert.equal(s.extend("P"), true);
  t = 109 * 60000; assert.deepEqual(s.tick(), [], "the extension at minute 55 moved the limit to minute 115");
  t = 110 * 60000; assert.deepEqual(s.tick().map((e) => e.type), ["warn"], "warned again after an extension");
  t = 115 * 60000; assert.deepEqual(s.tick().map((e) => e.type), ["expired"]);
  assert.equal(s.has("P"), false);
  assert.equal(s.extend("P"), false);
});

test("the credential check finds constructed key shapes and leaves ordinary hyphenated words alone", () => {
  const f = (...a) => a.join("");
  const positives = [f("hf", "_", "A".repeat(20)), f("gh", "p_", "b".repeat(24)), f("github", "_pat_", "C".repeat(20)), f("s", "k-", "d".repeat(24)),
    f("AI", "za", "E".repeat(30)), f("AK", "IA", "F".repeat(16)), f("ey", "J", "a".repeat(12), ".", "b".repeat(12), ".c"), f("Bea", "rer ", "g".repeat(24))];
  for (const p of positives) assert.equal(M.looksLikeCredential("x " + p + " y"), true, p.slice(0, 6));
  for (const n of ["task-based approach to risk-averse work", "hf is a short word", "sk-1", "the Bearer of news", "alphagenome2_api and boltz2_nvidia_nim"]) assert.equal(M.looksLikeCredential(n), false, n);
});

// ------------------------------------------------------------------ gate cards from data
const SECTION_ORDER = ["where", "who", "use", "licence", "rules", "sent", "steps", "gated", "pooling", "limits", "links"];

test("every entry renders a gate card with all eleven sections in order and a status line that says NOT CONNECTED", () => {
  for (const e of DATA.entries) {
    const card = M.gateCardModel(e, DATA);
    assert.deepEqual(card.sections.map((s) => s.key), SECTION_ORDER, e.id);
    assert.ok(card.statusLine.startsWith("NOT CONNECTED in this release"), e.id);
    assert.equal(card.title, e.name.text);
    assert.equal(card.ruo, DATA.page.ruo.text);
  }
});

test("card text is taken from the data: the licence, who may use it and who pays equal the data fields", () => {
  for (const e of DATA.entries) {
    const card = M.gateCardModel(e, DATA);
    const facts = card.sections.flatMap((s) => s.items).filter((i) => i.kind === "fact");
    const texts = new Set(facts.map((f) => f.text));
    for (const k of ["licence_text", "who_may_use", "who_pays", "whose_terms", "sent", "never_sent", "provider_limits"]) assert.ok(texts.has(e[k].text), e.id + " " + k);
    for (const f of facts) { assert.ok(M.STATUSES.includes(f.status)); assert.ok(f.source.length > 5); }
  }
});

test("AlphaGenome 2 says a key and the researcher's own steps; MedGemma 2 says only the owner accepts the Hub gate and shows it as text", () => {
  const ag = M.gateCardModel(M.entryById(DATA, "alphagenome2_api"), DATA);
  const steps = ag.sections.find((s) => s.key === "steps").items.map((i) => i.text).join(" | ");
  assert.match(steps, /organisation/);
  assert.match(steps, /key in your own provider account/);
  const mg = M.gateCardModel(M.entryById(DATA, "medgemma2"), DATA);
  const owner = mg.sections.find((s) => s.key === "steps").items.filter((i) => i.label === "Owner only").map((i) => i.text).join(" ");
  assert.match(owner, /Only the site owner can do this/);
  const gated = mg.sections.find((s) => s.key === "gated").items[0].text;
  assert.match(gated, /never asks for your Hub token/);
});

test("Antigravity and Gemini carry the no-proxy and no-pooling rules; the cards that have none say that nothing is recorded", () => {
  for (const id of ["antigravity_science", "gemini_api", "colab_zerogpu", "alphagenome2_api"]) {
    const items = M.gateCardModel(M.entryById(DATA, id), DATA).sections.find((s) => s.key === "pooling").items;
    assert.ok(items.some((i) => i.kind === "fact" && /pool|proxy|share|shar/i.test(i.text)), id);
  }
  const none = M.gateCardModel(M.entryById(DATA, "alphamissense_v3"), DATA).sections.find((s) => s.key === "pooling").items;
  assert.equal(none[0].kind, "none");
  assert.match(none[0].text, /Nothing is recorded/);
});

test("every link-out is https, opens nothing by itself, and every card repeats the link-out rule", () => {
  for (const e of DATA.entries) {
    const card = M.gateCardModel(e, DATA);
    const links = card.sections.find((s) => s.key === "links");
    assert.match(links.items[0].text, /opens another site/);
    assert.match(links.items[0].text, /Nothing from your case is sent/);
    for (const l of links.links) assert.match(l.url, /^https:\/\/[a-z0-9.-]+\//);
  }
});

test("a statement with status UNVERIFIED exists on the cards where the plan files leave a gap, and the sources list covers every fact", () => {
  const ag = M.gateCardModel(M.entryById(DATA, "alphagenome2_api"), DATA);
  const src = M.cardSources(ag);
  assert.ok(src.some((r) => r.status === "UNVERIFIED"));
  const nFacts = ag.sections.flatMap((s) => s.items).filter((i) => i.kind === "fact").length + ag.sections.flatMap((s) => s.links || []).length;
  assert.equal(src.length, nFacts);
});

test("the AlphaFold Server card follows TERMS01 and says it is SECONDARY, with the unread-register gap shown", () => {
  const e = M.entryById(DATA, "alphafold_server");
  assert.match(e.licence_text.text, /TERMS01 proposals, which are not applied/);
  assert.equal(e.licence_text.status, "SECONDARY");
  assert.match(e.provider_limits.text, /30 jobs a day and 5,000 tokens a job/);
  assert.equal(e.registry.status, "UNVERIFIED");
  assert.ok(DATA.page.known_gaps.some((g) => /TERMS01/.test(g.text)));
});

test("the known gaps from the design and from MODEL01 are all printed", () => {
  const t = DATA.page.known_gaps.map((g) => g.text).join(" | ");
  for (const re of [/as_of/, /rejected key or a provider limit/, /CellGemma adapter takes a ChEMBL identifier .* nothing else/, /TERMS01/, /ABSTAINED/]) assert.match(t, re);
});

// ------------------------------------------------------------------ why the run button is off
test("the run button is off in every situation, and the first reason is the release itself", () => {
  const full = { caseLoaded: true, keyHeld: true, tissue: "UBERON:9999999", cell: "CL:9999999" };
  for (const ctx of [undefined, {}, full, { keyHeld: true }]) {
    const r = M.runDisabledReasons(ctx, DATA);
    assert.equal(r.disabled, true);
    assert.equal(r.reasons[0].code, "no_backend");
    assert.equal(r.reasons[0].text, DATA.run_plan.r1_reason.text);
  }
  assert.deepEqual(M.runDisabledReasons(full, DATA).reasons.map((x) => x.code), ["no_backend"]);
});

test("each missing requirement adds its own reason in words", () => {
  const codes = (ctx) => M.runDisabledReasons(ctx, DATA).reasons.map((r) => r.code);
  assert.deepEqual(codes({}), ["no_backend", "no_case", "no_key", "no_tissue", "no_cell"]);
  assert.deepEqual(codes({ caseLoaded: true, keyHeld: true, tissue: "UBERON:9999999" }), ["no_backend", "no_cell"]);
  assert.deepEqual(codes({ caseLoaded: true, keyHeld: false, tissue: "not an id", cell: "CL:9999999" }), ["no_backend", "no_key", "no_tissue"]);
  for (const r of M.runDisabledReasons({}, DATA).reasons) assert.ok(r.text.length > 20 && /[a-z]/.test(r.text));
});

// ------------------------------------------------------------------ credits
function store(raw, { failOnWrite = true } = {}) {
  const calls = [];
  return { calls, getItem(k) { calls.push(["get", k]); return raw === undefined ? null : raw; },
    setItem() { calls.push(["set"]); if (failOnWrite) throw new Error("write"); }, removeItem() { calls.push(["remove"]); if (failOnWrite) throw new Error("write"); }, clear() { calls.push(["clear"]); } };
}
const KEY = DATA.credits.sim_key;

test("with no simulation data the credit preview is hidden, whatever the reason", () => {
  for (const raw of [undefined, "not json", "[]", "{}", JSON.stringify({ ledger: {}, config: {} }), JSON.stringify({ ledger: { heads: {} } })]) {
    const sim = M.readSimState(store(raw), KEY);
    assert.equal(sim.present, false);
    assert.equal(M.creditPreview(sim, 3, DATA).state, "hidden");
  }
  assert.equal(M.readSimState(null, KEY).present, false);
  const throwing = { getItem() { throw new Error("blocked"); } };
  assert.equal(M.readSimState(throwing, KEY).reason, "unreadable");
});

test("with the SIM01 state the preview reads the same balances the simulation pages show (263 free credits for the free researcher)", () => {
  const st = store(JSON.stringify(FIX("sim01_state.researcher_free.synthetic.json")));
  const sim = M.readSimState(st, KEY);
  assert.deepEqual(sim.balances, { promo: 0, free: 263, purchased: 0, total: 263 });
  assert.equal(sim.held, 0);
  const pv = M.creditPreview(sim, 3, DATA);
  assert.equal(pv.state, "ready");
  assert.equal(pv.hold, 6);
  assert.deepEqual(pv.after, { promo: 0, free: 257, purchased: 0 });
  assert.equal(pv.refusal, null);
  assert.equal(pv.perUnit, 2);
});

test("reading the simulation never writes: only getItem is called, once, with the simulation's own key", () => {
  const st = store(JSON.stringify(FIX("sim01_state.researcher_free.synthetic.json")));
  M.readSimState(st, KEY);
  M.creditPreview(M.readSimState(st, KEY), 5, DATA);
  assert.ok(st.calls.every((c) => c[0] === "get" && c[1] === "genoarch.sim.v1.state"), JSON.stringify(st.calls));
});

test("signed out of the simulation: the section says so and shows no balance", () => {
  const f = FIX("sim01_state.researcher_free.synthetic.json");
  f.session = null;
  const pv = M.creditPreview(M.readSimState(store(JSON.stringify(f)), KEY), 3, DATA);
  assert.equal(pv.state, "signed_out");
  assert.match(pv.note, /nobody is signed in/);
  assert.equal(pv.balances, undefined);
});

test("a non-commercial step is paid from promo then free credits only: purchased credits alone refuse it in the W6 wording", () => {
  const f = FIX("sim01_state.researcher_credits.synthetic.json");
  const bs = f.workspaces[f.session.workspace_id].billing_subject;
  f.ledger.heads[bs].balance = { promo: 0, free: 1, purchased: 500 };
  const pv = M.creditPreview(M.readSimState(store(JSON.stringify(f)), KEY), 3, DATA);
  assert.equal(pv.refusal.code, "purchased_funding");
  assert.equal(pv.refusal.text, "This step can be paid only from free or promo credits. You have 1. Nothing was charged.");
  assert.equal(pv.after, null);
});

test("too few credits overall refuse in the W5 wording; promo is spent before free", () => {
  const f = FIX("sim01_state.researcher_free.synthetic.json");
  const bs = f.workspaces[f.session.workspace_id].billing_subject;
  f.ledger.heads[bs].balance = { promo: 2, free: 3, purchased: 0 };
  let pv = M.creditPreview(M.readSimState(store(JSON.stringify(f)), KEY), 4, DATA);
  assert.equal(pv.refusal.code, "insufficient_credits");
  assert.equal(pv.refusal.text, "This run needs about 8 credits; your account has 5. Nothing ran and nothing was charged.");
  pv = M.creditPreview(M.readSimState(store(JSON.stringify(f)), KEY), 2, DATA);
  assert.deepEqual(pv.after, { promo: 0, free: 1, purchased: 0 });
});

test("open holds in the simulation are shown, and bad numbers are not trusted", () => {
  const f = FIX("sim01_state.researcher_free.synthetic.json");
  const bs = f.workspaces[f.session.workspace_id].billing_subject;
  f.ledger.holds = { x: { billing_subject: bs, status: "open", total: 4 }, y: { billing_subject: bs, status: "closed", total: 9 }, z: { billing_subject: "other", status: "open", total: 7 } };
  assert.equal(M.readSimState(store(JSON.stringify(f)), KEY).held, 4);
  f.ledger.heads[bs].balance.free = "263";
  assert.equal(M.readSimState(store(JSON.stringify(f)), KEY).present, false);
});

test("units are whole numbers and a zero or nonsense count holds nothing", () => {
  const sim = M.readSimState(store(JSON.stringify(FIX("sim01_state.researcher_free.synthetic.json"))), KEY);
  assert.equal(M.creditPreview(sim, 0, DATA).hold, 0);
  assert.equal(M.creditPreview(sim, "abc", DATA).hold, 0);
  assert.equal(M.creditPreview(sim, 2.9, DATA).units, 2);
});

// ------------------------------------------------------------------ AlphaFold Server hand-off text
test("hand-off text is plain text made from the sequence, in the page, with a lower-bound size", () => {
  const r = M.prepareAfSheet(DATA.afs.example_sequence, DATA.afs);
  assert.equal(r.ok, true);
  assert.equal(r.residues, 24);
  assert.equal(r.overLimit, false);
  assert.match(r.sheet, /Entity 1: protein, 1 copy, 24 residues/);
  assert.match(r.sheet, /lower bound/);
  assert.ok(r.sheet.startsWith(DATA.afs.sheet_header));
  assert.ok(!/\{|\}/.test(r.sheet));
});

test("hand-off text ignores a FASTA header and white space, refuses other characters and empty input, and warns over 5,000 tokens", () => {
  assert.equal(M.prepareAfSheet(">name\nacd\n efg 12", DATA.afs).ok, false, "digits are not residues");
  const ok = M.prepareAfSheet(">synthetic\nacd efg\nhik", DATA.afs);
  assert.equal(ok.sequence, "ACDEFGHIK");
  assert.deepEqual(M.prepareAfSheet("ACDXZB", DATA.afs).invalid, ["B", "X", "Z"]);
  for (const e of ["", "   \n", ">only a header", null, undefined]) assert.equal(M.prepareAfSheet(e, DATA.afs).reason, "empty");
  assert.equal(M.prepareAfSheet("A".repeat(5000), DATA.afs).overLimit, false);
  assert.equal(M.prepareAfSheet("A".repeat(5001), DATA.afs).overLimit, true);
});

// ------------------------------------------------------------------ the wording
test("the fourteen abstained and unavailable states are present in the wording UX02 chose, each with its code", () => {
  assert.deepEqual(DATA.states.items.map((i) => i.id), ["W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8", "W9", "W10", "W11", "W12", "W13", "W14"]);
  const w = (id) => DATA.states.items.find((i) => i.id === id);
  assert.equal(w("W1").text.text, "{Model} was not run. It runs on your own key and none is held in this tab. Nothing was sent. Nothing was charged.");
  assert.match(w("W7").text.text, /^Not retrieved: \{Provider\} is limiting requests on your key\./);
  assert.match(w("W8").text.text, /^Not retrieved: \{Model\} is not available right now\./);
  assert.equal(w("W9").does_not_mean.text, "This does not mean the variant has no effect.");
  assert.ok(w("W10").would_change.length === 2);
  assert.equal(w("W11").does_not_mean.status, "UNVERIFIED", "UX02 gives no does-not-mean line for W11: the gap is shown, not filled");
  for (const i of DATA.states.items) assert.ok(!/invalid key/i.test(i.text.text));
});

test("the provenance stamp example has every field of the design and no filled-in value", () => {
  assert.equal(DATA.stamp.rows.length, 8);
  assert.match(DATA.stamp.empty_value, /empty example/);
  const asof = DATA.stamp.rows.find((r) => r.field.text === "Knowledge as of");
  assert.match(asof.adapter, /not in the adapter stamp yet/);
});
