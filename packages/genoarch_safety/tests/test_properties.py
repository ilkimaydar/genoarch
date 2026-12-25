"""Property tests (hypothesis, small and deterministic): wording lint, direction split, ordering and faults hold for generated inputs."""

from __future__ import annotations

import copy

from genoarch_connectors.wire import Response
from genoarch_safety import S14Input, lint, rules, safe_term, screen
from genoarch_safety.fixtures import worked_example_bodies
from hypothesis import given, settings
from hypothesis import strategies as st

from .helpers import one_subject_input, with_bodies

SMALL = settings(max_examples=10)
POSITIVE_PHRASES = ["this target is safe", "no risk was found", "recommended dose", "a safer option", "the incidence of rash", "stop taking it"]


@SMALL
@given(text=st.text(max_size=200))
def test_the_lint_never_raises_and_returns_known_rule_ids(text):
    assert set(lint(text)) <= set(rules.FORBIDDEN)


@SMALL
@given(
    phrase=st.sampled_from(POSITIVE_PHRASES),
    marks=st.lists(st.sampled_from(["\u200b", "\u200c", "\u2060", "\u00ad", "\ufeff"]), min_size=1, max_size=6),
    data=st.data(),
)
def test_inserting_invisible_characters_into_a_forbidden_phrase_does_not_hide_it(phrase, marks, data):
    base = lint(phrase)
    assert base
    chars = list(phrase)
    for mark in marks:
        chars.insert(data.draw(st.integers(min_value=0, max_value=len(chars))), mark)
    assert set(base) <= set(lint("".join(chars)))


@SMALL
@given(term=st.text(max_size=150))
def test_a_safe_term_is_always_clean_and_short(term):
    out = safe_term(term)
    assert lint(out) == [] and len(out) <= 100 and out == out.strip()


@SMALL
@given(direction=st.sampled_from(["increase", "decrease", "undetermined"]))
def test_the_direction_split_loses_no_flag_and_keeps_ids_stable(direction):
    inp = one_subject_input(0)
    data = inp.model_dump(mode="json", exclude_none=True)
    data["subjects"][0]["direction"] = direction
    changed = S14Input.model_validate(data)
    out = screen(changed, with_bodies(changed, {})).outputs[0]
    undetermined = copy.deepcopy(data)
    undetermined["subjects"][0].pop("direction")
    base_inp = S14Input.model_validate(undetermined)
    base = screen(base_inp, with_bodies(base_inp, {})).outputs[0]
    assert {f.id for f in out.flags} | {n.id for n in out.not_applicable_flags} == {f.id for f in base.flags}
    assert not {f.id for f in out.flags} & {n.id for n in out.not_applicable_flags}
    if direction == "undetermined":
        assert not out.not_applicable_flags


@SMALL
@given(
    rows=st.lists(
        st.tuples(
            st.sampled_from(["homozygous", "heterozygous"]),
            st.sampled_from(["mortality/aging", "cardiovascular system", "liver/biliary system", "nervous system"]),
            st.integers(1, 9),
            st.integers(1, 9),
        ),
        max_size=8,
    )
)
def test_flags_stay_in_level_then_id_order_whatever_the_rows(rows):
    inp = one_subject_input(0)
    block = [
        {"id": f"SYNTH:MGI_{i}", "phenotype": f"phenotype {i}", "mpClass": cls, "mpId": f"SYNTH:MP_{i}", "alleleZygosity": zyg, "models": m, "publications": p}
        for i, (zyg, cls, m, p) in enumerate(rows)
    ]
    body = copy.deepcopy(worked_example_bodies()[("GENE_C", "ot_target")][1])
    body["blocks"]["mousePhenotypes"] = block
    out = screen(inp, with_bodies(inp, {("GENE_C", "ot_target"): (200, body)})).outputs[0]
    keys = [(f.evidence_level, f.id) for f in out.flags]
    assert keys == sorted(keys) and len({f.id for f in out.flags}) == len(out.flags)
    assert sum(f.kind == "ko_phenotype" for f in out.flags) == sum(1 for r in rows if r[0] == "homozygous")


@SMALL
@given(status=st.integers(min_value=300, max_value=599), key=st.sampled_from(["ot_target", "clingen", "gwas", "finngen"]))
def test_any_error_status_makes_a_typed_gap_and_a_valid_output(status, key):
    from dataclasses import replace

    from genoarch_safety import S14Output
    from genoarch_safety.fixtures import fixture_for
    from genoarch_safety.sources import SOURCES

    from .helpers import reader_for

    inp = one_subject_input(0)
    fixtures = []
    for (name, source), (code, body) in sorted(worked_example_bodies().items()):
        if name != "GENE_C":
            continue
        fx = fixture_for(inp, name, source, code, body)
        fixtures.append(replace(fx, response=Response(status, (), b"")) if source == key else fx)
    out = screen(inp, reader_for(fixtures)).outputs[0]
    row = {c.source: c for c in out.coverage}[SOURCES[key].coverage_name]
    assert row.status in ("NOT_ASSESSED_ERROR", "NOT_ASSESSABLE") and row.reason
    assert S14Output.model_validate(out.to_dict()) == out
