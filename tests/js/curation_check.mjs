// Pure-function tests for the curation workspace view (IMP78, SB4 row 4g, task SB4-16). Run: node --test tests/js/curation_check.mjs
// Everything here is SYNTHETIC. The stored example is a copy of the SB4 4g example (docs/impl/IMP78/examples); the replay of the page must equal its replay table.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
globalThis.GenoarchCurationViewNoBoot = true;
const C = createRequire(import.meta.url)(path.join(root, "web", "js", "curation.js"));
const ex = (name) => JSON.parse(fs.readFileSync(path.join(root, "docs", "impl", "IMP78", "examples", name), "utf8"));
const clone = (x) => JSON.parse(JSON.stringify(x));
const DATA = C.EXAMPLE_DATA;
const codes = (res) => res.errors.map((e) => e.code);
const problemCodes = (res) => res.problems.map((p) => p.code);
const REASON = "SOURCE_CHECKED";

// ------------------------------------------------------------------ the data and its validation
test("the embedded example equals the stored example file (less its notice)", () => {
  const stored = ex("curation_events.synthetic.json");
  assert.equal(stored.synthetic_notice, "SYNTHETIC, not a real person");
  assert.deepEqual(DATA, stored);
});

test("the embedded example passes validation, with its notice and underscore labels ignored", () => {
  assert.deepEqual(C.validateData(DATA), { ok: true, errors: [] });
  const withNotice = { synthetic_notice: "SYNTHETIC, not a real person", ...clone(DATA) };
  assert.equal(C.validateData(withNotice).ok, true);
});

test("data that is not one object is refused", () => {
  for (const bad of [null, undefined, [], "text", 7, true]) assert.deepEqual(codes(C.validateData(bad)), ["SHAPE"]);
});

const MUTATIONS = [
  ["a free-text note key", (d) => { d.events[4].note = "MARK free text"; }, "FORBIDDEN"],
  ["a forbidden key anywhere", (d) => { d.items[0].payload.diagnosis = "x"; }, "FORBIDDEN"],
  ["a top-level part the contract does not have", (d) => { d.notes_ok = ["MARK"]; }, "SHAPE"],
  ["a missing top-level part", (d) => { delete d.reason_codes; }, "SHAPE"],
  ["an extra payload field", (d) => { d.items[0].payload.comment_text = "MARK"; }, "SHAPE"],
  ["a payload with both citation fields", (d) => { d.items[0].payload.citation_ref = "SYN-X"; }, "SHAPE"],
  ["a payload with neither citation field", (d) => { delete d.items[0].payload.citation_key; }, "SHAPE"],
  ["a variant that is not a canonical key", (d) => { d.items[0].payload.variant = "<b>MARK</b>"; }, "SHAPE"],
  ["a criterion code that is not a plain code", (d) => { d.items[0].payload.code = "<b>MARK</b>"; }, "SHAPE"],
  ["points of a size above 16", (d) => { d.items[0].payload.points = 17; }, "SHAPE"],
  ["points that are not a number", (d) => { d.items[0].payload.points = "2"; }, "SHAPE"],
  ["an evidence date that is not a date", (d) => { d.items[0].payload.evidence_date = "2026-13-45"; }, "SHAPE"],
  ["a payload hash that is malformed", (d) => { d.items[0].payload_sha256 = "abc"; }, "SHAPE"],
  ["an item kind outside the producers", (d) => { d.items[0].kind = "free_text"; }, "SHAPE"],
  ["two items with one id", (d) => { d.items[1].item_id = d.items[0].item_id; }, "SHAPE"],
  ["an event for an item that is not listed", (d) => { d.events[4].item_id = "nope"; }, "SHAPE"],
  ["an event position that skips one", (d) => { d.events[3].seq = 9; }, "SEQ"],
  ["an event time that is not a UTC time", (d) => { d.events[3].t = "2026-12-01"; }, "SHAPE"],
  ["an action outside the closed list", (d) => { d.events[4].action = "approve"; }, "SHAPE"],
  ["a decision made by machine", (d) => { d.events[4].actor = "machine"; }, "SHAPE"],
  ["a system action made by a person", (d) => { d.events[9].actor = "rev_A"; }, "SHAPE"],
  ["a decision without a reason code", (d) => { delete d.events[4].reason_code; }, "SHAPE"],
  ["a reason code outside the closed list", (d) => { d.events[4].reason_code = "BECAUSE"; }, "SHAPE"],
  ["an accept without its bound hash", (d) => { delete d.events[4].bound_sha256; }, "SHAPE"],
  ["a changed payload without its new hash", (d) => { delete d.events[9].new_sha256; }, "SHAPE"],
  ["a chain digest that is malformed", (d) => { d.events[4].hash = "xyz"; }, "SHAPE"],
  ["a replay row with an unknown policy", (d) => { d.replay_expect[0].policy = "three_person"; }, "SHAPE"]
];
for (const [name, mutate, code] of MUTATIONS) {
  test("validation refuses " + name + ", names a rule and a place, and never echoes the refused text", () => {
    const d = clone(DATA);
    mutate(d);
    const res = C.validateData(d);
    assert.equal(res.ok, false);
    assert.ok(codes(res).includes(code), JSON.stringify(res.errors));
    for (const e of res.errors) {
      assert.match(e.code, /^[A-Z]+$/);
      assert.equal(typeof e.pointer, "string");
      assert.doesNotMatch(JSON.stringify(e), /MARK/);
    }
  });
}

