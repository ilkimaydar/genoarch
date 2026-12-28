"""The closed lists and fixed texts equal the copies of the specification's own example files (SB9 `sb9_vocab.json`, `sb9_templates.json`, S09 table
snapshot)."""

from genoarch_target import vocab

from ._helpers import sb9


def test_sb9_vocab_equals_the_spec_file():
    spec = sb9("sb9_vocab.json")
    assert list(vocab.SB9_BLOCKS) == spec["blocks"]
    assert [vocab.SCORE_STATE[k] for k in (3, 2, 1, 0, 30, 40, -1, None)] == [spec["score_state"][k] for k in ("3", "2", "1", "0", "30", "40", "-1", "null")]
    assert list(vocab.STATE_EXTRA) == spec["state_extra"]
    assert list(vocab.GATES) == spec["gate"] and vocab.GATE == spec["gate_map"] and list(vocab.NOTICE_FLAGS) == spec["notice_flags"]
    assert list(vocab.REACH_VERDICTS) == spec["reach_verdict"] and list(vocab.REACH_FAMILIES) == spec["reach_family"]
    assert vocab.MODALITY_FAMILY == spec["modality_family"]
    assert list(vocab.CONDITION_STATES) == spec["condition_state"]
    assert list(vocab.CRITERIA_CATEGORIES) == spec["criteria_category"] and list(vocab.APPROACHES) == spec["approach"]
    assert list(vocab.FUNCTIONAL_EVIDENCE) == spec["functional_evidence"] and list(vocab.CRITERION_STATES) == spec["criterion_state"]
    assert list(vocab.CRITERION_KINDS) == spec["criterion_kind"] and list(vocab.BASES) == spec["basis"]
    assert list(vocab.OLIGO_STATES) == spec["oligo_state"] and list(vocab.OLIGO_MODES) == spec["oligo_mode"]
    assert list(vocab.ASSESSOR_TOOLS) == spec["assessor_tool"] and list(vocab.SB9_ACTIONS) == spec["action"]
    assert list(vocab.SB9_ABSTENTION_CODES) == spec["abstention_codes"] and list(vocab.FLAG_CODES) == spec["flag_codes"]
    assert list(vocab.FIXED_NOTES) == spec["fixed_notes"] and list(vocab.RESOURCE_FIELDS) == spec["resource_fields"]
    assert list(vocab.EGRESS_HOSTS) == spec["egress_hosts"] and list(vocab.CONTROLLED_ACCESS_NAMES) == spec["controlled_access_names"]


def test_sb9_templates_equal_the_spec_file_text_for_text():
    spec = {t["id"]: t for t in sb9("sb9_templates.json")["templates"]}
    assert set(spec) == set(vocab.TEMPLATES)
    for key, item in spec.items():
        assert vocab.TEMPLATES[key]["text"] == item["text"], key
        assert vocab.TEMPLATES[key]["kind"] == item["kind"] and vocab.TEMPLATES[key]["row"] == item["row"], key
        assert list(vocab.TEMPLATES[key].get("resolves_with", [])) == item.get("resolves_with", []), key
    assert len(spec) == 24


def test_s09_table_and_conditions_equal_the_snapshot():
    snap = sb9("s09_table_snapshot.json")
    assert vocab.TABLE == snap["table"] and vocab.CONDITIONS == snap["conditions"]


def test_tier3_features_and_masks_equal_the_spec_file():
    spec = sb9("s09_tier3_features.synthetic.json")
    assert list(vocab.TIER3_FEATURES) == spec["features"] and list(vocab.NOVEL_GENE_MASKS) == spec["novel_gene_masks"]


def test_every_code_has_a_reason_and_every_resolve_action_is_closed():
    assert set(vocab.REASON_OF_CODE) == set(vocab.ABSTENTION_CODES)
    assert set(vocab.REASON_OF_CODE.values()) <= set(vocab.REASONS)
    for key, item in vocab.TEMPLATES.items():
        assert set(item.get("resolves_with", [])) <= set(vocab.RESOLVE_ACTIONS), key
