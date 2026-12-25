"""Vocabularies, exact texts and the validation rules of the contract models (SB12 sections 2 and 5, S15 section 2)."""

import json
from datetime import datetime, timezone

import pytest
from conftest import load_data
from genoarch_translation import models, texts, vocab
from genoarch_translation.keys import digest, group_key, item_key, norm_text, normalise_measure
from pydantic import ValidationError


def test_vocabulary_sizes_match_the_specification():
    assert len(vocab.RESOLVE) == 10
    assert len(vocab.FIXED_IDS) == 8
    assert len(vocab.OUTBOUND_KEYS) == 10
    assert len(texts.S15_FIXED) == 11
    assert len(vocab.S15_REFUSAL_CODES) == 12
    assert len(vocab.S15_STAGES) == 14
    assert vocab.BLOCK_STAGES == ("S15b", "S15c", "S15d", "S15e", "S15f", "S15g")
    assert len(vocab.PATENT_CANDIDATES) == 5


def test_abstention_texts_equal_the_reviewed_file():
    messages = load_data("messages.json")
    assert set(texts.SB12_ABSTENTIONS) == set(messages["abstentions"])
    for code, entry in messages["abstentions"].items():
        assert texts.SB12_ABSTENTIONS[code][0] == entry["text"]
        assert list(texts.SB12_ABSTENTIONS[code][1]) == entry["resolves_with"]


def test_refusal_and_fixed_texts_equal_the_reviewed_file():
    messages = load_data("messages.json")
    assert dict(texts.SB12_REFUSALS) == messages["refusals"]
    assert dict(texts.SB12_FIXED) == messages["fixed"]


def test_every_s15_refusal_text_starts_with_the_prefix():
    for code in vocab.S15_REFUSAL_CODES:
        text = texts.s15_refusal_text(code, detail="x", n=1, m=2, pointer="/p", stage="S05", g="none", rule="r", resource="r", D="2026-01-01", x="a", y="b")
        assert text.startswith("Dossier not assembled: ")


def test_ruo_banner_is_the_first_line_of_the_notice():
    assert texts.RUO_NOTICE.startswith(texts.BANNER)
    assert "\n" not in texts.BANNER


def _abstention(**over):
    code = "S15B-NO_COMPARABLE_STUDIES"
    text = texts.abstention_message(code, disease="D", date="2026-01-01")
    return dict(code=code, message=text, resolves_with=list(texts.abstention_resolves_with(code))) | over


def test_abstention_accepts_the_exact_text():
    assert models.Abstention(**_abstention()).code == "S15B-NO_COMPARABLE_STUDIES"


@pytest.mark.parametrize(
    "change",
    [{"message": "No studies."}, {"code": "S15B-INVENTED"}, {"resolves_with": ["search_another_source"]}, {"resolves_with": []}],
)
def test_abstention_rejects_altered_text_unknown_code_or_wrong_resolves(change):
    with pytest.raises(ValidationError):
        models.Abstention(**_abstention(**change))


def test_classification_without_classifier_cannot_carry_a_class():
    with pytest.raises(ValidationError, match="class without a classifier"):
        models.Classification(classified_by="none", best="prognostic")
    assert models.Classification(classified_by="none").best is None


def _block(**over):
    base = dict(
        status="SUCCEEDED",
        research_use_only=True,
        profile="internal",
        knowledge_asof="2026-12-23",
        abstentions=[],
        unverified=[],
        pins=[],
        fixed=[],
        outbound_queries=[],
        risk_ledger={"guarantee": "none"},
    )
    return base | over


def test_block_status_rules():
    assert models.Block(**_block()).status == "SUCCEEDED"
    with pytest.raises(ValidationError):
        models.Block(**_block(status="ABSTAINED"))
    with pytest.raises(ValidationError):
        models.Block(**_block(status="SKIPPED"))
    with pytest.raises(ValidationError):
        models.Block(**_block(skipped_reason="no_case"))
    assert models.Block(**_block(status="SKIPPED", skipped_reason="lookup_off")).skipped_reason == "lookup_off"


def test_block_must_be_research_use_only_and_forbids_extra_fields():
    with pytest.raises(ValidationError):
        models.Block(**_block(research_use_only=False))
    with pytest.raises(ValidationError):
        models.Block(**_block(score=0.5))


def test_measured_needs_provenance_and_hides_an_empty_ledger_ref():
    m = models.Measured(value=3, unit="trials", prov=["pin:90"], label="derived")
    assert "ledger_ref" not in m.model_dump(mode="json")
    assert (
        models.Measured(value=0.4, unit="probability", prov=["ledger:S05"], label="calibrated_marginal", ledger_ref="S05").model_dump()["ledger_ref"] == "S05"
    )
    for bad in ([], ["pin:x"], ["https://example.invalid/x"], ["prov_event:"]):
        with pytest.raises(ValidationError):
            models.Measured(value=1, unit="u", prov=bad, label="derived")
    with pytest.raises(ValidationError):
        models.Measured(value=1, unit="u", prov=["pin:1"], label="predicted")


def test_quoted_text_must_be_normalised_and_short():
    now = datetime(2026, 12, 23, tzinfo=timezone.utc)
    assert models.Quoted(text="Seizure frequency", source="registry:X#t", retrieved_at=now).truncated is False
    for bad in ("two  spaces", "zero\u200bwidth", " padded ", "ﬁ ligature", "x" * 501):
        with pytest.raises(ValidationError):
            models.Quoted(text=bad, source="registry:X#t", retrieved_at=now)