test("data in the shape that the reference package writes is accepted: at for the time, citation_ref, a cohort group and chain digests", () => {
  const d = clone(DATA);
  d.events.forEach((e, i) => {
    e.at = e.t; delete e.t;
    e.prev_hash = i === 0 ? "0".repeat(64) : d.events[i - 1].hash;
    e.hash = String(i + 1).padStart(2, "0").repeat(32);
  });
  d.events[4].note_digest = "ab".repeat(32);
  d.items.forEach((it, i) => { it.payload.citation_ref = it.payload.citation_key; delete it.payload.citation_key; if (i === 2 || i === 3) it.payload.cohort_group = "SYN-COHORT-9"; });
  assert.deepEqual(C.validateData(d), { ok: true, errors: [] });
  assert.equal(C.citeOf(d.items[0].payload), "SYN-CASE-1");
  assert.deepEqual(C.cohortOverlaps(d), [["it3", "it4"]]);
  assert.deepEqual(C.replayAt(d, "2026-12-06T00:00:00Z", "single").counted, ["it1", "it3"]);
  const both = clone(d);
  both.events[0].t = both.events[0].at;
  assert.equal(C.validateData(both).ok, false);
});

// ------------------------------------------------------------------ the history folded into states and the replay
test("the replay equals every row of the example's replay table: counted, stale and flags", () => {
  assert.ok(DATA.replay_expect.length >= 7);
  for (const row of DATA.replay_expect) {
    const r = C.replayAt(DATA, row.as_of, row.policy);
    assert.deepEqual(r.counted, row.counted, row.as_of + " " + row.policy);
    assert.deepEqual(r.stale, row.stale || [], row.as_of + " " + row.policy);
    assert.deepEqual(r.flags, row.flags || [], row.as_of + " " + row.policy);
  }
});

test("the replay shows no total, no band and no points: the page makes no classification", () => {
  const r = C.replayAt(DATA, "2026-12-06T00:00:00Z", "single");
  assert.deepEqual(Object.keys(r).sort(), ["as_of", "awaiting_endorsement", "counted", "flags", "pending", "policy", "rejected", "stale", "withdrawn"]);
});

test("decision SB4-D6 (DEFAULT_ASSUMED): the shown policy is single, and another policy changes the replay", () => {
  assert.equal(C.REVIEW_POLICY, "single");
  assert.equal(C.DEFAULT_SETTINGS.policy, "single");
  assert.deepEqual(C.POLICIES, ["single", "two_person"]);
  const a = C.replayAt(DATA, "2026-12-06T00:00:00Z", C.REVIEW_POLICY);
  const b = C.replayAt(DATA, "2026-12-06T00:00:00Z", "two_person");
  assert.deepEqual(a.counted, ["it1", "it3"]);
  assert.deepEqual(b.counted, []);
  assert.deepEqual(b.awaiting_endorsement, ["it1", "it3"]);
  assert.notDeepEqual(a, b);
});

test("the replay refuses an unknown policy and a time that is not a UTC time", () => {
  assert.throws(() => C.replayAt(DATA, "2026-12-06T00:00:00Z", "three_person"));
  assert.throws(() => C.replayAt(DATA, "2026-12-06", "single"));
  assert.throws(() => C.replayAt(DATA, "soon", "single"));
});

test("later decisions cannot leak into an earlier date", () => {
  const early = C.replayAt(DATA, "2026-12-02T00:00:00Z", "single");
  assert.deepEqual(early.counted, []);
  assert.deepEqual(early.pending, ["it1", "it2", "it3", "it5"]);
  const mid = C.replayAt(DATA, "2026-12-04T12:00:00Z", "single");
  assert.deepEqual(mid.counted, ["it1"]);
  assert.deepEqual(mid.rejected, ["it2"]);
});

