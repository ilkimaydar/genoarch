"""Evidence is additive: no source result, however it is changed, moves a state (S18 rules R1 and R2; check B1 of the reference script).

The sweep holds four mechanism sets that do not make S09 abstain and 303 fact patterns (the three fixed ones and 300 from a seeded generator): 1,212 cases.
Each case compares the six states of the note with an independent re-derivation from S09's table, with the evidence removed and with adversarial evidence.
"""

from __future__ import annotations

import copy
import itertools
import random

from genoarch_feasibility import PrecedentFixture, RegulatoryTable, ReplayPrecedentSource, Target, build_note, dump, parse_request
from genoarch_feasibility.vocab import MODALITY_ROWS

from . import builders as B
from .test_engine_states import expected_states

FACT_KEYS = sorted({key for keys in B.S09.CONDITIONS.values() for key in keys})
MECHANISM_SETS = [{"LoF"}, {"GoF"}, {"DN"}, {"GoF", "DN"}]
ADVERSARIAL = {
    "pubmed": {
        "status": "ok",
        "records": [
            B.pm(n, "2020-01-01", f"Antisense splice-switching oligonucleotide and AAV gene replacement report {n}", ["Case Reports"], ["gene", "disease"])
            for n in range(1, 13)
        ],
    },
    "registry": {
        "status": "ok",
        "records": [
            B.nct(n, "2021-01-01", "interventional", 1, "Individualized antisense splice-switching, read-through and AAV gene replacement")
            for n in range(1, 9)
        ],
    },
}  # fmt: skip


def fact_patterns():
    patterns = [{key: True for key in FACT_KEYS}, {key: False for key in FACT_KEYS}, {}]
    rng = random.Random(18)
    for _ in range(300):
        patterns.append({key: rng.choice([True, False, None]) for key in FACT_KEYS if rng.random() < 0.8})
    return patterns


def states_of(note):
    return {row.modality: (row.s09_state, row.unmet) for row in note.rows}


def test_the_sweep_has_1212_cases_and_every_state_equals_the_rederivation_with_and_without_evidence():
    bundle = B.make_example()
    request = parse_request(bundle["request"])
    table = RegulatoryTable.model_validate(bundle["regulatory_table"])
    adversarial = PrecedentFixture.model_validate(ADVERSARIAL)
    cases = 0
    for mechanism, facts in itertools.product(MECHANISM_SETS, fact_patterns()):
        raw = B.target("T9", "SYN_G9", B.make_s09(B.RUN_ID, mechanism, facts), facts=B.gene_facts(1800, 12, 20000))
        target = Target.model_validate(raw)
        expected = expected_states(mechanism, facts)
        with_evidence = build_note(request, target, precedent_source=ReplayPrecedentSource({"T9": adversarial}), regulatory_table=table)
        without = build_note(request, target, precedent_source=None, regulatory_table=None)
        assert states_of(with_evidence) == states_of(without) == {row: (state, unmet) for row, (state, unmet) in expected.items()}, (mechanism, facts)
        assert [row.modality for row in with_evidence.rows] == list(MODALITY_ROWS)
        shown = {row.modality for row in with_evidence.rows if row.evidence is not None}
        assert shown == {row for row, (state, _) in expected.items() if state in ("supported", "conditional")}
        assert not [row for row in with_evidence.rows if row.relation_to_s09 is not None and row.s09_state in ("supported", "conditional")]
        cases += 1
    assert cases == 1212


def test_changing_the_evidence_changes_counts_and_never_a_state():
    bundle = B.make_example()
    request = parse_request(bundle["request"])
    raw = B.target("T9", "SYN_G9", B.make_s09(B.RUN_ID, {"LoF"}, {"heterozygous": True}), facts=B.gene_facts(1800, 12, 20000))
    target = Target.model_validate(raw)
    quiet = PrecedentFixture.model_validate({"pubmed": {"status": "ok", "records": []}, "registry": {"status": "ok", "records": []}})
    loud = PrecedentFixture.model_validate(ADVERSARIAL)
    a = build_note(request, target, precedent_source=ReplayPrecedentSource({"T9": quiet}))
    b = build_note(request, target, precedent_source=ReplayPrecedentSource({"T9": loud}))
    assert states_of(a) == states_of(b)
    assert dump(a)["rows"] != dump(b)["rows"], "the evidence itself must differ (otherwise the test proves nothing)"


def test_the_same_input_gives_the_same_note_twice():
    bundle = B.make_example()
    request = parse_request(bundle["request"])
    target = request.targets[0]
    source = ReplayPrecedentSource({"T1": PrecedentFixture.model_validate(copy.deepcopy(bundle["precedent_fixtures"]["T1"]))})
    first = dump(build_note(request, target, precedent_source=source))
    second = dump(build_note(request, target, precedent_source=source))
    assert first == second
