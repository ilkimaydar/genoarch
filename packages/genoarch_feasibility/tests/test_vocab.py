"""The vocabulary module equals the S18 vocabulary file (a byte copy of S18_examples/s18_vocab.json, SYNTHETIC draft), and the spec's exact texts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import get_args

from genoarch_feasibility import vocab as V
from genoarch_feasibility.models import AsofPrecision, FamilyId, ModalityId, ResolveWithId, S09State
from genoarch_feasibility.s09_shim import S09Block

from . import builders as B

FILE = json.loads((Path(__file__).resolve().parent / "fixtures" / "s18_vocab.synthetic.json").read_text(encoding="utf-8"))


def test_the_vocabulary_file_is_labelled_synthetic_and_draft():
    assert FILE["_label"].startswith("SYNTHETIC")
    assert FILE["version"] == V.VOCAB_VERSION and FILE["state"] == V.VOCAB_STATE == "draft"


def test_every_closed_list_equals_the_file():
    renamed = {"screen_state": "SCREEN_STATES"}  # the file's name differs from the constant's name for this one list
    names = (
        "modality_rows",
        "s09_states",
        "screen_state",
        "block_status",
        "abstention_codes",
        "refusal_codes",
        "resolves_with",
        "outbound_keys",
        "audit_actions",
        "audit_detail_keys",
        "forbidden_output_keys",
        "n_of_1_terms",
        "document_pointer_ids",
    )
    for name in names:
        assert tuple(FILE[name]) == getattr(V, renamed.get(name, name.upper())), name
    assert FILE["modality_family"] == V.MODALITY_FAMILY and FILE["limits"] == V.LIMITS and FILE["rungs"] == V.RUNGS
    assert FILE["technology_to_row"] == V.TECHNOLOGY_TO_ROW
    for name, ours in (
        ("technology_terms", V.TECHNOLOGY_TERMS),
        ("oligonucleotide_subtags", V.OLIGONUCLEOTIDE_SUBTAGS),
        ("approach_to_rows", V.APPROACH_TO_ROWS),
        ("egress_ceilings", V.EGRESS_CEILINGS),
    ):
        assert {key: tuple(value) for key, value in FILE[name].items()} == ours, name
    assert list(V.DEFERRED_SLOTS) == FILE["deferred_slots"]


def test_every_fixed_text_equals_the_file_and_the_lint_settings_match():
    assert FILE["fixed_texts"] == V.TEXTS
    for name, ours in V.LINT.items():
        theirs = FILE["lint"][name]
        assert (tuple(theirs) if isinstance(theirs, list) else theirs) == ours, name


def test_the_texts_the_spec_quotes_are_exact():
    """S18 section 5 quotes NO_TISSUE and the hand-off statement; S18 section 5 and the vocabulary file give the NOT_OFFERED finding."""
    assert V.TEXTS["abstain_no_tissue"] + " " + V.TEXTS["ending"] == (
        "No affected tissue is on record for this gene and disease, so this screen cannot show where an approach would need to act or whether the gene is "
        "expressed there, and it has not issued a feasibility note. Gene-level facts are shown with sources and dates. Research use only; not a treatment "
        "recommendation."
    )
    assert V.TEXTS["handoff"] == (
        "This note lists public evidence only. Whether any gene-directed approach is worth pursuing is a question for a clinical geneticist "
        "and the treating team."
    )
    assert V.TEXTS["not_offered"] == (
        "The target assessment table offers no row for this mechanism and these facts. "
        "This is a finding of the table, not a statement about the disease."
    )


def test_the_six_rows_and_their_order_are_s09s_own_table():
    assert V.MODALITY_ROWS == tuple(B.S09.TABLE) == B.MODALITIES
    assert get_args(ModalityId) == V.MODALITY_ROWS and get_args(FamilyId) == V.FAMILIES and get_args(S09State) == V.S09_STATES
    assert get_args(ResolveWithId) == V.RESOLVES_WITH and get_args(AsofPrecision) == V.ASOF_PRECISION_VALUES
    assert V.MODALITY_FAMILY == B.FAMILY
    assert set(V.APPROACH_TO_ROWS) == set(V.APPROACHES)


def test_s09_decisions_are_the_four_of_section_two():
    assert V.S09_DECISIONS == ("proceed", "proceed_with_flags", "no_modality_fit", "abstain")
    assert get_args(S09Block.model_fields["decision"].annotation) == V.S09_DECISIONS


def test_no_text_id_is_missing_and_no_forbidden_key_is_a_vocabulary_key():
    for key in (
        "ending",
        "handoff",
        "genome_editing_not_assessed",
        "not_offered",
        "deferred_slot",
        "none_retrieved",
        "error_not_assessed",
        "off_by_ceiling",
        "conflict_flag",
        "skipped_upstream",
        "abstain_no_tissue",
    ):
        assert V.TEXTS[key]
    assert not set(V.FORBIDDEN_OUTPUT_KEYS) & set(V.TEXTS)
    assert V.PRODUCED_REFUSAL_CODES == V.REFUSAL_CODES[:2]
