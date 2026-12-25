"""Fixed wording, the stand-in lint, rendering and the golden files (tasks B12 T5, B13)."""

import pytest
from conftest import EXAMPLES_DIR
from genoarch_landscape import cli, dated, evaluation, render, templates
from genoarch_landscape.dated import UndatedKnowledgeError
from genoarch_landscape.engine import run_landscape, run_population
from genoarch_landscape.sources import ReplaySources


def runs(landscape_input, population_input, fixture_data):
    src = ReplaySources(fixture_data)
    return run_landscape(landscape_input, src), run_population(population_input, src)


# ----- templates -------------------------------------------------------------------------------------------------------------------------------


def test_spec_templates_are_the_spec_texts_word_for_word(spec):
    land, pop = spec["landscape"]["outputs"], spec["population"]["outputs"]
    assert templates.which_template(
        land[2]["abstentions"][0]["detail"]
        if False
        else land[2]["unmet_need_statement"]
        if land[2].get("unmet_need_statement")
        else land[1]["unmet_need_statement"]
    ) in ("no_therapy", "ambiguous_mapping")
    assert templates.which_template(land[1]["unmet_need_statement"]) == "no_therapy"
    assert templates.which_template(land[0]["unmet_need_statement"]) == "therapy"
    assert templates.which_template(pop[0]["message"]) == "frame"
    assert templates.which_template(pop[1]["message"]) == "frame"
    assert templates.which_template("Anything else entirely.") is None


def test_every_user_facing_string_in_the_spec_example_has_a_template_and_the_ruo_ending(spec):
    for raw in spec["landscape"]["outputs"] + spec["population"]["outputs"]:
        for text in (raw.get("unmet_need_statement"), raw.get("message")):
            if text:
                assert templates.which_template(text) is not None, text[:60]
                assert templates.ruo_present(text)


def test_fill_refuses_missing_and_extra_fields():
    with pytest.raises(KeyError):
        templates.fill("no_therapy", label="x")
    with pytest.raises(KeyError):
        templates.fill("frame_not_assessable", extra="x")
    assert templates.ruo_present(templates.fill("frame_not_assessable"))


def test_own_wording_is_listed_for_the_a9_review():
    assert templates.OWN_TEXTS == frozenset(templates.TEMPLATES) - templates.SPEC_TEXTS
    assert {
        "out_of_domain",
        "mapping_not_exact",
        "orphadata_statement",
        "ctgov_statement",
        "stratum_limit",
        "counts_limit",
        "floor",
        "off_sequence",
        "node1_failed",
    } <= templates.OWN_TEXTS


def test_lint_catches_constructed_positives_and_passes_negated_forms():
    positives = {
        "diagnosis_word": "This confirms the diagnosis.",
        "recommend_word": "We recommend this product.",
        "directive": "The family should take it.",
        "dosing": "Give 5 mg daily.",
        "efficacy": "The product is effective.",
        "eligibility": "The person is eligible.",
        "second_person": "Your child may qualify.",
        "superlative": "It is the best option.",
    }
    for rule, text in positives.items():
        assert rule in templates.lint(text), rule
    assert templates.lint("This is not a diagnosis.") == []
    assert templates.lint("Research use only; not a treatment recommendation.") == []
    assert templates.lint("This does not show that none exist.") == []


def test_lint_negation_window_is_three_words_and_both_sides_are_tested():
    assert templates.lint("No claim of efficacy here.") == []  # a negator within three words in front
    assert templates.lint("There is a claim of efficacy here.") == ["efficacy"]
    assert templates.lint("Nothing in this long sentence before the word effective") == ["efficacy"]  # the negator is more than three words away


def test_every_template_is_clean_under_the_stand_in_lint():
    for name, text in templates.TEMPLATES.items():
        assert templates.lint(text) == [], name


def test_dossier_wording_guard_agrees_except_for_the_spec_mandated_therapy_sentence():
    wording = pytest.importorskip("genoarch_dossier.wording")
    flagged = {}
    for name, text in templates.TEMPLATES.items():
        found = wording.find_violations(text)
        if found:
            flagged[name] = sorted({rule.id for rule, _ in found})
    # measured, not assumed: the one sentence the spec fixes word for word ("naming a therapy") trips the dossier guard's treatment-word rule.
    # The integration step must register the S21 sentences as exact texts (PATCH_NOTES.md); this package does not change the spec sentence.
    assert flagged == {"therapy": ["treatment_word"]}


# ----- rendering -------------------------------------------------------------------------------------------------------------------------------


