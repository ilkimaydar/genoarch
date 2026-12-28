"""F04 (UX01): the four-sentence "How to read this" panel, the label of the gene value, and the Method page additions (gene calibration error, the note on the
missing gene reliability plot, the note on the table without a strict column).

Every figure the panel prints is read when a result is drawn, from the method card the page loaded (which scripts/build_static.py writes from the
evaluation summary); these tests tie that card to docs/evaluation/summary.json, tie the strict figures of the page to docs/EVALUATION.md, show that no figure is
typed into the page text, and show that a missing value is written as the string "unknown". The DOM tests use jsdom, not a real browser. SYNTHETIC figures are
used where the test invents values."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
SUMMARY = json.loads((ROOT / "docs" / "evaluation" / "summary.json").read_text())["test_results"]["blended/all"]
SENTENCE_END = re.compile(r"[.!?](?:\s|$)")  # a full stop followed by a space or the end; the decimal points of figures are not followed by one


@pytest.fixture(scope="module")
def check(node, tmp_path_factory):
    work = tmp_path_factory.mktemp("howto")
    cache: dict[str, dict] = {}

    def run(scenario: str, **spec) -> dict:
        key = scenario + json.dumps(spec, sort_keys=True)
        if key not in cache:
            spec_file = work / f"{len(cache)}_{scenario}.json"
            spec_file.write_text(json.dumps(spec))
            cmd = [node, str(ROOT / "tests" / "js" / "firstuse_check.mjs"), scenario, str(spec_file)]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
            assert proc.returncode == 0, proc.stderr[-3000:]
            cache[key] = json.loads(proc.stdout)
        return json.loads(json.dumps(cache[key]))
    return run


def strict_figures() -> dict[str, str]:
    """The strict-figure table of app.js (LPO), read from the source text."""
    app = (WEB / "js" / "app.js").read_text()
    body = re.search(r"const LPO = \{(.*?)\};", app, re.S).group(1)
    return dict(re.findall(r'(\w+):\s*"([^"]*)"', body))


def lead(value: str) -> str:
    return value.split(" ")[0]


# ------------------------------------------------------------------ where the figures come from
def test_the_method_card_the_page_reads_holds_the_figures_of_the_evaluation_summary():
    card = json.loads((WEB / "data" / "method_card.json").read_text())["evaluation"]
    cal = json.loads((WEB / "data" / "calibration.json").read_text())["evaluation"]
    for source in (card, cal):
        dc = source["default_config"]
        for key in ("n_cases", "disease_top1", "gene_top1", "ece_15", "gene_ece_15"):
            assert dc[key] == SUMMARY[key], key  # equal, not rounded: the page formats them, nothing re-types them
        assert dc["gene_ece_15"] is not None


def test_the_strict_figures_the_page_prints_are_the_documented_ones():
    evaluation = (ROOT / "docs" / "EVALUATION.md").read_text()
    figures = strict_figures()
    assert {"disease_top1", "gene_top1", "ece_15"} <= set(figures)
    for key, value in figures.items():
        assert value in evaluation, (key, value)  # every strict figure of the page appears in docs/EVALUATION.md
    assert "gene_ece_15" not in figures  # no strict gene calibration error exists in the repository, so the page shows none


def test_no_figure_of_the_evaluation_is_typed_into_the_page_text_of_this_change():
    """firstuse.js and the elements this change adds to index.html hold no evaluation figure. (The older Legal paragraph, which quotes the headline and strict
    figures side by side, is not part of this change and is not scanned.)"""
    html = (WEB / "index.html").read_text()
    added = re.search(r'<section class="howto".*?</section>', html, re.S).group(0)
    added += re.search(r'<p class="note" id="genes-note">.*?</p>', html, re.S).group(0)
    texts = {"js/firstuse.js": (WEB / "js" / "firstuse.js").read_text(), "index.html (added elements)": added}
    typed = [f"{SUMMARY[k]:.3f}" for k in ("disease_top1", "gene_top1", "ece_15", "gene_ece_15")] + ["6,726", "6726"]
    typed += [lead(v) for k, v in strict_figures().items() if k in ("disease_top1", "gene_top1", "ece_15")]
    for name, text in texts.items():
        for figure in typed:
            assert figure not in text, (name, figure)


# ------------------------------------------------------------------ the sentences
def test_the_panel_has_four_sentences_with_the_figures_of_the_summary_beside_the_strict_ones(dom):
    out = dom("how_to_read_flow")
    assert out["page_errors"] == []
    assert out["heading"] == "How to read this" and out["in_results"] is True and out["labelledby"] == "howto-title"
    items = [re.sub(r" \(Method\)\.$", ".", t) for t in out["items"]]
    assert len(items) == 4
    assert all(len(SENTENCE_END.findall(t)) == 1 and t.endswith(".") for t in items), items  # four items, one sentence each
    st = strict_figures()
    n = f"{SUMMARY['n_cases']:,}"
    assert items[0] == (f"A percentage is a model confidence, not a diagnosis: over {n} solved test cases its expected calibration error "
                        "(the average gap between a confidence and how often it was right) "
                        f"was {SUMMARY['ece_15']:.3f} for the top disease "
                        f"with the case’s own paper in the index and {lead(st['ece_15'])} for the top disease with that paper withheld; "
                        "for the top gene it was not measured in E0b.")  # FIX04 item 3: no gene figure is printed
    assert items[1] == (f"The top disease was right in {SUMMARY['disease_top1']:.3f} of those cases and the top gene in {SUMMARY['gene_top1']:.3f}, "
                        f"but in only {lead(st['disease_top1'])} and {lead(st['gene_top1'])} with the case’s own paper withheld, "
                        "so expect lower accuracy for a patient whose disease is not yet published and for undiagnosed patients, "
                        f"and read a displayed percentage for such a patient as too high (mean top-1 confidence {lead(st['mean_confidence'])} "
                        f"against a disease accuracy of {lead(st['disease_top1'])}).")
    assert out["links"] == ["#method"]


def test_the_gene_sentence_and_the_settings_come_from_the_result_on_the_screen(dom):
    out = dom("how_to_read_flow")
    share = out["no_gene_row"].split(" ")[0]
    assert re.fullmatch(r"\d+%|<0\.1%|\d+\.\d%", share) or share == "0%"
    third = out["items"][2]
    assert third.startswith("The gene value is a probability derived from disease posteriors, not a separate gene model:")
    assert re.search(r"so the \d+% of this result that sits on diseases with no linked gene goes to no gene\.$", third)
    t, beta = re.search(r"T ([\d.]+), absent weight ([\d.]+)", out["settings_row"]).groups()
    assert out["items"][3].endswith(f"(this result: T {t}, absent weight {beta}).")


def test_a_missing_value_is_written_as_unknown_and_never_as_a_stand_in(check):
    out = check("howto")
    full = out["full"]
    assert len(full) == 4 and all(len(SENTENCE_END.findall(t)) == 1 for t in full)
    assert "over 100 solved test cases" in full[0] and "0.123 for the top disease with the case’s own paper in the index" in full[0]
    assert "0.200" not in full[0] and "for the top gene it was not measured in E0b" in full[0]  # FIX04 item 3: the gene figure is never printed
    assert "and 0.101 for the top disease" in full[0]
    assert "right in 0.500 of those cases and the top gene in 0.600, but in only 0.251 and 0.302" in full[1]
    assert "the 40% of this result" in full[2] and full[3].endswith("(this result: T 0.500, absent weight 0.00).")
    assert "read a displayed percentage for such a patient as too high (mean top-1 confidence 0.333 against a disease accuracy of 0.251)" in full[1]  # UX03-05
    assert all("unknown" not in t for t in full)
    count = lambda sentences: sum(t.count("unknown") for t in sentences)  # noqa: E731
    assert count(out["empty"]) == 12 and count(out["nothing"]) == 12  # three + six + one + two figures, none of them replaced by a number
    assert out["empty"] == out["nothing"]
    assert out["no_eval"][0].count("unknown") == 2 and out["no_eval"][1].count("unknown") == 2  # the strict figures stay
    assert out["no_strict"][0].count("unknown") == 1 and out["no_strict"][1].count("unknown") == 4  # the evaluation figures stay
    assert out["no_result"][2].count("unknown") == 1 and out["no_result"][3].count("unknown") == 2
    # values that are not finite numbers (a string, NaN, null, Infinity, an empty string, "n/a") are unknown as well
    bad = " ".join(out["bad_values"])
    assert "unknown" in bad and not re.search(r"NaN|Infinity|null|undefined|n/a|\bx\b", bad)
    # the gene calibration error is no longer one of the figures of the first sentence
    assert out["bad_values"][0].count("unknown") == 3 and out["bad_values"][1].count("unknown") == 6
    assert out["n_from_evaluation"].startswith("A percentage is a model confidence, not a diagnosis: over 6,726 solved test case")


def test_a_page_whose_method_card_lacks_a_figure_says_unknown_in_that_place_only(dom):
    card = json.loads((WEB / "data" / "method_card.json").read_text())
    dc = card["evaluation"]["default_config"]
    del dc["gene_ece_15"]
    dc["disease_top1"] = None
    out = dom("how_to_read_flow", methodBody=card)
    assert out["page_errors"] == []
    first, second = out["items"][0], out["items"][1]
    assert f"{SUMMARY['ece_15']:.3f} for the top disease with the case’s own paper in the index" in first
    assert "for the top gene it was not measured in E0b" in first
    assert "unknown for the top gene" not in first
    assert second.startswith(f"The top disease was right in unknown of those cases and the top gene in {SUMMARY['gene_top1']:.3f}, but in only")


# ------------------------------------------------------------------ the label of the gene value
def test_the_gene_value_is_labelled_probability_derived_from_disease_posteriors(dom):
    out = dom("how_to_read_flow")
    label = "probability derived from disease posteriors"
    assert re.fullmatch(r"[A-Z0-9]+, (<0\.1%|\d+(\.\d)?%), " + label, out["top_gene_row"]), out["top_gene_row"]
    assert re.search(r"Top gene [A-Z0-9]+, (<0\.1%|\d+(\.\d)?%) " + label + r"\.", out["announce"]), out["announce"]
    assert out["genes_note"].startswith("Each gene value is a probability derived from disease posteriors:")
    assert out["genes_table_describedby"] == "genes-note"
    assert "model confidence" not in out["top_gene_row"]


# ------------------------------------------------------------------ the Method page
def test_the_method_page_shows_the_gene_calibration_error_next_to_the_disease_one(dom):
    out = dom("how_to_read_flow")
    rows = {r[0]: r for r in out["metric_rows"]}
    labels = [r[0] for r in out["metric_rows"]]
    assert "Disease expected calibration error, 15 bins" in rows and "Gene expected calibration error, 15 bins" in rows
    assert labels.index("Gene expected calibration error, 15 bins") == labels.index("Disease expected calibration error, 15 bins") + 1
    # FIX04 item 3: E0b has no gene calibration error, so no number is printed
    assert rows["Gene expected calibration error, 15 bins"][1:] == ["not measured in E0b", "not measured"]
    assert rows["Disease expected calibration error, 15 bins"][1].startswith(f"{SUMMARY['ece_15']:.3f} (")  # UX03-04: the first column carries its interval


def test_the_method_page_says_why_there_is_no_gene_reliability_plot(dom):
    out = dom("how_to_read_flow")
    assert out["figures"] and all("disease" in label for label in out["figures"]) and len(out["figures"]) == 1  # the one plot is the disease plot
    note = out["gene_reliability_note"]
    assert note.startswith("A reliability plot of the gene probability is not shown.")
    assert "no binned gene data" in note and "docs/evaluation/README.md" in note and note.endswith("so the plot is open work.")
    assert out["note_follows_figure"] is True
    results = json.loads((ROOT / "docs" / "evaluation" / "summary.json").read_text())["test_results"]
    for key, block in results.items():  # the committed records hold the disease bins only: no key of any configuration is a binned gene result
        assert [k for k in block if "gene" in k and ("reliab" in k or "bin" in k or "conf" in k)] == [], key
        assert "reliability_10" in block


def test_the_table_of_all_configurations_says_it_has_no_strict_column_and_gives_the_strict_default(dom):
    out = dom("how_to_read_flow")
    st = strict_figures()
    note = out["all_config_note"]
    assert note.startswith("Every figure in this table was measured with the case’s own paper in the index.")
    assert f"gives gene top-1 {lead(st['gene_top1'])} and disease top-1 {lead(st['disease_top1'])} (table above)" in note
    assert "are not shown on this page" in note and out["all_config_links"] == ["https://github.com/ilkimaydar/genoarch/blob/main/docs/MODEL_CARD.md"]
    assert out["note_follows_all_config_table"] is True
