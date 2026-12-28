"""Property tests (hypothesis, at most 50 examples, fixed derivation)."""

from __future__ import annotations

from datetime import date

from genoarch_pedigree.kinship import kinship_class
from genoarch_routing_ext import CohortPolicy, best_match_average, import_table, related_pairs, wording_hash
from hypothesis import given
from hypothesis import strategies as st

from ._helpers import ontology

ONTO = ontology()
TERMS = sorted(ONTO["ic"])
profiles = st.lists(st.sampled_from(TERMS), min_size=1, max_size=5, unique=True)


@given(profiles, profiles)
def test_the_similarity_is_symmetric_and_bounded(a, b):
    ab = best_match_average(a, b, ONTO["ic"], ONTO["ancestors"])
    ba = best_match_average(b, a, ONTO["ic"], ONTO["ancestors"])
    assert abs(ab - ba) < 1e-12 and 0.0 <= ab <= max(ONTO["ic"].values())


@given(st.text(min_size=1, max_size=60), st.text(min_size=1, max_size=60))
def test_the_wording_hash_repeats_and_separates(a, b):
    assert wording_hash(a) == wording_hash(a)
    assert (wording_hash(a) == wording_hash(b)) == (a == b)


@given(
    st.lists(
        st.tuples(st.integers(1, 9999), st.floats(min_value=1e-12, max_value=1.0, allow_nan=False), st.integers(0, 99)),
        min_size=1,
        max_size=8,
        unique_by=lambda t: t[0],
    )
)
def test_well_formed_rows_are_all_read_and_p_stays_in_the_unit_interval(rows):
    text = "gene\tp_value\tn_families\n" + "".join("SYNTHG" + str(g) + "\t" + format(p, ".6g") + "\t" + str(n) + "\n" for g, p, n in rows)
    imported = import_table("ramedies", text)
    assert imported["rejected"] == [] and len(imported["rows"]) == len(rows) and all(0 < r["p"] <= 1 for r in imported["rows"])


@given(st.floats(min_value=0.0, max_value=0.6, allow_nan=False))
def test_a_pair_is_flagged_exactly_when_its_degree_class_is_in_the_setting(value):
    policy = CohortPolicy()
    flagged = related_pairs([{"a": "cr_1", "b": "cr_2", "kinship": value}], ["cr_1", "cr_2"], policy)
    assert bool(flagged) == (kinship_class(value) in policy.related_classes)


@given(st.dates(min_value=date(2026, 1, 1), max_value=date(2030, 1, 1)))
def test_an_expired_attestation_is_never_live(day):
    from datetime import datetime, timezone

    from genoarch_routing_ext import AttestationStore, HumanSession

    store = AttestationStore()
    result = store.write(
        HumanSession("interactive_human", "usr_synth00001", "investigator"),
        scope="repository_deposit",
        consent_basis="explicit_consent",
        jurisdiction="US",
        ethics_ref="SYN-1",
        attested_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        expires_at=date(2027, 1, 1),
        wording_text="synthetic wording",
    )
    assert store.is_live(result["attestation_id"], scope="repository_deposit", on=day) == (day <= date(2027, 1, 1))


@given(st.text(max_size=40), st.integers(min_value=1, max_value=16))
def test_generated_ids_hold_no_digit_and_pass_the_identifier_guard(text, length):
    from genoarch_routing_ext.common_ext import opaque_id
    from genoarch_schema import identifier_shape

    ident = opaque_id("id_", {"t": text}, length)
    assert ident == opaque_id("id_", {"t": text}, length) and not any(c.isdigit() for c in ident) and identifier_shape(ident) is None
