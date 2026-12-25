// Tests of the API client and problem mapper (web/js/si1_client.js; IMP100, task SI1-T04, in part; spec SI1 4.10 and API (C09)).
// Run: node --test tests/js/si1_client_check.mjs      No page, no network, no clock: the transport, the key generator and the wait are fakes. Every value is SYNTHETIC.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import path from "node:path";
import fs from "node:fs";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const require = createRequire(import.meta.url);
const C = require(path.join(root, "web", "js", "si1_client.js"));
const REGISTER = fs.readFileSync(path.join(root, "docs", "impl", "IMP35", "SI1_message_register.snapshot.tsv"), "utf8").split("\n").map((l) => l.split("\t"));
const row = (id) => REGISTER.find((r) => r[0] === id);

test("the problem mapper does what SI1 4.10 says for each status", () => {
  assert.deepEqual(C.mapProblem(401, {}), { kind: "sign_in", keepFormState: true, message: null, text: null });
  assert.deepEqual(C.mapProblem(404, {}), { kind: "not_found", message: null, text: "not found or not yours" });
  assert.deepEqual(C.mapProblem(409, { code: "run_in_flight" }), { kind: "conflict", openRunning: true, message: null, text: null });
  const resolves = [{ kind: "edit", label: "Reduce the case" }];
  const refusal = C.mapProblem(422, { code: "cap_exceeded", message_id: "SI1-M096", resolves_with: resolves });
  assert.deepEqual(refusal, { kind: "refusal", code: "cap_exceeded", actions: resolves, message: "SI1-M096", text: null });
  assert.notEqual(refusal.actions, resolves);  // a copy, so a screen cannot change the response it got
  assert.deepEqual(C.mapProblem(422, { resolves_with: "x" }).actions, []);
  for (const s of [500, 502, 503, 599]) assert.deepEqual(C.mapProblem(s, {}), { kind: "failure", isDecline: false, message: null, text: "Not retrieved: source unavailable" }, String(s));
  for (const s of [400, 418, 451, 600, 0, 302]) assert.equal(C.mapProblem(s, {}).kind, "error", String(s));
  assert.equal(C.mapProblem(401, null).kind, "sign_in");
  assert.equal(C.mapProblem(403, "text").kind, "explained");
});

test("a 403 code names its register row; an unknown or missing code falls back to the plain 'not permitted' row, never to raw text", () => {
  for (const [code, id] of Object.entries(C.FORBIDDEN_CODES)) {
    const r = row(id);
    assert.ok(r, id);
    assert.ok(r[2].split("|").map((x) => x.trim()).includes(code), `${id} has code ${r[2]}, not ${code}`);  // the register's code column names it
    assert.ok(r[3].trim().length > 0, id);  // and the row has a sentence
    assert.equal(C.mapProblem(403, { code }).message, id);
  }
  assert.equal(C.mapProblem(403, { code: "scope_missing" }).message, "SI1-M121");  // the register row for scope_missing has no text
  assert.equal(C.mapProblem(403, {}).message, "SI1-M121");
  assert.equal(C.mapProblem(403, { code: "__proto__" }).message, "SI1-M121");
  assert.equal(C.mapProblem(403, { code: "constructor" }).message, "SI1-M121");
  assert.equal(C.mapProblem(403, { code: "needs_human_session" }).message, "SI1-M116");
});

test("Retry-After is read as whole seconds only; any other form means the screen says only that the call was limited", () => {
  assert.equal(C.retryAfterSeconds("12"), 12);
  assert.equal(C.retryAfterSeconds(" 7 "), 7);
  for (const bad of ["Wed, 21 Oct 2026 07:28:00 GMT", "-1", "1.5", "", "123456", null, undefined, 5]) assert.equal(C.retryAfterSeconds(bad), null, String(bad));
  const m = C.mapProblem(429, {}, { "retry-after": "9" });
  assert.deepEqual([m.kind, m.retryAfter, m.retryRead, m.retrySpend], ["rate_limited", 9, true, false]);
  assert.equal(C.mapProblem(429, {}, {}).retryAfter, null);
});

