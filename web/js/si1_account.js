/* Genoarch SI1 account and access refusals preview (IMP100, spec SI1 section 2 row SC19; task SI1-T13, partly).
 *
 * Research use only. The page is connected to nothing and holds no account, no credits, no key and no session. It shows ten access refusals of the register
 * (SI1-M112 to SI1-M121), the bring-your-own-key refusal (SI1-M137) and the terms-changed text (SI1-M139) word for word, with SYNTHETIC values that the renderer marks.
 * There is no balance, no key list, no sign-out and no delete control: the register holds no label for them (the insufficient-credits row SI1-M138 is held for an owner
 * decision), so none was written and SI1-T13 is only partly built. How the page looks and behaves in a browser is UNVERIFIED (no browser here).
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchSi1Account = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  const Core = root.GenoarchSi1Core || (typeof require === "function" ? require("./si1_core.js") : null);

  function start() { return Core.boot("account", {}); }
  Core.autoBoot("account", {});

  return { start: start };
});