test("a decision made before its evidence existed is flagged and not counted", () => {
  const r = C.replayAt(DATA, "2026-12-09T00:00:00Z", "single");
  assert.deepEqual(r.flags, ["DATE_INCONSISTENT:it5"]);
  assert.equal(r.counted.includes("it5"), false);
});

test("the item states of the example, the pending count and the exact pending sentence of SB4 section 5", () => {
  assert.deepEqual(C.itemStates(DATA), { it1: "endorsed", it2: "rejected", it3: "stale", it4: "not_in_lane", it5: "accepted" });
  assert.equal(C.pendingCount(DATA), 1);
  assert.equal(C.PENDING_MESSAGE, "{n} evidence items await review and are not counted in this classification.");
  assert.deepEqual(C.stateCounts(DATA), { endorsed: 1, rejected: 1, stale: 1, not_in_lane: 1, accepted: 1 });
});

test("items that share a citation key, variant and criterion are grouped so that a cohort counts once", () => {
  assert.deepEqual(C.dedupeGroups(DATA), [["it3", "it4"]]);
});

test("an entry before its draft is reported and does not create a track", () => {
  const d = clone(DATA);
  d.events = d.events.filter((e) => !(e.action === "draft" && e.item_id === "it2"));
  d.events.forEach((e, i) => { e.seq = i + 1; });
  const f = C.foldState(d, null);
  assert.ok(f.problems.includes("ENTRY_BEFORE_DRAFT:it2"));
  assert.equal(f.tracks.it2, undefined);
});

test("an accept bound to a hash other than the one shown is a problem and does not change the state", () => {
  const d = clone(DATA);
  d.events[4].bound_sha256 = "f".repeat(64);
  const f = C.foldState(d, null);
  assert.ok(f.problems.includes("REVISION_MISSING:it1"));
  assert.equal(f.tracks.it1.state, "pending");
});

// ------------------------------------------------------------------ allowed actions
test("the actions offered for each state follow the reference workspace", () => {
  assert.deepEqual(C.allowedActions("pending"), ["accept", "modify", "reject", "defer"]);
  assert.deepEqual(C.allowedActions("accepted"), ["reject", "withdraw", "endorse"]);
  assert.deepEqual(C.allowedActions("endorsed"), ["reject", "withdraw"]);
  assert.deepEqual(C.allowedActions("rejected"), ["accept", "modify", "defer"]);
  assert.deepEqual(C.allowedActions("withdrawn"), ["accept", "modify", "defer"]);
  assert.deepEqual(C.allowedActions("stale"), ["accept", "modify", "reject", "withdraw", "defer"]);
  assert.deepEqual(C.allowedActions("not_in_lane"), []);
  assert.deepEqual(C.allowedActions("other"), []);
});

// ------------------------------------------------------------------ a draft decision
test("a draft with no action chosen is refused and nothing is chosen for the reviewer", () => {
  for (const draft of [undefined, {}, { action: "" }, { action: "", reason_code: REASON }]) {
    const r = C.checkDraft(DATA, "it2", draft);
    assert.equal(r.ok, false);
    assert.equal(r.record, null);
    assert.deepEqual(problemCodes(r), ["NO_ACTION_CHOSEN"]);
  }
});

test("a decision other than defer needs a reason from the closed list; defer needs none", () => {
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it2", { action: "accept" })), ["REASON_NOT_IN_LIST"]);
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it2", { action: "accept", reason_code: "BECAUSE" })), ["REASON_NOT_IN_LIST"]);
  const ok = C.checkDraft(DATA, "it2", { action: "accept", reason_code: REASON });
  assert.equal(ok.ok, true);
  const defer = C.checkDraft(DATA, "it2", { action: "defer" });
  assert.equal(defer.ok, true);
  assert.equal(defer.record.reason_code, null);
});

test("the draft record has the fields of S4gDecision that a reviewer decides, the next position and the hash of what was shown", () => {
  const r = C.checkDraft(DATA, "it2", { action: "accept", reason_code: REASON });
  const item = DATA.items.find((i) => i.item_id === "it2");
  assert.deepEqual(r.record, { item_id: "it2", seq: 11, action: "accept", reason_code: REASON, bound_sha256: item.payload_sha256 });
  assert.equal("actor" in r.record, false);
  assert.equal("at" in r.record, false);
});