def test_criterion_text_carries_no_digits():
    base = dict(criterion_id="C1", kind="procedural", text="Prevalence below the limit", machine_comparable=False, soft=True, status="cannot_assess")
    assert models.Criterion(**base).status == "cannot_assess"
    with pytest.raises(ValidationError, match="no digits"):
        models.Criterion(**(base | {"text": "Fewer than 200000 persons"}))


def test_share_alike_resource_needs_its_taint():
    base = dict(db="MGI", kind="existing_allele_record", id="X:1", licence="BY-SA-4.0")
    with pytest.raises(ValidationError, match="share-alike"):
        models.ResourceRef(**base)
    assert models.ResourceRef(**base, taint="CC-BY-SA-4.0").taint == "CC-BY-SA-4.0"


def test_digest_and_keys_are_stable_and_normalised():
    assert digest("a") == digest("a") and digest("a") != digest("b")
    assert digest({"b": 1, "a": 2}) == digest({"a": 2, "b": 1})
    assert digest("a").startswith("sha256:") and len(digest("a")) == 71
    assert item_key("S15b", "g", "p", "o", "s") == item_key("S15b", "g", "p", "o", "s")
    assert item_key("S15b", "g", "p", "o", "s") != item_key("S15b", "g", "p", "o2", "s")
    assert norm_text("a\u200b  b\u00a0c") == "a b c"
    assert normalise_measure("  Seizure Frequency. ") == "seizure frequency"
    assert group_key("Seizure frequency") == group_key(" seizure   FREQUENCY;")
    assert group_key("a").startswith("grp:")


def test_block_models_registry_covers_the_six_blocks():
    assert set(models.BLOCK_MODELS) == set(vocab.BLOCK_STAGES)


def test_generated_schemas_describe_the_golden_output_and_the_example_input(example_input):
    jsonschema = pytest.importorskip("jsonschema")
    from pathlib import Path

    from genoarch_translation import schemas

    golden = json.loads((Path(__file__).resolve().parents[1] / "examples" / "golden" / "dossier.golden.json").read_text(encoding="utf-8"))
    dossier_schema = schemas.dossier_schema()
    jsonschema.Draft202012Validator(dossier_schema).validate(golden)
    jsonschema.Draft202012Validator(schemas.input_schema()).validate(example_input)
    for block in example_input["sub_blocks"]:
        jsonschema.Draft202012Validator(schemas.block_schema(block["stage"])).validate(block)
    assert dossier_schema["additionalProperties"] is False
    bad = {"value": 1, "unit": "u", "prov": ["pin:1"], "label": "derived", "dose": 5}
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator({**dossier_schema["$defs"]["Measured"], "$defs": dossier_schema["$defs"]}).validate(bad)


def test_item_keys_of_two_different_part_lists_never_meet_even_when_a_part_holds_the_separator():
    # VER14-F21: ("a|b", "c") and ("a", "b|c") joined to one string and so gave one key.
    assert item_key("S15n", "reg", "a|b", "c", "d") != item_key("S15n", "reg", "a", "b|c", "d")
    alphabet = ["", "a", "|", "\\", "a|", "|a", "\\|", "|\\"]
    keys = {}
    for second in alphabet:
        for third in alphabet:
            keys.setdefault(item_key("S15n", "reg", second, third, "d"), []).append((second, third))
    assert all(len(pairs) == 1 for pairs in keys.values()) and len(keys) == len(alphabet) ** 2


def test_an_item_key_without_a_pipe_is_still_the_digest_of_the_plain_join_even_with_a_backslash():
    import hashlib

    assert item_key("S15f", "SYNTH:D1", "funding:opportunity", "RFA-XX-25-001", "grants.gov") == (
        "sha256:" + hashlib.sha256(b"S15f|SYNTH:D1|funding:opportunity|RFA-XX-25-001|grants.gov").hexdigest()
    )
    # a backslash alone changes nothing: other packages keep copies of the recipe that take a backslash as it is, so the keys must still agree
    assert item_key("S15n", "reg", "c\\d", "e\\", "f") == "sha256:" + hashlib.sha256(b"S15n|reg|c\\d|e\\|f").hexdigest()
    # the escaped form (a pipe somewhere, so every part is escaped) is fixed by value, so the sibling package can be held to the same recipe
    assert item_key("S15n", "reg", "a|b", "c\\d", "e") == "sha256:" + hashlib.sha256(b"S15n|reg|a\\|b|c\\\\d|e").hexdigest()
    # a composite object (15b: normalised measure, then time frame) is joined by the recipe itself; a pipe inside one part cannot pass for that join
    assert item_key("S15b", "N1", "outcome:primary", ("m", "t"), "ctgov") == digest("S15b|N1|outcome:primary|m|t|ctgov")
    assert item_key("S15b", "N1", "outcome:primary", ("m", "t"), "ctgov") != item_key("S15b", "N1", "outcome:primary", "m|t", "ctgov")
    assert item_key("S15b", "N1", "outcome:primary", ("a|b", "t"), "ctgov") != item_key("S15b", "N1", "outcome:primary", ("a", "b|t"), "ctgov")