def test_every_rendered_number_carries_source_version_and_dates(landscape_input, population_input, fixture_data):
    land, pop = runs(landscape_input, population_input, fixture_data)
    sec = render.section(land, pop)
    assert sec["banners"] == ["US designations only"]
    text = render.render_markdown(land, pop)
    assert text.startswith("> **RESEARCH USE ONLY**")
    for line in (
        ln for ln in text.splitlines() if ln.startswith("| ") and "---" not in ln and not ln.startswith("| Item") and not ln.startswith("| Therapy record")
    ):
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert len(cells) == 6 and all(cells), line
    assert "Knowledge as of: 2026-12-23." in text
    assert "REPORTED" in text


def test_render_escapes_markdown_in_labels(landscape_input, population_input, fixture_data):
    land, _ = runs(landscape_input, population_input, fixture_data)
    text = render.render_markdown(land, None)
    assert "SYNTH:DIS\\_A" in text and "SYNTH:DIS_A" not in text.replace("SYNTH:DIS\\_A", "")


def test_render_refuses_an_undated_number(landscape_input, population_input, fixture_data):
    land, _ = runs(landscape_input, population_input, fixture_data)
    out = land.outputs[1]
    broken = out.model_copy(update={"resources": [r for r in out.resources if r.name != "pubmed_eutils"]})
    with pytest.raises(UndatedKnowledgeError):
        render.render_markdown(type(land)((broken,), banners=land.banners), None)


def test_render_of_a_skipped_node_is_a_short_banner_not_a_blank(fixture_data):
    text = render.render_markdown(run_landscape(None, ReplaySources(fixture_data)), None)
    assert "Status: NOT_RUN." in text and text.rstrip().endswith("Research use only; not a treatment recommendation.")


def test_t5_wording_privacy_and_determinism_over_the_example(landscape_input, population_input, fixture_data):
    land, pop = runs(landscape_input, population_input, fixture_data)
    outputs = list(land.outputs) + list(pop.outputs)
    assert evaluation.t5_wording(outputs) == []
    assert evaluation.t5_privacy(outputs, ["SYNTH-CASE-0001", "SYNTH-VAR-1"]) == []
    assert evaluation.t5_determinism(lambda: run_landscape(landscape_input, ReplaySources(fixture_data)).outputs)


def test_t5_wording_detects_an_untemplated_string(landscape_input, population_input, fixture_data):
    land, _ = runs(landscape_input, population_input, fixture_data)
    out = land.outputs[1]
    bad = out.model_copy(update={"unmet_need_statement": "You should take the drug."})
    assert evaluation.t5_wording([bad]) != []


def test_t4_t3_rule_checks():
    steady = evaluation.t4_frame_stability({"a": 3, "b": 4}, {"a": 3, "b": 5})
    assert steady["pass"] is True and steady["share_changed"] == 0.5 and steady["fell"] == []
    fell = evaluation.t4_frame_stability({"a": 3}, {"a": 2})
    assert fell["pass"] is False and fell["fell"] == ["a"]
    assert evaluation.t4_frame_stability({}, {})["share_changed"] is None
    assert evaluation.t3_monotone({"K1": 0.1, "K2": 0.3, "K3": 0.6}) is True
    assert evaluation.t3_monotone({"K1": 0.4, "K2": 0.3, "K3": 0.6}) is False


# ----- goldens ---------------------------------------------------------------------------------------------------------------------------------


@pytest.fixture()
def example_runs():
    return cli.run_files(EXAMPLES_DIR / "s21_input.synthetic.json", EXAMPLES_DIR / "s21_replay_fixture.synthetic.json")


def test_golden_summary_section_and_run_files_are_byte_stable(example_runs, capsys):
    land, pop = example_runs
    assert "\n".join(cli.summary_lines(land, pop)) + "\n" == (EXAMPLES_DIR / "golden" / "summary.golden.txt").read_text(encoding="utf-8")
    assert render.render_markdown(land, pop) + ("" if render.render_markdown(land, pop).endswith("\n") else "\n") == (
        EXAMPLES_DIR / "golden" / "section.golden.md"
    ).read_text(encoding="utf-8")
    assert (
        cli.main(["run", "--input", str(EXAMPLES_DIR / "s21_input.synthetic.json"), "--fixture", str(EXAMPLES_DIR / "s21_replay_fixture.synthetic.json")]) == 0
    )
    assert capsys.readouterr().out == (EXAMPLES_DIR / "golden" / "run.golden.json").read_text(encoding="utf-8")


def test_golden_files_hold_no_identifier_or_secret_shape():
    for path in sorted(EXAMPLES_DIR.rglob("*")):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert chr(64) not in text.replace("@type", "") or path.suffix == ".md", path.name
            for prefix in ("gh" + "p_", "sk" + "-", "AK" + "IA", "xox" + "b-", "-----" + "BEGIN"):
                assert prefix not in text, (path.name, prefix)
    assert dated.UndatedKnowledgeError is UndatedKnowledgeError