test("modify may lower a draft's points but not raise them (SB4-D7); the same size is not lower", () => {
  assert.equal(C.RAISE_RULE, "lower_only");
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it2", { action: "modify", reason_code: "STRENGTH_LOWERED", modified_points: 3 })), ["RAISE_NOT_ALLOWED"]);
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it2", { action: "modify", reason_code: "STRENGTH_LOWERED", modified_points: 2 })), ["RAISE_NOT_ALLOWED"]);
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it2", { action: "modify", reason_code: "STRENGTH_LOWERED", modified_points: -1 })), ["MODIFIED_POINTS_INVALID"]);
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it2", { action: "modify", reason_code: "STRENGTH_LOWERED", modified_points: 0 })), ["MODIFIED_POINTS_INVALID"]);
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it2", { action: "modify", reason_code: "STRENGTH_LOWERED", modified_points: null })), ["MODIFIED_POINTS_INVALID"]);
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it2", { action: "modify", reason_code: "STRENGTH_LOWERED", modified_points: NaN })), ["MODIFIED_POINTS_INVALID"]);
  const ok = C.checkDraft(DATA, "it2", { action: "modify", reason_code: "STRENGTH_LOWERED", modified_points: 1 });
  assert.equal(ok.ok, true);
  assert.equal(ok.record.modified_points, 1);
});

test("decision SB4-D7 (DEFAULT_ASSUMED): another value of the rule changes the output", () => {
  const draft = { action: "modify", reason_code: "STRENGTH_LOWERED", modified_points: 3 };
  assert.deepEqual(C.RAISE_RULES, ["lower_only", "raise_within_ruleset_max"]);
  assert.equal(C.checkDraft(DATA, "it2", draft, { raiseRule: C.RAISE_RULE }).ok, false);
  assert.equal(C.checkDraft(DATA, "it2", draft, { raiseRule: "raise_within_ruleset_max", rulesetMax: 3 }).ok, true);
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it2", draft, { raiseRule: "raise_within_ruleset_max", rulesetMax: null })), ["RULESET_MAX_UNKNOWN"]);
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it2", { ...draft, modified_points: 4 }, { raiseRule: "raise_within_ruleset_max", rulesetMax: 3 })), ["RAISE_NOT_ALLOWED"]);
});

test("an action that the state does not offer is refused; endorse needs an accepted item; a stale item cannot be bound to the old hash", () => {
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it1", { action: "accept", reason_code: REASON })), ["ACTION_NOT_ALLOWED_IN_STATE"]);
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it2", { action: "endorse", reason_code: REASON })), ["NOT_ACCEPTED"]);
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it3", { action: "accept", reason_code: REASON })), ["STALE_BOUND_HASH"]);
  assert.equal(C.checkDraft(DATA, "it3", { action: "reject", reason_code: REASON }).ok, true);
  assert.equal(C.checkDraft(DATA, "it1", { action: "withdraw", reason_code: "SOURCE_RETRACTED" }).ok, true);
  assert.equal(C.checkDraft(DATA, "it5", { action: "endorse", reason_code: REASON }).ok, true);
});

test("an item that is not listed, an item with no draft event and an unknown action are refused", () => {
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "nope", { action: "accept", reason_code: REASON })), ["UNKNOWN_ITEM"]);
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it4", { action: "accept", reason_code: REASON })), ["NOT_IN_LANE"]);
  assert.deepEqual(problemCodes(C.checkDraft(DATA, "it2", { action: "approve", reason_code: REASON })), ["UNKNOWN_ACTION"]);
});

test("a draft with no points to accept is refused", () => {
  const d = clone(DATA);
  d.items[1].payload.points = null;
  assert.ok(problemCodes(C.checkDraft(d, "it2", { action: "accept", reason_code: REASON })).includes("POINTS_MISSING"));
});

test("a draft check does not change the data", () => {
  const before = JSON.stringify(DATA);
  C.checkDraft(DATA, "it2", { action: "accept", reason_code: REASON });
  C.replayAt(DATA, "2026-12-06T00:00:00Z", "single");
  assert.equal(JSON.stringify(DATA), before);
});

// ------------------------------------------------------------------ vocabulary and wording
test("the closed lists are the ones of SB4 section 2", () => {
  assert.deepEqual(C.HUMAN_ACTIONS, ["accept", "modify", "reject", "defer", "endorse", "withdraw"]);
  assert.deepEqual(C.ITEM_KINDS, ["4b_slot", "4d", "4f", "6a", "S20", "manual"]);
  assert.equal(DATA.reason_codes.length, 10);
});

test("the research-use-only line and the register caveat are the ones the page prints", () => {
  assert.match(C.RUO_NOTICE, /^Research use only\./);
  assert.match(C.RUO_NOTICE, /not a clinical result/);
  assert.equal(C.QA_CAVEAT, "Research QA, not clinical validation.");
});

test("a very deep value in the data does not hang or crash validation", () => {
  const d = clone(DATA);
  let deep = {};
  const top = deep;
  for (let i = 0; i < 5000; i++) { deep.x = {}; deep = deep.x; }
  d.items[0].payload.extra = top;
  assert.equal(C.validateData(d).ok, false);
});
