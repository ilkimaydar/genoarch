"""Property tests (hypothesis): normalisation, keys, the outbound guard and the ledger check hold for any input of their kind."""

import string

from genoarch_translation import Egress, OutboundRefused, lint, vocab
from genoarch_translation.keys import digest, group_key, norm_text, normalise_measure
from genoarch_translation.ledger import check_ledger
from hypothesis import given
from hypothesis import strategies as st

TEXT = st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=80)
WORDS = st.lists(st.text(alphabet=string.ascii_lowercase, min_size=1, max_size=8), min_size=1, max_size=8).map(" ".join)


@given(TEXT)
def test_norm_text_is_idempotent_and_has_no_zero_width_characters(text):
    once = norm_text(text)
    assert norm_text(once) == once
    assert not any(ch in once for ch in "\u200b\u200c\u200d\ufeff")


@given(TEXT)
def test_the_grouping_form_is_idempotent(text):
    assert normalise_measure(normalise_measure(text)) == normalise_measure(text)


@given(WORDS, st.sampled_from([" ", "  ", "\t"]))
def test_group_key_ignores_case_and_spacing(words, sep):
    assert group_key(words) == group_key(words.upper().replace(" ", sep) + ".")


@given(st.dictionaries(st.text(min_size=1, max_size=5), st.integers(), max_size=6))
def test_digest_ignores_key_order(mapping):
    assert digest(mapping) == digest(dict(reversed(list(mapping.items()))))


@given(st.text(alphabet=string.ascii_lowercase + "_", min_size=1, max_size=20).filter(lambda k: k not in vocab.OUTBOUND_KEYS))
def test_a_key_outside_the_closed_list_never_leaves(key):
    sent = []
    try:
        Egress(lambda d, p: sent.append(p)).send({key: "GENE_A"}, "dest.example")
    except OutboundRefused as err:
        assert err.reason == "key_not_allowed" and sent == []
    else:
        raise AssertionError("an unknown key was sent")


NEUTRAL = [
    "records",
    "exist",
    "for",
    "the",
    "gene",
    "in",
    "sources",
    "searched",
    "mouse",
    "zebrafish",
    "model",
    "allele",
    "and",
    "listed",
    "on",
    "this",
    "date",
]


@given(st.lists(st.sampled_from(NEUTRAL), min_size=1, max_size=12))
def test_text_made_only_of_neutral_words_is_never_flagged(words):
    assert lint.prose_findings(" ".join(words) + ".", scope="15g") == []
    assert lint.forbidden_hits(" ".join(words) + ".") == []


def test_removing_any_single_entry_from_the_ledger_is_detected(example_input):
    from genoarch_translation.dossier import DossierInput
    from genoarch_translation.ledger import adapt

    inp = DossierInput.model_validate(example_input)
    full = adapt(inp.envelopes)
    for i in range(len(full)):
        missing, invented, _ = check_ledger(inp.envelopes, full[:i] + full[i + 1 :])
        assert (missing, invented) == (1, 0)
