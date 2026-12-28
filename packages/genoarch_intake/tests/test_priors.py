"""Prior-variant flag grounds and the re-interpretation order (S19 backlog task 5, first half). All cases are SYNTHETIC."""
import itertools
import typing
from pathlib import Path
from types import SimpleNamespace

import pytest
from genoarch_intake import priors
from genoarch_intake.engine import triage
from genoarch_intake.priors import (
    CLASS_ORDER,
    FLAG_WHY,
    PRIORITY_ORDER,
    PRIORITY_WHY,
    ReinterpretationRow,
    flag_grounds_cover_table,
    plan_prior_variants,
)
from genoarch_intake.table import default_table
from genoarch_schema.intake import PriorVariant, PriorVariantRow
from pydantic import ValidationError

from ._cases import blob, build, c_variant, triaged, variant, variant_ops

FLAGS = ("REPORTED_AT_OR_BEFORE_ACMG_2015", "SINGLE_HET_IN_RECESSIVE_GENE", "LAB_PHENOTYPE_MISFIT")


def row(variant_id="V01", reported_class="UNCERTAIN_SIGNIFICANCE", flags=(), priority="MEDIUM", test_id="T01", gene="GENEA"):
    return PriorVariantRow(variant_id=variant_id, test_id=test_id, gene=gene, reported_class=reported_class, flags=list(flags), priority=priority)


def ranked(rows):
    return [r.variant_id for r in plan_prior_variants(rows)]


# ---- the grounds ------------------------------------------------------------------------------------------------------------------
def test_there_is_a_ground_for_every_flag_of_the_rule_table_and_for_no_other():
    assert set(FLAG_WHY) == {flag.flag for flag in default_table().prior_variants.flags} == set(FLAGS)
    assert flag_grounds_cover_table() is True


def test_flag_grounds_follow_the_flags_of_a_table_that_has_more_or_fewer():
    more = SimpleNamespace(prior_variants=SimpleNamespace(flags=[SimpleNamespace(flag=name) for name in (*FLAGS, "A_NEW_FLAG")]))
    fewer = SimpleNamespace(prior_variants=SimpleNamespace(flags=[SimpleNamespace(flag=name) for name in FLAGS[:2]]))
    assert flag_grounds_cover_table(more) is False
    assert flag_grounds_cover_table(fewer) is False
    assert flag_grounds_cover_table(SimpleNamespace(prior_variants=SimpleNamespace(flags=[SimpleNamespace(flag=name) for name in FLAGS]))) is True


@pytest.mark.parametrize("flag", FLAGS)
def test_each_ground_is_a_sentence_with_a_source_tag_and_no_contact_or_link(flag):
    text = FLAG_WHY[flag]
    assert text.endswith(".") and 40 < len(text) < 220
    assert "[" in text and text.endswith("].")
    assert "@" not in text and "http" not in text.lower() and "www." not in text.lower()


def test_each_ground_names_a_different_source():
    tags = [text[text.index("["):] for text in FLAG_WHY.values()]
    assert len(set(tags)) == len(tags)


def test_priority_grounds_cover_the_three_priorities():
    assert set(PRIORITY_WHY) == set(PRIORITY_ORDER) == {"HIGH", "MEDIUM", "LOW"}
    assert PRIORITY_ORDER == ("HIGH", "MEDIUM", "LOW")


def test_class_order_is_exactly_the_reported_classes_of_the_intake_schema():
    schema_classes = set(typing.get_args(PriorVariant.model_fields["reported_class"].annotation))
    assert set(CLASS_ORDER) == schema_classes
    assert len(CLASS_ORDER) == len(set(CLASS_ORDER)) == 6


def test_uncertain_and_likely_pathogenic_come_before_benign_in_the_class_order():
    index = CLASS_ORDER.index
    assert index("UNCERTAIN_SIGNIFICANCE") < index("LIKELY_PATHOGENIC") < index("PATHOGENIC") < index("NOT_PROVIDED") < index("LIKELY_BENIGN") < index("BENIGN")


# ---- the order --------------------------------------------------------------------------------------------------------------------
def test_no_reported_variants_gives_an_empty_plan():
    assert plan_prior_variants([]) == []


def test_ranks_are_one_to_n_in_output_order():
    plan = plan_prior_variants([row("V03"), row("V01"), row("V02")])
    assert [r.rank for r in plan] == [1, 2, 3]
    assert [r.variant_id for r in plan] == ["V01", "V02", "V03"]


def test_priority_comes_first():
    rows = [row("V01", priority="LOW"), row("V02", priority="MEDIUM"), row("V03", priority="HIGH")]
    assert ranked(rows) == ["V03", "V02", "V01"]


def test_more_flags_come_before_fewer_within_a_priority():
    rows = [row("V01", flags=FLAGS[:1], priority="HIGH"), row("V02", flags=FLAGS, priority="HIGH"), row("V03", flags=FLAGS[:2], priority="HIGH")]
    assert ranked(rows) == ["V02", "V03", "V01"]


def test_class_breaks_a_tie_in_priority_and_flag_count():
    rows = [row("V01", reported_class="BENIGN"), row("V02", reported_class="PATHOGENIC"), row("V03", reported_class="UNCERTAIN_SIGNIFICANCE")]
    assert ranked(rows) == ["V03", "V02", "V01"]


def test_variant_id_breaks_the_last_tie():
    assert ranked([row("V09"), row("V02"), row("V05")]) == ["V02", "V05", "V09"]


