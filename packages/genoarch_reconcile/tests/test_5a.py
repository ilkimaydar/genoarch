"""5a reverse phenotyping: statuses, frequencies, order, interval, abstention, and the walk of the output for forbidden verdict-like keys."""
import pytest
from _util import example, ontology, spec_output
from genoarch_phenotyping import ReplacedBy
from genoarch_reconcile import OntologyView, S5aInput, build_checklist, parse_frequency, shrunk_frequency
from genoarch_reconcile._base import dump
from genoarch_reconcile.models_sb5 import AnnRow
from pydantic import ValidationError


def run(**changes):
    inp = S5aInput(**{**example("5a.input.json"), **changes})
    return build_checklist(inp, ontology())


def by_id(out):
    return {i.hpo_id: i for i in out.checklist}


def row(term, evidence="PCS", frequency="", onset=None, source="OMIM", qualifier=""):
    return {"source_db": source, "hpo_id": term, "qualifier": qualifier, "evidence": evidence, "frequency": frequency, "onset": onset,
            "reference": "PMID:SYNTH"}


def test_spec_example_reproduces_with_only_the_added_count_field():
    got = dump(run())
    assert got.pop("n_terms_dropped") == 0
    assert got == spec_output("example_5a.output.json")


def test_every_status_of_the_spec_appears_in_the_example():
    got = {i.status for i in run().checklist}
    assert got == {"matched", "contradicted", "refinement", "not_yet_expected", "unexamined"}


def test_unexamined_is_never_called_absent_and_no_points_or_verdict_exist():
    out = dump(run())
    forbidden = {"absent", "points", "score", "verdict", "diagnosis", "probability"}

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                assert k not in forbidden
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str) and x in {"absent"}:
            raise AssertionError("a status or value says absent")

    walk(out)
    assert out["research_use_only"] is True


def test_record_term_below_the_annotated_term_matches():
    out = run(annotations=[row("HP:0000517")] * 1 + [row(t) for t in ("HP:0001166", "HP:0000098", "HP:0002650", "HP:0000767")],
              recorded=[{"hpo_id": "HP:0001083", "status": "present"}])
    assert by_id(out)["HP:0000517"].status == "matched"
    assert by_id(out)["HP:0000517"].by_record_term == "HP:0001083"


def test_excluded_ancestor_contradicts_and_excluded_descendant_does_not():
    base = [row(t) for t in ("HP:0001166", "HP:0000098", "HP:0000767", "HP:0001634")]
    out = run(annotations=base + [row("HP:0001083")], recorded=[{"hpo_id": "HP:0000517", "status": "excluded"}])
    assert by_id(out)["HP:0001083"].status == "contradicted"
    out = run(annotations=base + [row("HP:0000517")], recorded=[{"hpo_id": "HP:0001083", "status": "excluded"}])
    assert by_id(out)["HP:0000517"].status == "unexamined"


def test_present_and_excluded_on_one_path_is_a_record_conflict_left_out_of_the_interval():
    base = [row(t) for t in ("HP:0001166", "HP:0000098", "HP:0000767", "HP:0001634")]
    out = run(annotations=base + [row("HP:0000517")],
              recorded=[{"hpo_id": "HP:0001083", "status": "present"}, {"hpo_id": "HP:0000517", "status": "excluded"}])
    item = by_id(out)["HP:0000517"]
    assert item.status == "record_conflict"
    assert out.weights["matched"] + out.weights["contradicted"] + out.weights["unexamined"] == pytest.approx(sum(
        i.p_recorded for i in out.checklist if i.status in ("matched", "contradicted", "unexamined", "refinement")))


def test_more_general_present_term_is_only_a_refinement():
    item = by_id(run())["HP:0001083"]
    assert (item.status, item.by_record_term) == ("refinement", "HP:0000517")


@pytest.mark.parametrize(("age", "status"), [(6.0, "not_yet_expected"), (15.9, "not_yet_expected"), (16.0, "unexamined"), (40.0, "unexamined"),
                                              (None, "unexamined")])
def test_age_gate_defers_only_before_the_annotated_onset(age, status):
    assert by_id(run(age_years=age))["HP:0100775"].status == status


