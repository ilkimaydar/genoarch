/* Genoarch curation workspace view, release R2 preview (IMP78; specification SB4 row 4g, task SB4-16; sections 2, 4 (4g), 5, 6, 8 and 12).
 *
 * Research use only. This page shows evidence items that await a person's decision: the evidence first, then what has been recorded, then the decision controls.
 * Nothing is chosen for the reviewer: no action, no reason and no number is preselected, items are listed in a fixed order (by id, never by strength), and a draft
 * decision is only checked against the rules and shown as a record that is NOT stored and NOT sent. The page is connected to nothing: it makes no network request,
 * writes nothing to storage, cookies, the address bar or the page history, and prints nothing to the console (a test reads this file to prove it). Every string that
 * comes from data is put on the page as a text node; nothing from data is parsed as markup and no address in data becomes a link.
 *
 * The data are the SYNTHETIC events of the SB4 example (embedded below). They pass validateData() first; a failing data set shows a refusal and nothing else.
 * foldState() and replayAt() follow the rules of the reference workspace package (a test compares them with the replay table of the example). Wording checks, the
 * per-state table of allowed actions and the replay are previews of rules that the server enforces; this page enforces nothing.
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchCurationView = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // The SYNTHETIC demo data (the 4g example of SB4, without its free-text note lists). Written by docs/impl/IMP78/make_examples.py.
  /* EXAMPLE_DATA_BEGIN (written by docs/impl/IMP78/make_examples.py from docs/impl/IMP78/examples/curation_events.synthetic.json; a test compares them) */
  const EXAMPLE_DATA = {"synthetic_notice":"SYNTHETIC, not a real person","_synthetic":true,"_note":"SYNTHETIC fixtures: invented items, reviewers (rev_A, rev_B are placeholders, not people), citation keys and dates. No patient data. Points are placeholders for illustration.","base_points":{"PM2":1,"PP3":1},"reason_codes":["SOURCE_CHECKED","COUNT_CONFIRMED","PHENOTYPE_STATED","PARENTAGE_CONFIRMED","PHASE_CONFIRMED","STRENGTH_LOWERED","DUPLICATE_COHORT","SOURCE_RETRACTED","NOT_APPLICABLE","OUTSIDE_SCOPE"],"items":[{"item_id":"it1","kind":"4f","payload":{"variant":"1-200000100-C-T","code":"PS2","points":2,"evidence_date":"2026-10-01","citation_key":"SYN-CASE-1"},"payload_sha256":"8c9f2e4a40411fe31fe3c201c054d3f5f44b70a8da16978e4623329a23583615"},{"item_id":"it2","kind":"6a","payload":{"variant":"1-200000100-C-T","code":"PS3","points":2,"evidence_date":"2026-11-20","citation_key":"SYN-ASSAY-1"},"payload_sha256":"740977574fa0036a8acfd0a39d976df85d447c5f8efb8deb4b828238256bbb3b"},{"item_id":"it3","kind":"4d","payload":{"variant":"1-200000100-C-T","code":"PS4","points":1,"evidence_date":"2026-09-10","citation_key":"SYN-COHORT-1"},"payload_sha256":"1df211fdefc4b766fb4b331a4f35c39139e874215b1670585b7459a55d852da7"},{"item_id":"it4","kind":"6a","payload":{"variant":"1-200000100-C-T","code":"PS4","points":1,"evidence_date":"2026-09-10","citation_key":"SYN-COHORT-1"},"payload_sha256":"1df211fdefc4b766fb4b331a4f35c39139e874215b1670585b7459a55d852da7"},{"item_id":"it5","kind":"6a","payload":{"variant":"1-200000100-C-T","code":"PS3","points":1,"evidence_date":"2026-12-30","citation_key":"SYN-ASSAY-2"},"payload_sha256":"0a9d817794aa0622de569afa17989fbd017a1680b5818a73f51df9499767e6ea"}],"events":[{"seq":1,"t":"2026-12-01T09:00:00Z","actor":"machine","action":"draft","item_id":"it1"},{"seq":2,"t":"2026-12-01T09:00:01Z","actor":"machine","action":"draft","item_id":"it2"},{"seq":3,"t":"2026-12-01T09:00:02Z","actor":"machine","action":"draft","item_id":"it3"},{"seq":4,"t":"2026-12-01T09:00:03Z","actor":"machine","action":"draft","item_id":"it5"},{"seq":5,"t":"2026-12-03T10:00:00Z","actor":"rev_A","action":"accept","item_id":"it1","reason_code":"PHENOTYPE_STATED","bound_sha256":"8c9f2e4a40411fe31fe3c201c054d3f5f44b70a8da16978e4623329a23583615"},{"seq":6,"t":"2026-12-04T11:00:00Z","actor":"rev_A","action":"reject","item_id":"it2","reason_code":"NOT_APPLICABLE","bound_sha256":"740977574fa0036a8acfd0a39d976df85d447c5f8efb8deb4b828238256bbb3b"},{"seq":7,"t":"2026-12-05T12:00:00Z","actor":"rev_A","action":"accept","item_id":"it3","reason_code":"COUNT_CONFIRMED","bound_sha256":"1df211fdefc4b766fb4b331a4f35c39139e874215b1670585b7459a55d852da7"},{"seq":8,"t":"2026-12-08T08:00:00Z","actor":"rev_A","action":"accept","item_id":"it5","reason_code":"SOURCE_CHECKED","bound_sha256":"0a9d817794aa0622de569afa17989fbd017a1680b5818a73f51df9499767e6ea"},{"seq":9,"t":"2026-12-10T08:00:00Z","actor":"rev_B","action":"endorse","item_id":"it1","reason_code":"SOURCE_CHECKED","bound_sha256":"8c9f2e4a40411fe31fe3c201c054d3f5f44b70a8da16978e4623329a23583615"},{"seq":10,"t":"2026-12-20T00:00:00Z","actor":"system","action":"payload_changed","item_id":"it3","new_sha256":"74d933b869af0d707871c74ce49d57873c5dadf901d7aaed6338264b324964cb"}],"replay_expect":[{"as_of":"2026-12-02T00:00:00Z","policy":"single","counted":[],"total":2,"tier":"VUS"},{"as_of":"2026-12-06T00:00:00Z","policy":"single","counted":["it1","it3"],"total":5,"tier":"VUS"},{"as_of":"2026-12-06T00:00:00Z","policy":"two_person","counted":[],"total":2,"tier":"VUS"},{"as_of":"2026-12-09T00:00:00Z","policy":"single","counted":["it1","it3"],"total":5,"tier":"VUS","flags":["DATE_INCONSISTENT:it5"]},{"as_of":"2026-12-11T00:00:00Z","policy":"two_person","counted":["it1"],"total":4,"tier":"VUS"},{"as_of":"2027-01-10T00:00:00Z","policy":"single","counted":["it1","it5"],"total":5,"tier":"VUS","stale":["it3"]},{"as_of":"2027-01-10T00:00:00Z","policy":"two_person","counted":["it1"],"total":4,"tier":"VUS","stale":["it3"]}],"it3_changed_sha256":"74d933b869af0d707871c74ce49d57873c5dadf901d7aaed6338264b324964cb"};
  /* EXAMPLE_DATA_END */

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Vocabulary. SB4 section 2 (S4gDecision actions), section 4 (4g: one pending lane, closed reasons, policies), section 5 (the 4g message), section 8 (tests D1 to D7).

  const HUMAN_ACTIONS = ["accept", "modify", "reject", "defer", "endorse", "withdraw"];
  const SYSTEM_ACTIONS = ["draft", "payload_changed"];
  const ITEM_KINDS = ["4b_slot", "4d", "4f", "6a", "S20", "manual"]; // SB4 section 4, 4g: the producers that share one pending lane
  const POLICIES = ["single", "two_person"];
  const SYSTEM_ACTORS = ["machine", "system"];
  // Which human action is offered in which state: the design pick of the reference workspace package, not a sentence of the specification (UNVERIFIED against it).
  const ALLOWED_ACTIONS = {
    pending: ["accept", "modify", "reject", "defer"],
    accepted: ["reject", "withdraw", "endorse"],
    endorsed: ["reject", "withdraw"],
    rejected: ["accept", "modify", "defer"],
    withdrawn: ["accept", "modify", "defer"],
    stale: ["accept", "modify", "reject", "withdraw", "defer"]
  };
  const ACTION_WORDS = { accept: "Accept", modify: "Modify (lower the points)", reject: "Reject", defer: "Defer (decide later; no reason needed)",
    endorse: "Endorse (a second person confirms an accepted item)", withdraw: "Withdraw" };
  const STATE_WORDS = { pending: "Pending, not counted", accepted: "Accepted", endorsed: "Accepted and endorsed", rejected: "Rejected", withdrawn: "Withdrawn", stale: "Stale: evidence changed after acceptance",
    not_in_lane: "Not in the pending lane" };
  const KIND_WORDS = { "4b_slot": "4b slot", "4d": "4d candidate", "4f": "4f draft", "6a": "6a draft", S20: "S20 suggestion", manual: "Manual entry" };
  // Decision SB4-D6 (reviewer policy), recommended default (a): `single`, labelled, `two_person` selectable. DEFAULT_ASSUMED. The replay takes the policy as an input.
  const REVIEW_POLICY = "single";
  // Decision SB4-D7 (raising strength), recommended default (a): a reviewer may lower a draft's strength but not raise it. DEFAULT_ASSUMED. The other value that this page
  // can build is "raise_within_ruleset_max" (option (b)); it needs a ruleset maximum that no specification text gives, so the page has no default for it (UNVERIFIED).
  const RAISE_RULES = ["lower_only", "raise_within_ruleset_max"];
  const RAISE_RULE = "lower_only";
  const DEFAULT_SETTINGS = { policy: REVIEW_POLICY, raiseRule: RAISE_RULE, rulesetMax: null };
  // The research-use-only line of the 4g surfaces (the reference package's notice) and the register caveat of SB4 "Register changes proposed", row 4g.
  const RUO_NOTICE = "Research use only. This is research triage of evidence items, not a clinical result, and it gives no advice about any person's care.";
  const QA_CAVEAT = "Research QA, not clinical validation.";
  const PENDING_MESSAGE = "{n} evidence items await review and are not counted in this classification."; // SB4 section 5, row 4g
  const TOP_KEYS = ["base_points", "reason_codes", "items", "events", "replay_expect", "it3_changed_sha256"];
  // The SB4 fixture names the citation field `citation_key`, the reference package `citation_ref` (a spec conflict, listed in the README): exactly one of the two is read.
  const PAYLOAD_REQUIRED = ["variant", "code", "points", "evidence_date"];
  const PAYLOAD_KEYS = PAYLOAD_REQUIRED.concat(["citation_key", "citation_ref", "cohort_group"]);
  const EVENT_KEYS = ["seq", "t", "at", "actor", "action", "item_id", "reason_code", "bound_sha256", "new_sha256", "modified_points", "prev_hash", "hash", "note_digest"];
  const FORBIDDEN_KEYS = ["diagnosis", "dose", "route", "eligibility", "recommendation", "name", "contact", "email", "phone", "note", "notes", "comment", "free_text", "text", "message"];
  const TOKEN_RE = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$/; // the token form of the reference package
  const CODE_RE = /^[A-Z][A-Z0-9_]{0,63}$/;
  const KEY_RE = /^(?:[1-9]|1\d|2[0-2]|X|Y|MT)-\d{1,9}-[ACGT]{1,50}-[ACGT]{1,50}$/;
  const CITE_RE = TOKEN_RE;
  const HASH_RE = /^[0-9a-f]{64}$/;
  const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
  const TIME_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;
  const MAX_DEPTH = 40;
  const MAX_POINTS = 16; // as the reference package: a draft's points are numbers of at most 16 in size

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Small helpers

  function isObj(x) { return x !== null && typeof x === "object" && !Array.isArray(x); }
  function isStr(x) { return typeof x === "string" && x.length > 0; }
  function isInt(x) { return typeof x === "number" && Number.isInteger(x); }
  function isNum(x) { return typeof x === "number" && isFinite(x); }
  function has(list, x) { return list.indexOf(x) >= 0; }
  function plural(n, one, many) { return n + " " + (n === 1 ? one : many); }
  function clip(s, n) { s = String(s); return s.length > n ? s.slice(0, n) + "..." : s; }
  function fill(tpl, vals) { return String(tpl).replace(/\{(\w+)\}/g, function (m, k) { return Object.prototype.hasOwnProperty.call(vals, k) ? String(vals[k]) : m; }); }
  function words(s) { return String(s).replace(/_/g, " ").toLowerCase(); }
  function isDate(s) { return typeof s === "string" && DATE_RE.test(s) && !isNaN(Date.parse(s + "T00:00:00Z")); }
  function isTime(s) { return typeof s === "string" && TIME_RE.test(s) && !isNaN(Date.parse(s)); }
  function walk(node, ptr, fn, depth) {
    fn(ptr, node, depth);
    if (depth > MAX_DEPTH) return;
    if (Array.isArray(node)) node.forEach(function (x, i) { walk(x, ptr + "/" + i, fn, depth + 1); });
    else if (isObj(node)) Object.keys(node).forEach(function (k) { walk(node[k], ptr + "/" + k, fn, depth + 1); });
  }
  function citeOf(payload) {
    if ("citation_key" in payload) return payload.citation_key;
    return payload.citation_ref;
  }
  function at(ev) { return ev.t !== undefined ? ev.t : ev.at; } // the example names the time `t`, SB4 section 2 names it `at`: either is read (a spec conflict, listed in the README)

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Validation. Fails closed: any error means nothing from the data is shown.

  function validateData(data) {
    const errors = [];
    function err(code, ptr, message) { errors.push({ code: code, pointer: ptr, message: message }); }
    function need(cond, code, ptr, message) { if (!cond) err(code, ptr, message); return !!cond; }
    function finish() { return { ok: errors.length === 0, errors: errors }; }
    function only(obj, allowed, ptr) {
      Object.keys(obj).forEach(function (k) {
        if (k.charAt(0) === "_" || k === "synthetic_notice") return;
        if (!has(allowed, k)) err("SHAPE", ptr + "/" + k, "A part the contract does not have: free text and extra fields have no slot.");
      });
    }
    if (!isObj(data)) { err("SHAPE", "", "The data are not one object."); return finish(); }
    walk(data, "", function (ptr, node) {
      if (isObj(node)) Object.keys(node).forEach(function (k) { if (has(FORBIDDEN_KEYS, k.toLowerCase())) err("FORBIDDEN", ptr + "/" + k, "A part that the no-free-text and no-recommendation rules forbid."); });
    }, 0);
    only(data, TOP_KEYS, "");
    TOP_KEYS.forEach(function (k) { need(k in data, "SHAPE", "/" + k, "A required part is missing."); });
    if (errors.length) return finish();
    need(isObj(data.base_points) && Object.keys(data.base_points).every(function (k) { return CODE_RE.test(k) && isNum(data.base_points[k]); }), "SHAPE", "/base_points", "The base points are not codes with numbers.");
    const reasons = Array.isArray(data.reason_codes) ? data.reason_codes : [];
    need(reasons.length >= 1 && reasons.every(function (r) { return typeof r === "string" && CODE_RE.test(r); }) && new Set(reasons).size === reasons.length, "SHAPE", "/reason_codes",
      "The reason list is not a closed list of distinct codes.");
    const ids = {};
    if (need(Array.isArray(data.items) && data.items.length >= 1, "SHAPE", "/items", "The items are missing.")) {
      data.items.forEach(function (it, i) {
        const p = "/items/" + i;
        if (!need(isObj(it), "SHAPE", p, "An item is not an object.")) return;
        only(it, ["item_id", "kind", "payload", "payload_sha256"], p);
        need(typeof it.item_id === "string" && TOKEN_RE.test(it.item_id) && !ids[it.item_id], "SHAPE", p + "/item_id", "The item id is not a distinct plain token.");
        ids[it.item_id] = true;
        need(has(ITEM_KINDS, it.kind), "SHAPE", p + "/kind", "The kind is not one of the producers of the pending lane.");
        need(typeof it.payload_sha256 === "string" && HASH_RE.test(it.payload_sha256), "SHAPE", p + "/payload_sha256", "The payload hash is malformed.");
        const pl = it.payload;
        if (!need(isObj(pl), "SHAPE", p + "/payload", "The payload is not an object.")) return;
        only(pl, PAYLOAD_KEYS, p + "/payload");
        PAYLOAD_REQUIRED.forEach(function (k) { need(k in pl, "SHAPE", p + "/payload/" + k, "A payload field is missing."); });
        need(("citation_key" in pl) !== ("citation_ref" in pl), "SHAPE", p + "/payload/citation_key", "A payload names its citation once: as citation_key or as citation_ref.");
        if ("cohort_group" in pl) need(typeof pl.cohort_group === "string" && TOKEN_RE.test(pl.cohort_group), "SHAPE", p + "/payload/cohort_group", "The cohort group is not a plain token.");
        need(typeof pl.variant === "string" && KEY_RE.test(pl.variant), "SHAPE", p + "/payload/variant", "The variant is not a canonical variant key.");
        need(typeof pl.code === "string" && CODE_RE.test(pl.code), "SHAPE", p + "/payload/code", "The criterion code is not a plain code.");
        need(pl.points === null || (isNum(pl.points) && Math.abs(pl.points) <= MAX_POINTS), "SHAPE", p + "/payload/points", "The points are not a number of at most 16 in size, or null.");
        need(isDate(pl.evidence_date), "SHAPE", p + "/payload/evidence_date", "The evidence date is not a year-month-day date.");
        need(typeof citeOf(pl) === "string" && CITE_RE.test(citeOf(pl)), "SHAPE", p + "/payload/citation_key", "The citation key is not a plain token.");
      });
    }
    let lastSeq = 0;
    if (need(Array.isArray(data.events), "SHAPE", "/events", "The events are not a list.")) {
      data.events.forEach(function (ev, i) {
        const p = "/events/" + i;
        if (!need(isObj(ev), "SHAPE", p, "An event is not an object.")) return;
        only(ev, EVENT_KEYS, p);
        ["prev_hash", "hash", "note_digest"].forEach(function (k) { if (k in ev) need(typeof ev[k] === "string" && HASH_RE.test(ev[k]), "SHAPE", p + "/" + k, "A chain digest is malformed (this page does not verify the chain)."); });
        need(isInt(ev.seq) && ev.seq === lastSeq + 1, "SEQ", p + "/seq", "The positions are not 1, 2, 3 in order (a second writer on one history is refused by position).");
        lastSeq = isInt(ev.seq) ? ev.seq : lastSeq;
        need(isTime(at(ev)) && !("t" in ev && "at" in ev), "SHAPE", p + "/t", "The time is not a UTC time like 2026-12-01T09:00:00Z.");
        need(typeof ev.actor === "string" && TOKEN_RE.test(ev.actor), "SHAPE", p + "/actor", "The actor is not a plain token.");
        const system = has(SYSTEM_ACTIONS, ev.action);
        need(system || has(HUMAN_ACTIONS, ev.action), "SHAPE", p + "/action", "The action is not one of the closed list.");
        need(typeof ev.item_id === "string" && ids[ev.item_id] === true, "SHAPE", p + "/item_id", "The event names an item that is not in the list.");
        if (system) need(has(SYSTEM_ACTORS, ev.actor), "SHAPE", p + "/actor", "A system action has to come from machine or system.");
        else need(!has(SYSTEM_ACTORS, ev.actor), "SHAPE", p + "/actor", "A decision has to come from a person, not from machine or system.");
        if (has(HUMAN_ACTIONS, ev.action) && ev.action !== "defer") need(has(reasons, ev.reason_code), "SHAPE", p + "/reason_code", "A decision needs a reason code from the closed list.");
        if (has(["accept", "modify", "endorse"], ev.action)) need(typeof ev.bound_sha256 === "string" && HASH_RE.test(ev.bound_sha256), "SHAPE", p + "/bound_sha256", "A decision is bound to the hash of what the reviewer saw.");
        if (ev.action === "payload_changed") need(typeof ev.new_sha256 === "string" && HASH_RE.test(ev.new_sha256), "SHAPE", p + "/new_sha256", "A changed payload names its new hash.");
        if (ev.action === "modify") need(isNum(ev.modified_points), "SHAPE", p + "/modified_points", "A modification names the lowered points.");
      });
    }
    if (need(Array.isArray(data.replay_expect), "SHAPE", "/replay_expect", "The replay table is not a list.")) {
      data.replay_expect.forEach(function (r, i) {
        need(isObj(r) && isTime(r.as_of) && has(POLICIES, r.policy) && Array.isArray(r.counted), "SHAPE", "/replay_expect/" + i, "A replay row is malformed.");
      });
    }
    need(typeof data.it3_changed_sha256 === "string" && HASH_RE.test(data.it3_changed_sha256), "SHAPE", "/it3_changed_sha256", "The changed hash is malformed.");
    return finish();
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // The history folded into states (SB4 section 4, 4g; section 6 for the date rules). A port of the reference workspace's fold and replay.

  function itemById(data, id) { return data.items.filter(function (x) { return x.item_id === id; })[0]; }

  function foldState(data, asOf) {
    const tracks = {};
    const problems = [];
    const cut = asOf ? Date.parse(asOf) : null;
    data.events.slice().sort(function (a, b) { return a.seq - b.seq; }).forEach(function (ev) {
      if (cut !== null && Date.parse(at(ev)) > cut) return;
      const it = ev.item_id;
      if (ev.action === "draft") { tracks[it] = { state: "pending", sha: itemById(data, it).payload_sha256, bound: null, acceptor: null, endorser: null, points: null }; return; }
      const tr = tracks[it];
      if (!tr) { problems.push("ENTRY_BEFORE_DRAFT:" + it); return; }
      if (ev.action === "payload_changed") {
        tr.sha = ev.new_sha256;
        if ((tr.state === "accepted" || tr.state === "endorsed") && tr.bound !== tr.sha) tr.state = "stale";
      } else if (ev.action === "accept" || ev.action === "modify") {
        const seen = itemById(data, it);
        if (seen.payload_sha256 !== ev.bound_sha256) { problems.push("REVISION_MISSING:" + it); return; }
        tr.state = "accepted"; tr.bound = ev.bound_sha256; tr.acceptor = ev.actor; tr.endorser = null;
        tr.points = ev.action === "modify" ? ev.modified_points : seen.payload.points;
        if (tr.bound !== tr.sha) tr.state = "stale";
      } else if (ev.action === "endorse" && tr.state === "accepted") { tr.state = "endorsed"; tr.endorser = ev.actor; }
      else if (ev.action === "reject") tr.state = "rejected";
      else if (ev.action === "defer") tr.state = "pending";
      else if (ev.action === "withdraw") tr.state = "withdrawn";
    });
    return { tracks: tracks, problems: problems };
  }

  /* The state of the workspace at asOf (a UTC time) under a policy: what counts, what waits. No totals and no band: the page makes no classification. */
  function replayAt(data, asOf, policy) {
    if (!has(POLICIES, policy)) throw new Error("The policy is not single or two_person.");
    if (!isTime(asOf)) throw new Error("The time is not a UTC time.");
    const f = foldState(data, asOf);
    const want = policy === "single" ? ["accepted", "endorsed"] : ["endorsed"];
    const ids = Object.keys(f.tracks).sort();
    const counted = [];
    const flags = f.problems.slice();
    ids.forEach(function (id) {
      const tr = f.tracks[id];
      if (!has(want, tr.state)) return;
      const seen = itemById(data, id);
      if (Date.parse(seen.payload.evidence_date + "T00:00:00Z") > Date.parse(asOf.slice(0, 10) + "T00:00:00Z")) flags.push("DATE_INCONSISTENT:" + id); // accepted before its own evidence existed
      else counted.push(id);
    });
    function inState(list) { return ids.filter(function (id) { return has(list, f.tracks[id].state); }); }
    return { as_of: asOf, policy: policy, counted: counted, pending: inState(["pending", "stale"]), stale: inState(["stale"]), rejected: inState(["rejected"]), withdrawn: inState(["withdrawn"]),
      awaiting_endorsement: policy === "two_person" ? inState(["accepted"]) : [], flags: flags.sort() };
  }

  function itemStates(data) {
    const f = foldState(data, null);
    const out = {};
    data.items.forEach(function (it) { out[it.item_id] = f.tracks[it.item_id] ? f.tracks[it.item_id].state : "not_in_lane"; });
    return out;
  }
  function pendingCount(data) {
    const s = itemStates(data);
    return Object.keys(s).filter(function (k) { return s[k] === "pending" || s[k] === "stale"; }).length;
  }
  function stateCounts(data) {
    const s = itemStates(data);
    const out = {};
    Object.keys(s).forEach(function (k) { out[s[k]] = (out[s[k]] || 0) + 1; });
    return out;
  }
  /* Groups of items that share one citation key, variant and criterion: a cohort counts once (SB4 section 4, 4g: citation-key dedupe; conflict 9). */
  function dedupeGroups(data) {
    const by = {};
    data.items.forEach(function (it) { const k = [citeOf(it.payload), it.payload.variant, it.payload.code].join("|"); (by[k] = by[k] || []).push(it.item_id); });
    return Object.keys(by).map(function (k) { return by[k]; }).filter(function (g) { return g.length > 1; });
  }
  /* Items that name the same cohort group for the same variant and criterion (as the reference package lists them). They are shown, never merged or dropped here. */
  function cohortOverlaps(data) {
    const by = {};
    data.items.forEach(function (it) { if (it.payload.cohort_group !== undefined) { const k = [it.payload.variant, it.payload.code, it.payload.cohort_group].join("|"); (by[k] = by[k] || []).push(it.item_id); } });
    return Object.keys(by).map(function (k) { return by[k].slice().sort(); }).filter(function (g) { return g.length > 1; }).sort();
  }
  function allowedActions(state) { return ALLOWED_ACTIONS[state] ? ALLOWED_ACTIONS[state].slice() : []; }
  function itemHistory(data, id) { return data.events.filter(function (e) { return e.item_id === id; }).sort(function (a, b) { return a.seq - b.seq; }); }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // A draft decision is checked against the rules of the reference workspace (its check() method) and shown; it is never written. The reviewer's own identity and
  // the time come from the signed-in session when the platform is connected, so they are not asked for here.

  function checkDraft(data, itemId, draft, settings) {
    const st = Object.assign({}, DEFAULT_SETTINGS, settings || {});
    const problems = [];
    function bad(code, message) { problems.push({ code: code, message: message }); }
    const item = itemById(data, itemId);
    if (!item) { bad("UNKNOWN_ITEM", "This item is not in the list."); return { ok: false, problems: problems, record: null }; }
    const tr = foldState(data, null).tracks[itemId];
    if (!tr) { bad("NOT_IN_LANE", "This item has no draft event, so it is not in the pending lane and cannot be decided."); return { ok: false, problems: problems, record: null }; }
    const d = draft || {};
    const action = d.action || "";
    if (!action) bad("NO_ACTION_CHOSEN", "Choose one action. None is chosen for you.");
    else if (!has(HUMAN_ACTIONS, action)) bad("UNKNOWN_ACTION", "The action is not one of the closed list.");
    if (action && has(HUMAN_ACTIONS, action)) {
      if (action !== "defer" && !has(data.reason_codes, d.reason_code)) bad("REASON_NOT_IN_LIST", "Choose a reason code from the list. A decision other than defer needs one.");
      if (has(["accept", "modify", "endorse"], action) && item.payload_sha256 !== tr.sha) bad("STALE_BOUND_HASH", "The evidence changed after it was shown, so a decision cannot be bound to what you saw. Open the new version first.");
      if (action === "endorse") { if (tr.state !== "accepted") bad("NOT_ACCEPTED", "Only an accepted item can be endorsed. The endorser must be a different person than the one who accepted; the platform checks that when it is connected."); }
      else if (!has(ALLOWED_ACTIONS[tr.state], action)) bad("ACTION_NOT_ALLOWED_IN_STATE", "This action is not offered for an item in this state.");
      if ((action === "accept" || action === "modify") && item.payload.points === null) bad("POINTS_MISSING", "The draft has no points, so there is nothing to accept or lower.");
      if (action === "modify") {
        const old = item.payload.points, nu = d.modified_points;
        if (old !== null) {
          if (!isNum(nu) || nu === 0 || nu * old <= 0) bad("MODIFIED_POINTS_INVALID", "Enter lowered points: a number that is not zero and has the same sign as the draft's points.");
          else if (st.raiseRule === "lower_only" && Math.abs(nu) >= Math.abs(old)) bad("RAISE_NOT_ALLOWED", "A reviewer may lower a draft's strength but not raise it. Raising needs a new cited item (SB4-D7, default (a)).");
          else if (st.raiseRule === "raise_within_ruleset_max") {
            if (!isNum(st.rulesetMax)) bad("RULESET_MAX_UNKNOWN", "No ruleset maximum is set, so a change of strength cannot be checked.");
            else if (Math.abs(nu) > Math.abs(st.rulesetMax)) bad("RAISE_NOT_ALLOWED", "The points are above the ruleset maximum.");
          }
        }
      }
    }
    if (problems.length) return { ok: false, problems: problems, record: null };
    const seqs = data.events.map(function (e) { return e.seq; });
    const record = { item_id: itemId, seq: (seqs.length ? Math.max.apply(null, seqs) : 0) + 1, action: action, reason_code: action === "defer" ? null : d.reason_code, bound_sha256: item.payload_sha256 };
    if (action === "modify") record.modified_points = d.modified_points;
    return { ok: true, problems: [], record: record };
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // Drawing. Text nodes only; nothing from data is parsed as markup.

  function h(doc, tag, attrs, kids) {
    const el = doc.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (attrs[k] === null || attrs[k] === undefined) return;
        if (k === "text") el.textContent = String(attrs[k]);
        else el.setAttribute(k, String(attrs[k]));
      });
    }
    (kids || []).forEach(function (c) {
      if (c === null || c === undefined) return;
      el.appendChild(typeof c === "string" ? doc.createTextNode(c) : c);
    });
    return el;
  }
  function tag(doc, state, label) { return h(doc, "span", { class: "cw-tag", "data-state": state, text: label }); }
  function mono(doc, text) { return h(doc, "span", { class: "cw-mono", text: text }); }
  function reasonLabel(code) { const w = words(code); return w.charAt(0).toUpperCase() + w.slice(1) + " (" + code + ")"; }

  function renderRefusal(doc, errors) {
    const box = h(doc, "section", { class: "cw-refusal", id: "cw-refusal", role: "group", "aria-labelledby": "cw-refusal-h" });
    box.appendChild(h(doc, "h2", { id: "cw-refusal-h", tabindex: "-1", text: "Not shown: the data did not pass the checks" }));
    box.appendChild(h(doc, "p", { text: "Nothing from these data is shown. Each problem below names a rule and a place, never the text that was refused." }));
    const ul = h(doc, "ul", { class: "cw-problems" });
    errors.slice(0, 40).forEach(function (e) {
      ul.appendChild(h(doc, "li", {}, [mono(doc, e.code), " ", mono(doc, clip(e.pointer || "(whole data)", 120)), ": " + e.message]));
    });
    box.appendChild(ul);
    if (errors.length > 40) box.appendChild(h(doc, "p", { text: (errors.length - 40) + " more problems are not listed." }));
    return box;
  }

  function factList(doc, pairs) {
    const dl = h(doc, "dl", { class: "cw-facts" });
    pairs.forEach(function (p) { dl.appendChild(h(doc, "div", {}, [h(doc, "dt", { text: p[0] }), h(doc, "dd", {}, [typeof p[1] === "string" ? doc.createTextNode(p[1]) : p[1]])])); });
    return dl;
  }

  function historyLines(doc, data, id) {
    const evs = itemHistory(data, id);
    const ul = h(doc, "ul", { class: "cw-hist" });
    if (!evs.length) { ul.appendChild(h(doc, "li", { class: "cw-none", text: "Nothing is recorded on this item." })); return ul; }
    evs.forEach(function (e) {
      const bits = ["Position " + e.seq + ", " + at(e) + ", " + e.actor + ": " + e.action];
      if (e.reason_code) bits.push("reason " + e.reason_code);
      ul.appendChild(h(doc, "li", {}, [bits.join(", ")]));
    });
    return ul;
  }

  function composer(doc, data, item, state) {
    const id = item.item_id;
    const actions = allowedActions(state);
    const fs = h(doc, "fieldset", { class: "cw-decide", "data-item": id });
    fs.appendChild(h(doc, "legend", { text: "Your decision on item " + id + " (a draft: nothing is stored or sent)" }));
    const grp = h(doc, "div", { class: "cw-radios", role: "radiogroup", "aria-label": "Action for item " + id });
    actions.forEach(function (a) {
      const rid = "cw-act-" + id + "-" + a;
      grp.appendChild(h(doc, "div", { class: "cw-radio" }, [h(doc, "input", { type: "radio", name: "cw-act-" + id, id: rid, value: a }), h(doc, "label", { for: rid, text: ACTION_WORDS[a] })]));
    });
    fs.appendChild(grp);
    const sel = h(doc, "select", { id: "cw-reason-" + id, name: "cw-reason-" + id });
    sel.appendChild(h(doc, "option", { value: "", text: "Choose a reason code" }));
    data.reason_codes.forEach(function (c) { sel.appendChild(h(doc, "option", { value: c, text: reasonLabel(c) })); });
    fs.appendChild(h(doc, "p", { class: "cw-field" }, [h(doc, "label", { for: "cw-reason-" + id, text: "Reason code (every action except defer needs one)" }), h(doc, "br"), sel]));
    fs.appendChild(h(doc, "p", { class: "cw-field" }, [h(doc, "label", { for: "cw-pts-" + id, text: "Lowered points (modify only: smaller in size than the draft's, same sign)" }), h(doc, "br"),
      h(doc, "input", { type: "number", id: "cw-pts-" + id, name: "cw-pts-" + id, step: "any", inputmode: "decimal" })]));
    fs.appendChild(h(doc, "p", { class: "cw-btnrow" }, [
      h(doc, "button", { type: "button", class: "cw-btn", "data-do": "check", "data-item": id, text: "Check this draft decision" }),
      h(doc, "button", { type: "button", class: "cw-btn", "data-do": "clear", "data-item": id, text: "Clear my choices" })]));
    fs.appendChild(h(doc, "div", { class: "cw-out", id: "cw-out-" + id, role: "status", "aria-live": "polite" }));
    return fs;
  }

  function renderItem(doc, data, item, states, groups) {
    const id = item.item_id, state = states[id], pl = item.payload;
    const art = h(doc, "article", { class: "cw-item", id: "cw-item-" + id, "aria-labelledby": "cw-item-" + id + "-h", "data-state": state });
    art.appendChild(h(doc, "h3", { id: "cw-item-" + id + "-h" }, ["Item " + id + " ", tag(doc, state, STATE_WORDS[state]), " ", tag(doc, "kind", KIND_WORDS[item.kind])]));
    art.appendChild(h(doc, "h4", { text: "Evidence" }));
    art.appendChild(factList(doc, [["Variant", mono(doc, pl.variant)], ["Criterion code", mono(doc, pl.code)],
      ["Points drafted", pl.points === null ? "None drafted" : String(pl.points) + " (a placeholder value from a SYNTHETIC fixture)"], ["Evidence date", pl.evidence_date],
      ["Citation key", mono(doc, citeOf(pl))]].concat(pl.cohort_group === undefined ? [] : [["Cohort group", mono(doc, pl.cohort_group)]], [["Payload hash (what you would be bound to)", mono(doc, item.payload_sha256)]])));
    groups.filter(function (g) { return has(g, id); }).forEach(function (g) {
      art.appendChild(h(doc, "p", { class: "cw-note", text: "Same citation key, variant and criterion as " + g.filter(function (x) { return x !== id; }).join(", ") + ": a cohort counts once." }));
    });
    cohortOverlaps(data).filter(function (g) { return has(g, id); }).forEach(function (g) {
      art.appendChild(h(doc, "p", { class: "cw-note", text: "Same cohort group, variant and criterion as " + g.filter(function (x) { return x !== id; }).join(", ") + ": a cohort counts once, and a person decides which item stands." }));
    });
    if (state === "stale") art.appendChild(h(doc, "p", { class: "cw-note", text: "The payload changed after this item was accepted. The evidence shown is the version that was accepted; a new decision needs the new version." }));
    art.appendChild(h(doc, "h4", { text: "Recorded on this item" }));
    art.appendChild(historyLines(doc, data, id));
    if (state === "not_in_lane") art.appendChild(h(doc, "p", { class: "cw-note", text: "This item has no draft event, so it is not in the pending lane and no decision can be drafted for it." }));
    else art.appendChild(composer(doc, data, item, state));
    return art;
  }

  function renderSummary(doc, data, drafts) {
    const frag = doc.createDocumentFragment();
    frag.appendChild(h(doc, "p", { class: "cw-pending", id: "cw-pending", text: fill(PENDING_MESSAGE, { n: pendingCount(data) }) }));
    const counts = stateCounts(data);
    const order = ["pending", "stale", "accepted", "endorsed", "rejected", "withdrawn", "not_in_lane"];
    frag.appendChild(h(doc, "p", { id: "cw-counts", text: "Items: " + data.items.length + ". " + order.filter(function (s) { return counts[s]; }).map(function (s) { return words(STATE_WORDS[s].split(":")[0]) + " " + counts[s]; }).join(", ") + "." }));
    frag.appendChild(h(doc, "p", { id: "cw-policy-line", text: "Review policy shown: " + REVIEW_POLICY + " (SB4-D6, default (a); labelled DEFAULT_ASSUMED). The replay below can use either policy." }));
    frag.appendChild(h(doc, "p", { id: "cw-drafts", text: "Draft decisions checked in this tab: " + drafts + ". They are not stored, and the counts above do not change." }));
    return frag;
  }

  function renderReasons(doc, data) {
    const ul = h(doc, "ul", { class: "cw-reasons" });
    data.reason_codes.forEach(function (c) { ul.appendChild(h(doc, "li", {}, [mono(doc, c), " " + words(c)])); });
    return ul;
  }

  function renderReplay(doc, r) {
    const box = h(doc, "div", { class: "cw-replay-out" });
    box.appendChild(h(doc, "p", { class: "cw-statusline", text: "As of " + r.as_of + ", policy " + r.policy + "." }));
    function line(label, list) { return h(doc, "li", {}, [label + ": " + (list.length ? list.join(", ") : "none")]); }
    const ul = h(doc, "ul", { class: "cw-plain" });
    ul.appendChild(line("Counted", r.counted));
    ul.appendChild(line("Pending, not counted", r.pending));
    ul.appendChild(line("Stale", r.stale));
    if (r.policy === "two_person") ul.appendChild(line("Accepted, awaiting an endorser", r.awaiting_endorsement));
    ul.appendChild(line("Rejected", r.rejected));
    ul.appendChild(line("Withdrawn", r.withdrawn));
    ul.appendChild(line("Flags", r.flags));
    box.appendChild(ul);
    box.appendChild(h(doc, "p", { class: "cw-meta", text: "An item counts only if it was accepted (and endorsed, under two_person) by this time, its evidence is dated by this time, and it was not withdrawn by this time. Later decisions cannot leak into an earlier date. No total and no band is shown." }));
    return box;
  }

  function renderHistory(doc, data) {
    const wrap = h(doc, "div", { class: "cw-scroll", tabindex: "0", role: "region", "aria-label": "Event history table, scrolls sideways" });
    const table = h(doc, "table", { class: "cw-table", "aria-labelledby": "cw-hist-cap" });
    table.appendChild(h(doc, "thead", {}, [h(doc, "tr", {}, ["Position", "Time (UTC)", "Actor", "Action", "Item", "Reason code"].map(function (t) { return h(doc, "th", { scope: "col", text: t }); }))]));
    const tb = h(doc, "tbody");
    data.events.slice().sort(function (a, b) { return a.seq - b.seq; }).forEach(function (e) {
      tb.appendChild(h(doc, "tr", {}, [h(doc, "th", { scope: "row", text: String(e.seq) }), h(doc, "td", { text: at(e) }), h(doc, "td", { text: e.actor }), h(doc, "td", { text: e.action }),
        h(doc, "td", { text: e.item_id }), h(doc, "td", {}, [e.reason_code ? mono(doc, e.reason_code) : "none"])]));
    });
    table.appendChild(tb);
    wrap.appendChild(table);
    const frag = doc.createDocumentFragment();
    frag.appendChild(h(doc, "p", { class: "cw-meta", id: "cw-hist-cap", text: "Every recorded event, in order. The actor names are placeholders, not people. Chain digests, where the data carry them, are not checked by this page." }));
    frag.appendChild(wrap);
    return frag;
  }

  function renderDraftOutput(doc, res) {
    const box = h(doc, "div", { class: "cw-draft" });
    if (!res.ok) {
      box.appendChild(h(doc, "p", { class: "cw-statusline", text: plural(res.problems.length, "problem", "problems") + " with this draft. Nothing was recorded." }));
      const ul = h(doc, "ul", { class: "cw-problems" });
      res.problems.forEach(function (p) { ul.appendChild(h(doc, "li", {}, [mono(doc, p.code), ": " + p.message])); });
      box.appendChild(ul);
    } else {
      box.appendChild(h(doc, "p", { class: "cw-statusline", text: "Draft decision. Not stored. Not sent. Nothing on this page changes." }));
      const rec = res.record;
      const pairs = [["Item", mono(doc, rec.item_id)], ["Position the writer expects", String(rec.seq)], ["Action", rec.action], ["Reason code", rec.reason_code === null ? "None (defer needs none)" : mono(doc, rec.reason_code)],
        ["Bound to the hash of what you saw", mono(doc, rec.bound_sha256)]];
      if (rec.modified_points !== undefined) pairs.push(["Lowered points", String(rec.modified_points)]);
      pairs.push(["Who and when", "Set by the signed-in session when the platform is connected. This page is not."]);
      box.appendChild(factList(doc, pairs));
    }
    box.appendChild(h(doc, "p", { class: "cw-meta", text: RUO_NOTICE + " " + QA_CAVEAT }));
    return box;
  }

  // ---------------------------------------------------------------------------------------------------------------------------------------
  // The page controller.

  function initPage(doc, data, opts) {
    try { return initPageUnsafe(doc, data, opts); } catch (e) {
      const box = doc.getElementById("cw-items");
      if (box) { box.textContent = ""; box.appendChild(h(doc, "p", { class: "cw-statusline", role: "alert", text: "This page could not draw these data. Nothing is shown. No action was taken." })); }
      return { ok: false, errors: [{ code: "DRAW", pointer: "", message: "The page could not draw the data." }], state: { drafts: {}, shown: null } };
    }
  }
  function initPageUnsafe(doc, data, opts) {
    const settings = Object.assign({}, DEFAULT_SETTINGS, opts && opts.settings ? opts.settings : {});
    const items = doc.getElementById("cw-items");
    const summary = doc.getElementById("cw-summary");
    const reasons = doc.getElementById("cw-reasons");
    const histBox = doc.getElementById("cw-history");
    const live = doc.getElementById("cw-live");
    const asofInput = doc.getElementById("cw-asof");
    const policySel = doc.getElementById("cw-policy");
    const replayOut = doc.getElementById("cw-replay-out");
    const state = { drafts: {}, shown: null };
    function say(t) { if (live) live.textContent = t; }
    const v = validateData(data);
    if (!v.ok) {
      [summary, reasons, histBox, replayOut].forEach(function (n) { if (n) n.textContent = ""; });
      items.textContent = "";
      items.appendChild(renderRefusal(doc, v.errors));
      say("Data not shown. " + plural(v.errors.length, "problem", "problems") + " found.");
      return { ok: false, errors: v.errors, state: state };
    }
    const states = itemStates(data);
    const groups = dedupeGroups(data);
    function drawSummary() { summary.textContent = ""; summary.appendChild(renderSummary(doc, data, Object.keys(state.drafts).length)); }
    drawSummary();
    items.textContent = "";
    data.items.slice().sort(function (a, b) { return a.item_id < b.item_id ? -1 : a.item_id > b.item_id ? 1 : 0; }).forEach(function (it) { items.appendChild(renderItem(doc, data, it, states, groups)); });
    reasons.textContent = "";
    reasons.appendChild(renderReasons(doc, data));
    histBox.textContent = "";
    histBox.appendChild(renderHistory(doc, data));
    state.shown = data;

    function readDraft(fs) {
      const checked = fs.querySelector('input[type="radio"]:checked');
      const sel = fs.querySelector("select");
      const num = fs.querySelector('input[type="number"]');
      const raw = num && num.value !== "" ? Number(num.value) : null;
      return { action: checked ? checked.value : "", reason_code: sel ? sel.value : "", modified_points: raw };
    }
    function onClick(ev) {
      let b = ev.target;
      while (b && b !== items && !(b.tagName === "BUTTON" && b.getAttribute("data-do"))) b = b.parentNode;
      if (!b || b === items) return;
      const id = b.getAttribute("data-item");
      const fs = items.querySelector('fieldset[data-item="' + id + '"]');
      const out = doc.getElementById("cw-out-" + id);
      if (!fs || !out) return;
      if (b.getAttribute("data-do") === "clear") {
        fs.querySelectorAll('input[type="radio"]').forEach(function (r) { r.checked = false; });
        fs.querySelector("select").value = "";
        fs.querySelector('input[type="number"]').value = "";
        out.textContent = "";
        delete state.drafts[id];
        drawSummary();
        say("Choices for item " + id + " cleared.");
        return;
      }
      const res = checkDraft(data, id, readDraft(fs), settings);
      out.textContent = "";
      out.appendChild(renderDraftOutput(doc, res));
      if (res.ok) state.drafts[id] = res.record; else delete state.drafts[id];
      drawSummary();
      say(res.ok ? "Draft decision for item " + id + " checked: no problem found. Nothing was stored." : "Draft decision for item " + id + " has " + plural(res.problems.length, "problem", "problems") + ". Nothing was stored.");
    }
    items.addEventListener("click", onClick);

    function replay() {
      if (!asofInput || !policySel || !replayOut) return;
      replayOut.textContent = "";
      if (!asofInput.value || !policySel.value) { replayOut.appendChild(h(doc, "p", { class: "cw-meta", text: "Choose a date and a policy to replay the history up to that time. Neither is chosen for you." })); return; }
      if (!isDate(asofInput.value) || !has(POLICIES, policySel.value)) { replayOut.appendChild(h(doc, "p", { class: "cw-statusline", text: "The date or the policy is not valid. Nothing was replayed." })); return; }
      const r = replayAt(data, asofInput.value + "T00:00:00Z", policySel.value);
      replayOut.appendChild(renderReplay(doc, r));
      say("Replay shown: " + r.counted.length + " counted, " + r.pending.length + " pending as of " + r.as_of + ".");
    }
    if (asofInput) asofInput.addEventListener("change", replay);
    if (policySel) policySel.addEventListener("change", replay);
    replay();
    return { ok: true, errors: [], state: state, say: say, replay: replay, settings: settings };
  }

  function boot() {
    const doc = root.document;
    if (!doc || !doc.getElementById("cw-items")) return null;
    if (!EXAMPLE_DATA) {
      const box = doc.getElementById("cw-items");
      box.textContent = "";
      box.appendChild(h(doc, "p", { class: "cw-statusline", role: "alert", text: "This page could not start: its example data are missing. Nothing is shown." }));
      return null;
    }
    return initPage(doc, EXAMPLE_DATA, {});
  }
  if (typeof document !== "undefined" && root.document === document && !root.GenoarchCurationViewNoBoot) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
  }

  return {
    HUMAN_ACTIONS: HUMAN_ACTIONS, ITEM_KINDS: ITEM_KINDS, POLICIES: POLICIES, ALLOWED_ACTIONS: ALLOWED_ACTIONS, REVIEW_POLICY: REVIEW_POLICY, RAISE_RULES: RAISE_RULES, RAISE_RULE: RAISE_RULE,
    DEFAULT_SETTINGS: DEFAULT_SETTINGS, RUO_NOTICE: RUO_NOTICE, QA_CAVEAT: QA_CAVEAT, PENDING_MESSAGE: PENDING_MESSAGE, EXAMPLE_DATA: EXAMPLE_DATA, validateData: validateData,
    foldState: foldState, replayAt: replayAt, itemStates: itemStates, pendingCount: pendingCount, stateCounts: stateCounts, dedupeGroups: dedupeGroups, cohortOverlaps: cohortOverlaps, citeOf: citeOf, allowedActions: allowedActions,
    itemHistory: itemHistory, checkDraft: checkDraft, renderRefusal: renderRefusal, renderItem: renderItem, renderSummary: renderSummary, renderReplay: renderReplay, renderHistory: renderHistory,
    renderDraftOutput: renderDraftOutput, initPage: initPage
  };
});