def test_priority_beats_the_flag_count():
    rows = [row("V01", flags=FLAGS, priority="MEDIUM"), row("V02", flags=(), priority="HIGH")]
    assert ranked(rows) == ["V02", "V01"]


def test_the_plan_does_not_depend_on_the_input_order():
    rows = [
        row("V01", priority="LOW", reported_class="BENIGN"), row("V02", flags=FLAGS[:2], priority="HIGH"), row("V03", flags=FLAGS[:1], priority="HIGH"),
        row("V04", reported_class="LIKELY_BENIGN"),
    ]
    expected = blob(plan_prior_variants(rows))
    for permutation in itertools.permutations(rows):
        assert blob(plan_prior_variants(list(permutation))) == expected


def test_the_plan_is_the_same_bytes_every_time():
    rows = [row("V02", flags=FLAGS, priority="HIGH"), row("V01")]
    assert blob(plan_prior_variants(rows)) == blob(plan_prior_variants(list(rows)))


def test_the_input_rows_are_not_changed():
    rows = [row("V02", flags=FLAGS[:1], priority="HIGH"), row("V01")]
    before = blob(rows)
    plan_prior_variants(rows)
    assert blob(rows) == before
    assert [r.variant_id for r in rows] == ["V02", "V01"]


# ---- what each row carries --------------------------------------------------------------------------------------------------------
def test_a_row_keeps_the_fields_of_the_triage_row():
    source = row("V04", reported_class="LIKELY_PATHOGENIC", flags=FLAGS[1:], priority="HIGH", test_id="T02", gene="GENEB")
    (out,) = plan_prior_variants([source])
    kept = (out.variant_id, out.test_id, out.gene, out.reported_class, out.priority, out.flags)
    assert kept == ("V04", "T02", "GENEB", "LIKELY_PATHOGENIC", "HIGH", list(FLAGS[1:]))


def test_why_lists_the_ground_of_each_flag_in_flag_order_and_then_the_priority():
    (out,) = plan_prior_variants([row(flags=FLAGS, priority="HIGH")])
    assert out.why == [FLAG_WHY[f] for f in FLAGS] + [PRIORITY_WHY["HIGH"]]


@pytest.mark.parametrize("priority", ["HIGH", "MEDIUM", "LOW"])
def test_a_row_without_flags_has_only_the_priority_ground(priority):
    (out,) = plan_prior_variants([row(priority=priority)])
    assert out.flags == [] and out.why == [PRIORITY_WHY[priority]]


def test_a_gene_less_row_is_kept_with_no_gene():
    (out,) = plan_prior_variants([row(gene=None)])
    assert out.gene is None


def test_the_priority_of_a_row_is_taken_from_the_triage_row_and_never_recomputed():
    # a row the table would call LOW stays LOW here: this module ranks, it does not classify
    (out,) = plan_prior_variants([row(reported_class="PATHOGENIC", flags=FLAGS, priority="LOW")])
    assert out.priority == "LOW"


def test_an_unknown_flag_has_no_ground_and_is_refused_at_the_row():
    with pytest.raises(ValidationError):
        row(flags=["NOT_A_FLAG"])


def test_a_reinterpretation_row_refuses_an_unknown_class_and_extra_fields():
    good = dict(rank=1, variant_id="V01", test_id="T01", gene=None, reported_class="BENIGN", priority="LOW", flags=[], why=["x"])
    assert ReinterpretationRow(**good).rank == 1
    with pytest.raises(ValidationError):
        ReinterpretationRow(**{**good, "reported_class": "SOMETHING"})
    with pytest.raises(ValidationError):
        ReinterpretationRow(**{**good, "extra": 1})


# ---- on real triage results -------------------------------------------------------------------------------------------------------
def test_the_three_triage_priorities_are_ordered_on_a_triaged_case():
    case, intake = build(
        *variant_ops(
            variant("V01", gene="GENEA", reported_class="BENIGN", reported_gene_moi="AD", lab_phenotype_fit="FIT"),
            variant("V02", gene="GENEB", reported_class="UNCERTAIN_SIGNIFICANCE", reported_gene_moi="AR", lab_phenotype_fit="MISFIT", zygosity="HET"),
            variant("V03", gene="GENEC", reported_class="LIKELY_PATHOGENIC", reported_gene_moi="AD", lab_phenotype_fit="FIT"),
        )
    )
    result = triage(case, intake)
    plan = plan_prior_variants(result.prior_variants)
    assert [r.variant_id for r in plan] == ["V02", "V03", "V01"]
    assert [r.priority for r in plan] == ["HIGH", "MEDIUM", "LOW"]
    assert "SINGLE_HET_IN_RECESSIVE_GENE" in plan[0].flags and "LAB_PHENOTYPE_MISFIT" in plan[0].flags


def test_a_case_with_no_reported_variants_has_an_empty_plan():
    _, _, result = triaged()
    assert plan_prior_variants(result.prior_variants) == []


def test_a_c_only_variant_is_planned_like_any_other():
    _, _, result = triaged(*variant_ops(c_variant("V01")))
    (out,) = plan_prior_variants(result.prior_variants)
    assert out.variant_id == "V01" and out.rank == 1


def test_the_module_reads_no_environment_and_makes_no_call_out():
    source = Path(priors.__file__).read_text(encoding="utf-8")
    for word in ("os.environ", "getenv", "socket", "urllib", "requests", "open("):
        assert word not in source
