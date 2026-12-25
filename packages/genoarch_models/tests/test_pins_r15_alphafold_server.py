"""R15 pins for the AlphaFold Server hand-off adapter: the copies bound and the DNA and RNA letter sets (PIN15-models-001, -005 and -006).

Every input is built inside the test from the stored SYNTHETIC example (SYNTHETIC, not a real person). The tests need no network, no model, no key and no
machine path. Each docstring says what the value means and whether a source states it.
"""
import copy
import string

import pytest
from genoarch_models import AdapterInputError, get_adapter

from ._helpers import example

ENTITY_KINDS = {
    "protein": {"type": "protein", "sequence": "ACD"},
    "dna": {"type": "dna", "sequence": "ATGC"},
    "rna": {"type": "rna", "sequence": "AUGC"},
    "ligand": {"type": "ligand", "code": "ATP"},
    "ion": {"type": "ion", "name": "zinc"},
}


def job(entities):
    raw = copy.deepcopy(example("alphafold_server"))
    raw["entities"] = entities
    return raw


@pytest.mark.parametrize("kind", sorted(ENTITY_KINDS))
def test_every_entity_kind_accepts_a_hundred_copies_and_refuses_a_hundred_and_one(kind):
    """COPIES_MAX (alphafold_server.py) bounds the copies of one entity. The source calls it this package's own bound and no spec gives 100, so the test
    only pins the current value (a change is an owner or spec decision, not a bug). Both sides are pinned for all five entity kinds, because each kind
    reads the constant on its own field."""
    adapter = get_adapter("alphafold_server")
    accepted = adapter.validate_input(job([dict(ENTITY_KINDS[kind], copies=100)]))
    assert accepted.entities[0].copies == 100
    with pytest.raises(AdapterInputError) as raised:
        adapter.validate_input(job([dict(ENTITY_KINDS[kind], copies=101)]))
    assert "copies" in str(raised.value)


@pytest.mark.parametrize("kind,allowed", [("dna", "ATGC"), ("rna", "AUGC")])
def test_a_strand_accepts_exactly_the_letters_of_its_kind(kind, allowed):
    """DNA_LETTERS and RNA_LETTERS (alphafold_server.py) are the letters a strand may hold: A, T, G, C for DNA and A, U, G, C for RNA. The module
    docstring and the refusal messages state them (they follow the provider README as read for the DS02 note); the test walks all 26 capitals, so a
    letter added to or dropped from either set fails it."""
    adapter = get_adapter("alphafold_server")
    for letter in string.ascii_uppercase:
        raw = job([{"type": kind, "sequence": letter}])
        if letter in allowed:
            assert adapter.validate_input(raw).entities[0].sequence == letter
        else:
            with pytest.raises(AdapterInputError):
                adapter.validate_input(raw)
    assert adapter.validate_input(job([{"type": kind, "sequence": allowed}])).entities[0].sequence == allowed
