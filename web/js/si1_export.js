/* Genoarch SI1 dossier refusals and release confirmation preview (IMP100, spec SI1 section 2 rows SC17 and SC18; task SI1-T10, partly).
 *
 * Research use only. The page is connected to nothing. It shows the twelve dossier refusals of the register (SI1-M067 to SI1-M078) word for word, each with SYNTHETIC
 * pointers and values that the renderer marks, and the release confirmation text (SI1-M146). There is no export, no dossier assembly and no confirm control here:
 * the label of a confirm button is in neither the register nor the spec, so none is written (SI1-T10 is only partly built). Every refusal says what was not done.
 * How the page looks and behaves in a browser is UNVERIFIED (no browser here).
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchSi1Export = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const Core = root.GenoarchSi1Core || (typeof require === "function" ? require("./si1_core.js") : null);

  function start() { return Core.boot("export", {}); }
  Core.autoBoot("export", {});

  return { start: start };
});
