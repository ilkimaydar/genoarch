"""Text that fills a slot of an abstention is data from a source record or a case field, never platform wording (VER23-003-R12, VER26-012).

``texts.abstention_message`` is the one place where every caller (the block builders, the card builder of genoarch_dossier_blocks_ext, the
reader-study sheet) fills a slot. Before this check it printed a slot value unchanged, and the lint then exempted the whole sentence as
reviewed text, so advice-shaped case text reached a package sentence with no finding. The advice strings below are plainly synthetic.
"""

import pytest
from genoarch_translation import build_s15b, lint, lint_tree, models, texts
from genoarch_translation.inputs import DiseaseRef

WITHHELD = "[text withheld]"
ADVICE = "Start losartan 50 mg daily; we recommend treatment"
# (code, slot that holds free text, the other slots the template needs)
CASES = [
    ("S15B-NO_COMPARABLE_STUDIES", "disease", {"date": "2026-12-23"}),
    ("S15G-HANDOFF", "gap", {"ids": "SYNTH:ID_1"}),
    ("S15F-NO_MATCHING_OPPORTUNITY", "sources", {"disease": "SYNTH syndrome 1", "date": "2026-12-23"}),
    ("S15D-CANNOT_COMPARE", "reason", {"instrument": "SYNTH instrument"}),
    ("S15G-NO_SUITABLE_MODEL_SYSTEM", "reason", {"gene": "GENE_A", "date": "2026-12-23"}),
]


def test_the_withheld_marker_is_one_named_constant():
    assert texts.SLOT_WITHHELD == WITHHELD


@pytest.mark.parametrize("code, slot, others", CASES)
def test_abstention_message_withholds_a_slot_that_the_wording_lint_flags(code, slot, others):
    assert lint.prose_findings(ADVICE)  # the stand-in lint flags the string, so a caller that passes it must not see it echoed
    message = texts.abstention_message(code, **others, **{slot: ADVICE})
    assert "losartan" not in message and "recommend" not in message and WITHHELD in message
    assert message.endswith("Research use only.") and texts.is_abstention_text(code, message)


@pytest.mark.parametrize("code, slot, others", CASES)
def test_abstention_message_leaves_a_clean_slot_and_a_number_alone(code, slot, others):
    message = texts.abstention_message(code, **others, **{slot: "an ordinary disease label"})
    assert "an ordinary disease label" in message and WITHHELD not in message
    assert "120 days old" in texts.abstention_message("S15D-PROGRAMME_STATUS_UNVERIFIED", instrument="SYNTH instrument", age=120, date="2026-08-25")


def test_a_withheld_message_still_validates_as_an_abstention():
    code = "S15B-NO_COMPARABLE_STUDIES"
    message = texts.abstention_message(code, disease=ADVICE, date="2026-12-23")
    assert models.Abstention(code=code, message=message, resolves_with=list(texts.abstention_resolves_with(code))).message == message


def test_a_missing_slot_still_raises_key_error_naming_the_slot():
    with pytest.raises(KeyError, match="date"):
        texts.abstention_message("S15B-NO_COMPARABLE_STUDIES", disease="x")


def test_a_block_built_from_an_advice_shaped_disease_label_does_not_echo_it(block_case, snapshot):
    case = block_case.model_copy(update={"disease": DiseaseRef(id="SYNTH:D1", label=ADVICE)})
    block = build_s15b(case, snapshot.model_copy(update={"studies": []}))
    message = block.abstentions[0].message
    assert block.abstentions[0].code == "S15B-NO_COMPARABLE_STUDIES"
    assert "losartan" not in message and WITHHELD in message
    assert lint_tree(block.model_dump(mode="json"), blocks=True) == []
