/* Genoarch SI1 review refusals preview (IMP100, spec SI1 section 2 row SC15; task SI1-T12, partly).
 *
 * Research use only. The page is connected to nothing and records no review, no decision and no sign-off. It shows the register's lock-refused text (SI1-M144) with two
 * SYNTHETIC hash prefixes, the second-read refusal (SI1-M145) and the stale-note label (SI1-M147) word for word. There is no sign-off, lock, assign or second-read
 * control: a sign-off is a binding act that stops at a human, and the register and the spec hold no label for the buttons, so none was written (SI1-T12 is only partly
 * built). How the page looks and behaves in a browser is UNVERIFIED (no browser here).
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchSi1Review = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const Core = root.GenoarchSi1Core || (typeof require === "function" ? require("./si1_core.js") : null);

  function start() { return Core.boot("review", {}); }
  Core.autoBoot("review", {});

  return { start: start };
});
