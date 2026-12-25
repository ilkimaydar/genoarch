// The goldens tests/fixtures/ranking_before_imp10.json, ranking_before_imp10_real.json and page_ranking_before_imp13.json hold the sha256 and the length of
// the WHOLE text of an engine result (or of the exported file), made before settings.fitted_values existed. SCOPE02-008 added that one key beside
// settings.calibrated, so those texts are now 21 bytes longer for a reason that has nothing to do with a score or a rank.
//
// To keep the goldens proving that no number and no rank moved, the harnesses hash the text without that one added key: every other byte of the
// result is still compared with the golden, and a change anywhere else still fails the test. The key itself, its value and its equality with the old
// key are tested in tests/core/test_fitted_values_key.py, tests/js/test_export.py and tests/api/test_api.py. The goldens are not regenerated.

// The engine result as JSON text, without settings.fitted_values (and nothing else removed).
export function engineText(res) {
  return JSON.stringify(res, function (key, value) { return key === "fitted_values" && this === res.settings ? undefined : value; });
}

// The text of the exported file (JSON.stringify(doc, null, 1) as the page writes it), without settings.fitted_values. Text that is not that file is
// returned as it is, so that a changed export format still fails the byte comparison.
export function exportTextWithoutFittedValues(text) {
  let doc;
  try { doc = JSON.parse(text); } catch (e) { return text; }
  if (!doc || typeof doc !== "object" || !doc.settings || typeof doc.settings !== "object") return text;
  delete doc.settings.fitted_values;
  return JSON.stringify(doc, null, 1);
}
