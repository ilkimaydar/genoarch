/* Genoarch analysis worker (UX01 F31).
 *
 * Runs in a dedicated Web Worker that js/progress.js starts. The page sends the bytes of the HPO index and the calibration once ("init"). The worker
 * decodes the index, builds the engine (the work that used to hold the page for about a second) and sends back the small part of the index that the page
 * needs on its own thread for typing, pasting and links (see lightOf). Every later "analyze" message is answered with the value of Engine.analyze, which
 * is the same function, on the same inputs, that the page runs on its own thread when workers are not available. Nothing here changes a number.
 *
 * No network request, no storage, no clock, no random value of its own. The file is also loadable as a plain script under Node (module.exports) so that
 * the tests can drive createCore without a worker; inside a worker it starts itself when the environment has importScripts and no document.
 */
(function (root) {
  "use strict";
  const PROTOCOL = 1;

  // What the page keeps on its own thread: the term tables (identifiers, names, synonyms, how many diseases each term is annotated to, information
  // content), the alternate and non-phenotype identifiers, the disease identifiers and names (to restore a saved list), the index metadata and the counts.
  // The tables that make an analysis expensive (ancestors, annotations, postings, genes) stay in the worker. These are the keys of the "light" part of the
  // ready message; progress.js (lightEngine) turns them back into the index fields the page reads (alt becomes altMap, other becomes otherTerms, and the
  // two lookup maps are made from the identifier lists). tests/js/test_worker.py scans app.js and the helper functions of engine.js for the index fields
  // they read and fails if one is missing there.
  const LIGHT_FIELDS = ["meta", "nT", "nD", "termIds", "names", "synonyms", "cnt", "ic", "alt", "other", "diseaseIds", "diseaseNames"];

  function lightOf(engine) {
    const kb = engine.kb;
    return { meta: kb.meta, nT: kb.nT, nD: kb.nD, termIds: kb.termIds, names: kb.names, synonyms: kb.synonyms, cnt: kb.cnt, ic: kb.ic,
      alt: Array.from(kb.altMap), other: Array.from(kb.otherTerms), diseaseIds: kb.diseaseIds, diseaseNames: kb.diseaseNames };
  }

  // The message handler, free of the environment: `post` sends a message to the page. Messages from the page:
  //   { type: "init", bytes, calibration }                 once; replies { type: "stage", stage } twice, then { type: "ready", light, ... } or { type: "init-error", message }
  //   { type: "analyze", id, present, absent, opts }       replies { type: "result", id, result } or { type: "error", id, name, message }
  //   { type: "ping", id }                                 replies { type: "pong", id } (a test of whether the worker is free)
  function createCore(GE, post) {
    let engine = null, starting = false;
    const fail = (id, e) => post({ type: "error", id, name: String((e && e.constructor && e.constructor.name) || "Error"), message: String((e && e.message) || e) });
    async function init(msg) {
      if (starting || engine) { post({ type: "init-error", message: "The analysis worker was started twice." }); return; }
      starting = true;
      try {
        post({ type: "stage", stage: "decode" });
        const doc = await GE.decodeIndexBytes(msg.bytes);
        post({ type: "stage", stage: "build" });
        engine = new GE.Engine(doc, msg.calibration);
        post({ type: "ready", protocol: PROTOCOL, engine_version: GE.ENGINE_VERSION, light: lightOf(engine) });
      } catch (e) {
        starting = false;
        post({ type: "init-error", message: String((e && e.message) || e) });
      }
    }
    function analyze(msg) {
      if (!engine) { fail(msg.id, new Error("The analysis worker has no index yet.")); return; }
      let result;
      try { result = engine.analyze(msg.present, msg.absent, msg.opts); } catch (e) { fail(msg.id, e); return; }
      post({ type: "result", id: msg.id, result });
    }
    return {
      handle(msg) {
        if (!msg || typeof msg !== "object") return undefined;
        if (msg.type === "init") return init(msg);
        if (msg.type === "analyze") return analyze(msg);
        if (msg.type === "ping") post({ type: "pong", id: msg.id });
        return undefined;
      },
    };
  }

  const api = { PROTOCOL, LIGHT_FIELDS, lightOf, createCore };
  if (typeof module === "object" && module.exports) module.exports = api;

  // Inside a dedicated worker (importScripts exists, there is no document): load the engine next to this file and answer the page.
  if (typeof importScripts === "function" && typeof document === "undefined") {
    importScripts("engine.js");
    const core = createCore(root.GenoarchEngine, (m) => root.postMessage(m));
    root.onmessage = (e) => { core.handle(e.data); };
  }
})(typeof self !== "undefined" ? self : globalThis);
