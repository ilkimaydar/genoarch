/* Genoarch SI1 API client and problem mapper (IMP100, spec SI1 sections 4.10 and API (C09); task SI1-T04, in part).
 *
 * Research use only. This module has no transport of its own and starts nothing: the caller hands it a function that sends one request and returns a promise of
 * { status, headers, body }. Nothing here touches the network, the clock or any stored value; the key generator and the wait are handed in as well. So the page that
 * loads it, or a test, decides what is connected. What it does: maps a problem document to what the screen should do (SI1 4.10), adds Idempotency-Key to the four
 * creating operations, keeps limit between 1 and 100 and follows next_cursor, retries a read once after a 429 and never retries a spend by itself, and never lets a
 * raw error string of the browser reach a screen. It maps by code and status only; the sentence shown comes from the message register by message id. The mapping of
 * 403 codes to register rows follows the register's code column and is UNVERIFIED against the live API (there is none).
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchSi1Client = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  // 403 problem codes and the register row that says it (code column of the message register).
  const FORBIDDEN_CODES = {
    no_grant: "SI1-M112", no_export_right: "SI1-M113", no_share_right: "SI1-M114", needs_mfa: "SI1-M115", needs_human_session: "SI1-M116",
    audit_unavailable: "SI1-M117", approval_required: "SI1-M119", no_break_glass: "SI1-M120", not_permitted: "SI1-M121"
  };
  const NOT_PERMITTED = "SI1-M121";
  // The two phrases that SI1 4.10 puts in quotation marks; every other sentence comes from the register by message id.
  const NOT_FOUND_TEXT = "not found or not yours";
  const SOURCE_DOWN_TEXT = "Not retrieved: source unavailable";
  const IDEMPOTENT = [["POST", /^\/v1\/cases$/], ["POST", /^\/v1\/runs$/], ["POST", /^\/v1\/runs\/[^/]+\/retry$/], ["POST", /^\/v1\/runs\/[^/]+\/replays$/]];
  const LIMIT_MIN = 1, LIMIT_MAX = 100, LIMIT_DEFAULT = 25;

  function has(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
  function header(h, name) {
    if (!h || typeof h !== "object") return null;
    const k = Object.keys(h).filter(function (x) { return x.toLowerCase() === name.toLowerCase(); })[0];
    return k === undefined ? null : h[k];
  }

  // Whole seconds from a Retry-After header, or null. A date form is not read here (UNVERIFIED): the screen then says only that the call was limited.
  function retryAfterSeconds(value) {
    if (typeof value !== "string" || !/^\d{1,5}$/.test(value.trim())) return null;
    return Number(value.trim());
  }

  // What the screen does for a response. kind is a closed word; message is a register row id or null; text is one of the two quoted phrases or null.
  function mapProblem(status, problem, headers) {
    const body = problem && typeof problem === "object" ? problem : {};
    const code = typeof body.code === "string" ? body.code : null;
    if (status === 401) return { kind: "sign_in", keepFormState: true, message: null, text: null };
    if (status === 403) return { kind: "explained", code: code, message: code !== null && has(FORBIDDEN_CODES, code) ? FORBIDDEN_CODES[code] : NOT_PERMITTED, text: null };
    if (status === 404) return { kind: "not_found", message: null, text: NOT_FOUND_TEXT };
    if (status === 409) return { kind: "conflict", openRunning: true, message: null, text: null };
    if (status === 422) return { kind: "refusal", code: code, actions: Array.isArray(body.resolves_with) ? body.resolves_with.slice() : [], message: typeof body.message_id === "string" ? body.message_id : null, text: null };
    if (status === 429) return { kind: "rate_limited", retryAfter: retryAfterSeconds(header(headers, "Retry-After")), retryRead: true, retrySpend: false, message: null, text: null };
    if (status >= 500 && status <= 599) return { kind: "failure", isDecline: false, message: null, text: SOURCE_DOWN_TEXT };
    return { kind: "error", message: null, text: null };
  }

  // An abstention is a result (HTTP 200, status ABSTAINED), never an error and never a failure.
  function isAbstention(result) { return !!result && typeof result === "object" && result.status === "ABSTAINED"; }

  function isIdempotent(method, path) {
    return IDEMPOTENT.some(function (r) { return r[0] === String(method).toUpperCase() && r[1].test(String(path).split("?")[0]); });
  }

  function clampLimit(n) {
    const x = Math.floor(Number(n));
    if (!isFinite(x)) return LIMIT_DEFAULT;
    return Math.min(LIMIT_MAX, Math.max(LIMIT_MIN, x));
  }

  function queryString(q) {
    const keys = Object.keys(q || {}).filter(function (k) { return q[k] !== undefined && q[k] !== null; }).sort();
    return keys.length ? "?" + keys.map(function (k) { return encodeURIComponent(k) + "=" + encodeURIComponent(String(q[k])); }).join("&") : "";
  }

  // opts: transport(request) -> Promise<{status, headers, body}>, newKey() -> string, sleep(ms) -> Promise. None has a default: a missing one is a thrown error.
  function makeClient(opts) {
    ["transport", "newKey", "sleep"].forEach(function (k) { if (!opts || typeof opts[k] !== "function") throw new Error("makeClient needs " + k); });

    async function send(method, path, o) {
      const options = o || {};
      const m = String(method).toUpperCase();
      const headers = Object.assign({}, options.headers || {});
      if (options.caseSpecHash) headers["X-Case-Spec-Hash"] = options.caseSpecHash;
      let stamp = null;
      if (isIdempotent(m, path)) { stamp = options.reuse || opts.newKey(); headers["Idempotency-Key"] = stamp; }
      const request = { method: m, path: path + queryString(options.query), headers: headers, body: options.body === undefined ? null : options.body };
      const read = m === "GET";
      let attempts = 0;
      for (;;) {
        attempts += 1;
        let res;
        try { res = await opts.transport(request); } catch (err) {
          return { ok: false, status: 0, body: null, attempts: attempts, stamp: stamp, mapped: { kind: "offline", message: null, text: null } };  // no raw error string is passed on
        }
        const mapped = res.status >= 200 && res.status < 300 ? null : mapProblem(res.status, res.body, res.headers);
        if (mapped && mapped.kind === "rate_limited" && read && attempts === 1 && mapped.retryAfter !== null) { await opts.sleep(mapped.retryAfter * 1000); continue; }  // a read retries once
        return { ok: mapped === null, status: res.status, body: res.body === undefined ? null : res.body, attempts: attempts, stamp: stamp, mapped: mapped };
      }
    }

    // All pages of a list, in order, by following next_cursor until it is null. limit is kept between 1 and 100. A total is never read or asked for.
    async function listAll(path, o) {
      const options = o || {};
      const items = [];
      let cursor = null, pages = 0;
      for (;;) {
        const res = await send("GET", path, { query: Object.assign({}, options.query || {}, { limit: clampLimit(options.limit), cursor: cursor }) });
        pages += 1;
        if (!res.ok) return { ok: false, items: items, pages: pages, mapped: res.mapped };
        const body = res.body || {};
        (Array.isArray(body.items) ? body.items : []).forEach(function (x) { items.push(x); });
        if (typeof body.next_cursor !== "string" || body.next_cursor === "" || pages >= (options.maxPages || 50)) return { ok: true, items: items, pages: pages, mapped: null };
        cursor = body.next_cursor;
      }
    }

    return { send: send, listAll: listAll };
  }

  return {
    FORBIDDEN_CODES: FORBIDDEN_CODES, NOT_FOUND_TEXT: NOT_FOUND_TEXT, SOURCE_DOWN_TEXT: SOURCE_DOWN_TEXT, LIMIT_MIN: LIMIT_MIN, LIMIT_MAX: LIMIT_MAX, LIMIT_DEFAULT: LIMIT_DEFAULT,
    mapProblem: mapProblem, isAbstention: isAbstention, isIdempotent: isIdempotent, clampLimit: clampLimit, retryAfterSeconds: retryAfterSeconds, queryString: queryString, makeClient: makeClient
  };
});
