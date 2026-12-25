"""Property tests (hypothesis, fixed derivation, no database): the question validator is a total function that accepts identifiers only, an accepted
question sends identifiers only, and any run of consent events keeps the version, audit and state invariants."""

from __future__ import annotations

import json
import re

import genoarch_gov as gov
from genoarch_entry import ConsentCase, ReplayStepClient, check_outbound, check_question, run_question, verify_rows
from genoarch_entry.ids import DISEASE_ID, GENE_ID
from genoarch_entry.question import QUESTION_KEYS, REFUSAL_CODES
from hypothesis import given, settings
from hypothesis import strategies as st

from ._helpers import NOW, NOW_GATES, actor, allowlist, event, scenario, valid_question

ALLOW = allowlist()
SCALARS = st.none() | st.booleans() | st.integers(-(10**6), 10**6) | st.floats(allow_nan=False, allow_infinity=False) | st.text(max_size=30)
JSON_VALUES = st.recursive(
    SCALARS, lambda children: st.lists(children, max_size=5) | st.dictionaries(st.text(max_size=12), children, max_size=5), max_leaves=12
)


@settings(max_examples=150)
@given(JSON_VALUES, st.sampled_from(["owner", "outside"]))
def test_the_validator_is_total_and_every_verdict_is_ok_or_a_fixed_refusal(raw, audience):
    verdict = check_question(raw, ALLOW, NOW_GATES, audience)
    assert verdict.ok != (verdict.code is not None)
    if verdict.ok:
        assert verdict.question is not None and verdict.text is None
    else:
        assert verdict.question is None and verdict.text and verdict.code in REFUSAL_CODES


@settings(max_examples=120)
@given(st.dictionaries(st.text(max_size=10), JSON_VALUES, max_size=4))
def test_a_valid_question_with_any_extra_key_is_refused_and_one_with_known_keys_only_is_never_misread(extra):
    raw = valid_question()
    raw.update(extra)
    verdict = check_question(raw, ALLOW, NOW_GATES, "owner")
    if any(k not in QUESTION_KEYS for k in extra):
        assert not verdict.ok and verdict.code in ("QS_FIELD_REFUSED", "QS_VARIANT_R1")
        if "variants" in extra:
            assert verdict.code == "QS_VARIANT_R1"
    if verdict.ok:
        assert set(verdict.question.model_dump()) <= set(QUESTION_KEYS)


@settings(max_examples=200)
@given(st.text(alphabet="HGNCMOD:ORPHA0123456789 \n-_", max_size=16))
def test_a_gene_is_accepted_exactly_when_it_is_one_hgnc_identifier_and_a_disease_exactly_when_it_is_one_mondo_or_orpha_identifier(text):
    gene = valid_question()
    gene["genes"] = [{"hgnc_id": text}]
    assert check_question(gene, ALLOW, NOW_GATES, "owner").ok == (GENE_ID.fullmatch(text) is not None)
    disease = valid_question()
    disease["diseases"] = [{"curie": text}]
    assert check_question(disease, ALLOW, NOW_GATES, "owner").ok == (DISEASE_ID.fullmatch(text) is not None)


@settings(max_examples=60)
@given(
    st.lists(st.integers(1, 999999), max_size=6, unique=True),
    st.lists(st.integers(1, 9999999), max_size=4, unique=True),
    st.sets(st.sampled_from(["LoF", "GoF", "DN"])),
)
def test_an_accepted_question_sends_identifiers_only_and_every_payload_passes_the_outbound_check(genes, diseases, mechanisms):
    raw = valid_question()
    raw.update(genes=[{"hgnc_id": "HGNC:%d" % g} for g in genes], diseases=[{"curie": "MONDO:%07d" % d} for d in diseases], mechanism_set=sorted(mechanisms))
    run = run_question(raw, ALLOW, NOW_GATES, "owner", ReplayStepClient(), attestation_made=True)
    if not genes and not diseases:
        assert run.dossier is None and run.check.code == "QS_EMPTY"
        return
    assert run.dossier is not None and len(run.dossier["envelopes"]) == 14
    ids = {"HGNC:%d" % g for g in genes} | {"MONDO:%07d" % d for d in diseases}
    for payload in run.egress:
        body = json.loads(payload)
        assert check_outbound(body) == [] and set(body["ids"]) <= ids and set(body) <= {"stage", "ids", "knowledge_asof", "mechanism_set"}
        assert not re.search(r"[@\s]", "".join(body["ids"]))


SC = scenario()
EVENT_KEYS = list(SC["events"])
ACTOR_KEYS = list(SC["actors"])


@settings(max_examples=40)
@given(st.lists(st.tuples(st.sampled_from(EVENT_KEYS), st.sampled_from(ACTOR_KEYS)), max_size=8))
def test_any_run_of_events_keeps_the_version_audit_and_state_invariants(steps):
    case = ConsentCase(SC["chain"], SC["artefacts"])
    for key, who in steps:
        before_version, before_rows = case.head.record_version, len(case.audit.rows)
        result = case.apply(event(key), actor(who), now=NOW)
        applied = result.ok and not result.replayed
        assert case.head.record_version == before_version + (1 if applied else 0)
        assert len(case.audit.rows) >= before_rows and verify_rows(case.audit.rows) == []
        assert all(a.state != "user_says_withdrawn" for a in case.artefacts)
        assert [v.record_version for v in case.versions] == list(range(1, case.head.record_version + 1))
        if not result.ok:
            assert result.code and result.text
    gov.GovernanceLog.from_records([gov.record_data(v) for v in case.versions])  # the stored chain still verifies end to end


@settings(max_examples=30)
@given(st.sampled_from(EVENT_KEYS))
def test_applying_the_same_event_twice_equals_applying_it_once(key):
    once, twice = ConsentCase(SC["chain"], SC["artefacts"]), ConsentCase(SC["chain"], SC["artefacts"])
    who = "system" if key == "expired" else "human_admin"
    once.apply(event(key), actor(who), now=NOW)
    twice.apply(event(key), actor(who), now=NOW)
    twice.apply(event(key), actor(who), now=NOW)
    assert once.head.record_version == twice.head.record_version and len(once.audit.rows) == len(twice.audit.rows) and once.notices == twice.notices
    assert [a.to_dict() for a in once.artefacts] == [a.to_dict() for a in twice.artefacts]
