"""Property tests (hypothesis, derandomised by the conftest profile).

The diff reproduces the new version, hashes ignore input order, and the bound hash follows decisions.
"""

from genoarch_review import (
    Decision,
    SecondRead,
    Subject,
    VersionStore,
    apply_diff,
    bound_sha256,
    decisions_sha256,
    diff_versions,
    verify_diff,
)
from hypothesis import given
from hypothesis import strategies as st

from ._helpers import CASE, dossier, item

PREDICATES = [f"p{i}" for i in range(6)]
# a dossier is a choice, per predicate, of absent or one of three value variants
dossier_choice = st.lists(st.one_of(st.none(), st.integers(0, 2)), min_size=6, max_size=6)


def items_for(choice):
    return [item(PREDICATES[i], {"v": variant}) for i, variant in enumerate(choice) if variant is not None]


def versions(old_choice, new_choice):
    store = VersionStore()
    old = store.add(dossier(items_for(old_choice) or [item("anchor")], run_id="run_1"))
    new = store.add(dossier(items_for(new_choice) or [item("anchor")], run_id="run_2"), origin="reanalysis", parent_id=old.version_id)
    return old, new


@given(dossier_choice, dossier_choice)
def test_applying_a_diff_to_the_old_manifest_always_gives_the_new_manifest(old_choice, new_choice):
    old, new = versions(old_choice, new_choice)
    diff = diff_versions(old, new)
    assert verify_diff(diff) and apply_diff(old.manifest, diff) == new.manifest
    assert diff.unchanged + sum(1 for e in diff.entries if e.change in ("added", "changed")) == len(new.manifest)


@given(dossier_choice, st.randoms(use_true_random=False))
def test_the_content_hash_does_not_depend_on_the_order_of_the_items(choice, rng):
    items = items_for(choice) or [item("anchor")]
    shuffled = items[:]
    rng.shuffle(shuffled)
    store = VersionStore()
    assert store.add(dossier(items)).content_sha256 == VersionStore().add(dossier(shuffled)).content_sha256


@given(dossier_choice)
def test_a_diff_of_a_version_with_itself_is_empty(choice):
    old, _ = versions(choice, choice)
    same = diff_versions(old, old)
    assert same.entries == () and same.unchanged == len(old.manifest)


DECISIONS = st.sampled_from(["retain", "unresolved"])


def make_decision(gene, decision):
    return Decision(version_id=f"{CASE}.v1", subject=Subject(gene=gene), decision=decision, decided_by="acct_analyst")


@given(st.lists(DECISIONS, min_size=1, max_size=4), st.integers(0, 3))
def test_the_bound_hash_changes_whenever_a_decision_changes_and_ignores_the_second_read(values, which):
    genes = [f"SYNTHG{i}" for i in range(len(values))]
    base = [make_decision(g, v) for g, v in zip(genes, values)]
    index = which % len(base)
    flipped = list(base)
    flipped[index] = make_decision(genes[index], "unresolved" if values[index] == "retain" else "retain")
    content, policy = "a" * 64, "b" * 64
    assert bound_sha256(content, decisions_sha256(base), policy) != bound_sha256(content, decisions_sha256(flipped), policy)
    assert decisions_sha256(base) == decisions_sha256(list(reversed(base)))
    marked = [d.model_copy(update={"second_read": SecondRead(by="acct_reviewer", verdict="agree", at="2026-12-09T09:00:00Z")}) for d in base]
    assert decisions_sha256(marked) == decisions_sha256(base)


def test_the_property_pool_uses_one_case():
    assert CASE == "case_synth00001"
