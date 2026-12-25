"""Records, keys and hashes (backlog task 1): the key rule, closed vocabularies, refusals that never echo the input, frozen records."""

import pytest
from genoarch_review import (
    Decision,
    DossierVersion,
    ManifestEntry,
    Note,
    S15Item,
    SecondRead,
    Subject,
    bound_sha256,
    build_version,
    decisions_sha256,
    item_hash,
    item_key,
    statement_sha256,
)
from genoarch_review.hashing import join_hash, sha256_text
from genoarch_review.models import VOCAB_PAIRS
from pydantic import ValidationError

from ._helpers import CASE, G1, dossier, item


def test_item_key_is_the_sha256_of_the_pipe_joined_fields():
    key = item_key("S04", "SYNTHG1", "clinvar_assertion", "assertion", "src")
    assert key == sha256_text("S04|SYNTHG1|clinvar_assertion|assertion|src")
    assert len(key) == 64 and key == key.lower()


def test_item_key_ignores_value_label_and_pin_so_a_rerun_keeps_its_key():
    first, second = item("gate", {"score": 0.1}, label="one"), item("gate", {"score": 0.9}, label="two")
    assert first.key() == second.key()
    assert first.digest() != second.digest()


def test_a_pipe_in_a_key_field_is_refused_so_two_tuples_cannot_share_a_key():
    with pytest.raises(ValueError):
        item_key("S04", "A|B", "c", "d", "e")
    with pytest.raises(ValidationError):
        item(subject="A|B")


def test_the_item_hash_is_the_hash_of_the_canonical_item_json():
    one = item("gate", {"b": 1, "a": 2})
    assert one.digest() == item_hash(one) == item_hash({**one.model_dump(mode="json", by_alias=True)})


def test_content_hash_excludes_assembly_time_and_includes_the_evidence():
    first, second = dossier(at="2026-12-06T09:00:00Z"), dossier(at="2026-12-07T10:00:00Z")
    assert first.content_sha256() == second.content_sha256()
    changed = dossier([item("gate", {"n": 2}), item("expression", stage="S06")])
    assert changed.content_sha256() != first.content_sha256()


def test_content_hash_does_not_depend_on_item_order():
    items = [item("a"), item("b"), item("c")]
    assert dossier(items).content_sha256() == dossier(list(reversed(items))).content_sha256()


def test_two_items_with_one_key_are_refused():
    with pytest.raises(ValidationError):
        dossier([item("gate", {"n": 1}), item("gate", {"n": 2})])


def test_a_version_holds_hashes_only_and_a_sorted_manifest():
    version = build_version(dossier(), version_id="v1")
    keys = [entry.item_key for entry in version.manifest]
    assert keys == sorted(keys) and len(version.manifest) == 3
    assert version.content_sha256 == dossier().content_sha256()
    assert "value" not in version.model_dump_json()


@pytest.mark.parametrize(
    "kwargs",
    [{"origin": "reanalysis"}, {"origin": "reopen"}, {"origin": "asof_replay", "knowledge_asof": None}, {"parent_id": "v1"}],
)
def test_version_rules_refuse_missing_parent_missing_date_and_self_parent(kwargs):
    base = build_version(dossier(), version_id="v1").model_dump()
    base.update({"knowledge_asof": "2026-11-05", **kwargs})
    with pytest.raises(ValidationError):
        DossierVersion.model_validate(base)


def test_an_unsorted_or_repeated_manifest_is_refused():
    version = build_version(dossier(), version_id="v1")
    entries = list(version.manifest)
    with pytest.raises(ValidationError):
        DossierVersion.model_validate({**version.model_dump(), "manifest": [e.model_dump() for e in reversed(entries)]})
    with pytest.raises(ValidationError):
        DossierVersion.model_validate({**version.model_dump(), "manifest": [entries[0].model_dump(), entries[0].model_dump()]})
    assert ManifestEntry(item_key="0" * 64, item_hash="1" * 64)


def test_records_are_frozen_and_refuse_extra_fields():
    version = build_version(dossier(), version_id="v1")
    with pytest.raises(ValidationError):
        version.content_sha256 = "0" * 64  # type: ignore[misc]
    with pytest.raises(ValidationError):
        Subject.model_validate({"gene": "SYNTHG1", "extra": 1})
    with pytest.raises(ValidationError):
        S15Item.model_validate({**item().model_dump(by_alias=True), "unexpected": 1})


def test_the_closed_lists_in_vocab_equal_the_literal_types_of_the_models():
    for values, field in VOCAB_PAIRS:
        literal = (
            tuple(field.annotation.__args__)
            if hasattr(field.annotation, "__args__") and field.annotation.__args__ and isinstance(field.annotation.__args__[0], str)
            else None
        )
        if literal is None:  # Optional[Literal[...]]
            literal = tuple(a for a in field.annotation.__args__[0].__args__)
        assert tuple(values) == literal


def test_identifier_shaped_ids_are_refused_without_echoing_the_input():
    canary = "canary.person" + chr(64) + "example.invalid"
    with pytest.raises(ValidationError) as caught:
        Decision(version_id="v1", subject=G1, decision="retain", decided_by=canary)
    assert canary not in str(caught.value) and "canary" not in str(caught.value)
    with pytest.raises(ValidationError):
        Decision(version_id="v1", subject=G1, decision="retain", decided_by="123-45-6789")


def test_a_coded_field_refuses_free_text():
    with pytest.raises(ValidationError):
        Decision(version_id="v1", subject=G1, decision="reject", reason_code="the phenotype does not match", decided_by="acct_a")
    with pytest.raises(ValidationError):
        Note(
            note_id="n1",
            case_id=CASE,
            item_key="0" * 64,
            item_hash_at_note="1" * 64,
            motivation="tagging",
            scope="case",
            tag={"kind": "supports", "evidence_type": "Free Text"},
            author="acct_a",
            at="2026-12-06T09:00:00Z",
        )


def test_a_variant_must_be_a_canonical_key():
    assert Subject(gene="SYNTHG1", variant="7-100000100-C-T").variant == "7-100000100-C-T"
    with pytest.raises(ValidationError):
        Subject(gene="SYNTHG1", variant="chr7:100000100C>T")


def test_bound_hash_is_a_join_of_the_three_parts_and_a_pipe_in_a_part_is_refused():
    assert bound_sha256("a" * 64, "b" * 64, "c" * 8) == join_hash("a" * 64, "b" * 64, "c" * 8)
    with pytest.raises(ValueError):
        join_hash("a|b", "c")


def test_decisions_hash_ignores_order_and_the_second_read_but_not_the_decision():
    one = Decision(version_id="v1", subject=G1, decision="retain", decided_by="acct_a")
    two = Decision(version_id="v1", subject=Subject(gene="SYNTHG2"), decision="reject", reason_code="phenotype_mismatch", decided_by="acct_a")
    with_read = one.model_copy(update={"second_read": SecondRead(by="acct_b", verdict="agree", at="2026-12-09T09:00:00Z")})
    assert decisions_sha256([one, two]) == decisions_sha256([two, one]) == decisions_sha256([with_read, two])
    flipped = two.model_copy(update={"decision": "retain", "reason_code": None})
    assert decisions_sha256([one, two]) != decisions_sha256([one, flipped])


def test_statement_hash_is_text_or_mapping_hash():
    assert statement_sha256("x") == sha256_text("x") and len(statement_sha256({"a": 1})) == 64