test("an abstention is a result; limit stays between 1 and 100; the four creating operations are the ones that carry a key", () => {
  assert.equal(C.isAbstention({ status: "ABSTAINED" }), true);
  for (const x of [{ status: "ANSWERED" }, null, undefined, "ABSTAINED", {}]) assert.equal(C.isAbstention(x), false);
  assert.deepEqual([undefined, 0, -5, 1000, 50.9, "abc", NaN, Infinity, "30"].map(C.clampLimit), [25, 1, 1, 100, 50, 25, 25, 25, 30]);
  assert.deepEqual([[C.LIMIT_MIN, C.LIMIT_MAX, C.LIMIT_DEFAULT]], [[1, 100, 25]]);
  assert.equal(C.isIdempotent("POST", "/v1/cases"), true);
  assert.equal(C.isIdempotent("post", "/v1/runs"), true);
  assert.equal(C.isIdempotent("POST", "/v1/runs/run_1/retry"), true);
  assert.equal(C.isIdempotent("POST", "/v1/runs/run_1/replays"), true);
  assert.equal(C.isIdempotent("POST", "/v1/runs?x=1"), true);
  for (const [m, p] of [["GET", "/v1/cases"], ["POST", "/v1/runs/run_1/cancel"], ["POST", "/v1/cases/c1/import"], ["DELETE", "/v1/cases/c1"], ["POST", "/v2/cases"]]) assert.equal(C.isIdempotent(m, p), false, m + p);
  assert.equal(C.queryString({ b: 2, a: "x y", c: null, d: undefined }), "?a=x%20y&b=2");
  assert.equal(C.queryString({}), "");
});

function rig(script) {
  const log = { requests: [], sleeps: [], keys: 0 };
  const queue = [...script];
  const client = C.makeClient({
    transport: async (req) => { log.requests.push(req); const next = queue.shift(); if (next instanceof Error) throw next; return next; },
    newKey: () => "AAAAAAAAAAAAAAAA" + String(++log.keys),
    sleep: async (ms) => { log.sleeps.push(ms); }
  });
  return { client, log };
}
const ok = (body) => ({ status: 200, headers: {}, body });

test("the client needs its transport, key generator and wait; it has no default for any of them", () => {
  for (const missing of ["transport", "newKey", "sleep"]) {
    const o = { transport() {}, newKey() {}, sleep() {} };
    delete o[missing];
    assert.throws(() => C.makeClient(o), new RegExp(missing));
  }
  assert.throws(() => C.makeClient(), /transport/);
});

test("a creating call carries one Idempotency-Key; a caller-chosen value is kept; other calls carry none; the preview hash header is passed on", async () => {
  const { client, log } = rig([ok({}), ok({}), ok({}), ok({}), ok({})]);
  const a = await client.send("POST", "/v1/cases", { body: { x: 1 } });
  assert.equal(log.requests[0].headers["Idempotency-Key"], "AAAAAAAAAAAAAAAA1");
  assert.equal(a.stamp, "AAAAAAAAAAAAAAAA1");
  assert.deepEqual(log.requests[0].body, { x: 1 });
  await client.send("POST", "/v1/runs", { reuse: "BBBBBBBBBBBBBBBBBB", caseSpecHash: "abc" });
  assert.equal(log.requests[1].headers["Idempotency-Key"], "BBBBBBBBBBBBBBBBBB");
  assert.equal(log.requests[1].headers["X-Case-Spec-Hash"], "abc");
  await client.send("GET", "/v1/cases");
  assert.equal("Idempotency-Key" in log.requests[2].headers, false);
  await client.send("POST", "/v1/runs/run_1/cancel");
  assert.equal("Idempotency-Key" in log.requests[3].headers, false);
  assert.equal(log.keys, 1);  // only the first call asked for a new key
});