def test_sparse_annotation_abstains_at_four_and_answers_at_five():
    terms = ["HP:0001166", "HP:0000098", "HP:0000767", "HP:0001634", "HP:0002650"]
    out4 = run(annotations=[row(t) for t in terms[:4]])
    out5 = run(annotations=[row(t) for t in terms[:5]])
    assert out4.abstained and out4.code == "ANNOTATION_SPARSE" and out4.checklist == []
    assert not out5.abstained and len(out5.checklist) == 5
    assert out4.message == ("The annotation for SYNTH:0002 lists only 4 distinct features, fewer than the 5 needed for a checklist, so no list is shown. "
                            "Evidence that could help: features from a published case series for this disease, entered by you and labelled user-supplied.")
    assert [r["action"] for r in out4.resolves_with] == ["intake_item", "reanalysis_later"]


def test_not_rows_do_not_count_toward_the_sparse_threshold():
    terms = ["HP:0001166", "HP:0000098", "HP:0000767", "HP:0001634"]
    out = run(annotations=[row(t) for t in terms] + [row("HP:0002650", qualifier="NOT")])
    assert out.abstained and out.n_annotated_terms == 4


def test_iea_policy_and_hosted_copy_drop_rows_and_report_the_count():
    inp = S5aInput(**example("5a.input.json"))
    shown = build_checklist(inp, ontology())
    assert "IEA" in by_id(shown)["HP:0002616"].evidence_codes and shown.n_iea_rows_dropped == 0
    dropped = build_checklist(inp.model_copy(update={"iea_policy": "exclude"}), ontology())
    hosted = build_checklist(inp, ontology(), hosted_copy=True)
    assert dropped.n_iea_rows_dropped == hosted.n_iea_rows_dropped == 1
    assert "HP:0002616" not in by_id(dropped) and dump(dropped) == dump(hosted)


def test_frequency_parsing_and_shrinkage():
    assert parse_frequency("11/20")[:2] == ("fraction", 0.55)
    assert parse_frequency("30%")[:2] == ("percent", 0.3)
    assert parse_frequency("HP:0040283")[:2] == ("class", 0.17)
    assert parse_frequency("") is None and parse_frequency("often") is None and parse_frequency("3/0") is None
    mk = lambda f: AnnRow(source_db="OMIM", hpo_id="HP:0001083", evidence="PCS", frequency=f, reference="PMID:SYNTH")  # noqa: E731
    assert shrunk_frequency([mk("11/20")]) == (pytest.approx(12 / 22), "ratio_laplace", 20)
    assert shrunk_frequency([mk("11/20"), mk("3/9")])[0] == pytest.approx(15 / 31)
    assert shrunk_frequency([mk("")]) == (0.5, "unknown_half", None)
    assert shrunk_frequency([mk("1/1")])[0] == pytest.approx(2 / 3)
    assert shrunk_frequency([mk("11/20"), mk("HP:0040282")])[1] == "max_mixed"


def test_order_is_by_shrunk_frequency_inside_the_unexamined_block():
    block = [i.p_recorded for i in run().checklist if i.status in ("unexamined", "refinement")]
    assert block == sorted(block, reverse=True) and len(block) == 4


def test_interval_matches_hand_calculation_and_is_never_thresholded():
    out = run()
    assert (out.consistency.lo, out.consistency.hi) == (0.3765, 0.8529)
    assert out.weights == {"matched": 1.395, "contradicted": 0.545, "unexamined": 1.765}
    assert "threshold" not in dump(out)


def test_recorded_but_unannotated_terms_cost_nothing_and_are_listed():
    out = run()
    assert out.recorded_not_annotated == ["HP:0001250"]
    without = run(recorded=[t for t in example("5a.input.json")["recorded"] if t["hpo_id"] != "HP:0001250"])
    assert dump(without)["checklist"] == dump(out)["checklist"]


def test_terms_that_cannot_be_placed_are_dropped_and_counted_and_obsolete_ids_follow_replacement():
    ont = OntologyView.from_slice(example("hpo_slice_v2026-09-01.json"), ReplacedBy({"HP:0099999": "HP:0001166"}))
    rec = example("5a.input.json")["recorded"] + [{"hpo_id": "HP:0088888", "status": "present"}, {"hpo_id": "HP:0099999", "status": "present"}]
    out = build_checklist(S5aInput(**{**example("5a.input.json"), "recorded": rec}), ont)
    assert out.n_terms_dropped == 1
    assert by_id(out)["HP:0001166"].status == "matched"


def test_rerun_is_identical_and_the_inputs_are_closed():
    assert dump(run()) == dump(run())
    with pytest.raises(ValidationError):
        S5aInput(**{**example("5a.input.json"), "extra_field": 1})
    with pytest.raises(ValidationError):
        S5aInput(**{**example("5a.input.json"), "recorded": [{"hpo_id": "HP:0001250", "status": "absent"}]})