test("a read is retried once after a 429 with a Retry-After; a spend is never retried by the client", async () => {
  const limited = { status: 429, headers: { "Retry-After": "3" }, body: { code: "rate_limited" } };
  let r = rig([limited, ok({ items: [] })]);
  let res = await r.client.send("GET", "/v1/cases");
  assert.deepEqual([res.ok, res.attempts, r.log.sleeps, r.log.requests.length], [true, 2, [3000], 2]);
  r = rig([limited, limited, ok({})]);
  res = await r.client.send("GET", "/v1/cases");
  assert.deepEqual([res.ok, res.attempts, res.mapped.kind, r.log.requests.length], [false, 2, "rate_limited", 2]);  // once, not twice
  r = rig([{ status: 429, headers: {}, body: {} }, ok({})]);
  res = await r.client.send("GET", "/v1/cases");
  assert.deepEqual([res.attempts, r.log.sleeps], [1, []]);  // no usable wait, no retry
  for (const [m, p] of [["POST", "/v1/runs"], ["POST", "/v1/runs/run_1/retry"], ["POST", "/v1/runs/run_1/replays"], ["POST", "/v1/cases"], ["DELETE", "/v1/cases/c1"]]) {
    r = rig([limited, ok({})]);
    res = await r.client.send(m, p);
    assert.deepEqual([res.ok, res.attempts, r.log.requests.length, r.log.sleeps], [false, 1, 1, []], m + p);
  }
  r = rig([{ status: 503, headers: {}, body: {} }, ok({})]);
  res = await r.client.send("GET", "/v1/cases");
  assert.deepEqual([res.attempts, res.mapped.kind, res.mapped.text], [1, "failure", "Not retrieved: source unavailable"]);
});

test("a transport failure is 'offline' and the raw error string never reaches the result", async () => {
  const { client } = rig([new Error("TypeError: Failed to fetch https://example.invalid/secret")]);
  const res = await client.send("GET", "/v1/cases");
  assert.deepEqual([res.ok, res.status, res.mapped.kind], [false, 0, "offline"]);
  assert.ok(!JSON.stringify(res).includes("Failed to"));
});

test("paging follows next_cursor to the end, keeps limit in range, reads no total and stops on an error with the items so far", async () => {
  let r = rig([ok({ items: [1, 2], next_cursor: "c1", total: 99 }), ok({ items: [3], next_cursor: "c2" }), ok({ items: [4, 5], next_cursor: null })]);
  let res = await r.client.listAll("/v1/cases", { limit: 500 });
  assert.deepEqual([res.ok, res.items, res.pages], [true, [1, 2, 3, 4, 5], 3]);
  assert.deepEqual(r.log.requests.map((q) => q.path), ["/v1/cases?limit=100", "/v1/cases?cursor=c1&limit=100", "/v1/cases?cursor=c2&limit=100"]);
  r = rig([ok({ items: [1], next_cursor: "c1" }), { status: 500, headers: {}, body: {} }]);
  res = await r.client.listAll("/v1/cases");
  assert.deepEqual([res.ok, res.items, res.mapped.kind], [false, [1], "failure"]);
  assert.equal(r.log.requests[0].path, "/v1/cases?limit=25");
  r = rig([ok({ items: [1], next_cursor: "c1" }), ok({ items: [2], next_cursor: "c2" }), ok({ items: [3], next_cursor: "c3" })]);
  res = await r.client.listAll("/v1/cases", { maxPages: 2 });
  assert.deepEqual([res.items, res.pages], [[1, 2], 2]);  // a server that never ends cannot keep the client reading
  r = rig([ok({ items: [] })]);
  assert.deepEqual((await r.client.listAll("/v1/cases", { query: { status: "done" } })).items, []);
  assert.equal(r.log.requests[0].path, "/v1/cases?limit=25&status=done");
});

test("source: no network, storage, clock, console, random, markup sink or script loading in the module", () => {
  const src = fs.readFileSync(path.join(root, "web", "js", "si1_client.js"), "utf8");
  const pieces = ["fet" + "ch", "XMLHttp" + "Request", "Web" + "Socket", "Event" + "Source", "send" + "Beacon", "import" + "Scripts", "local" + "Storage", "session" + "Storage", "indexed" + "DB", "document." + "cookie",
    "Math." + "random", "Date." + "now", "new Da" + "te", "set" + "Timeout", "set" + "Interval", "console" + ".", "inner" + "HTML", "ev" + "al(", "window." + "open", "navigator" + ".", "locat" + "ion", "histo" + "ry."];
  for (const p of pieces) assert.ok(!src.includes(p), p);
});
