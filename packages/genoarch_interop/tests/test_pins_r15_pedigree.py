"""R15 pin for the pedigree refusal table (row PIN15-interop-013).

`PEDIGREE_CODES` is the table of codes a pedigree refusal can carry; the docstring of `PedigreeError` says its `code` is a key of that table and the module
docstring says every refusal is a code with a fixed message that holds no id. The code never reads the table, so the test ties it to behaviour: every
refusal that `build_pedigree` can raise has a code that is a key of the table, and the table holds no key that no refusal uses. Input is built in the test
with plainly fake ids; nothing reads a file or the network.
"""

import pytest
from genoarch_interop.pedigree import MAX_PEDIGREE, PEDIGREE_CODES, PedigreeError, Person, build_pedigree

CROWD = [Person(f"p{i}") for i in range(MAX_PEDIGREE + 1)]
CASES = {
    "too_many_people": (CROWD, "p0"),
    "duplicate_id": ([Person("a"), Person("a")], "a"),
    "proband_missing": ([Person("a")], "zz"),
    "parent_missing": ([Person("a", father="x")], "a"),
    "own_parent": ([Person("a", father="a")], "a"),
    "same_father_and_mother": ([Person("a", father="b", mother="b"), Person("b")], "a"),
    "parent_loop": ([Person("a", father="b"), Person("b", father="a")], "a"),
}


@pytest.mark.parametrize("reason", sorted(CASES))
def test_every_pedigree_refusal_carries_a_code_of_the_table(reason):
    """Each refusal reason of `build_pedigree` raises `PedigreeError` with its fixed label and a code that is a key of `PEDIGREE_CODES`."""
    people, proband = CASES[reason]
    with pytest.raises(PedigreeError) as raised:
        build_pedigree(people, proband)
    assert raised.value.reason == reason and raised.value.code in PEDIGREE_CODES


def test_the_table_holds_exactly_the_codes_the_refusals_use_and_the_cap_message_names_the_cap():
    """The table has two keys, both reachable, and the message of the cap refusal names the same number as `MAX_PEDIGREE`."""
    used = set()
    for people, proband in CASES.values():
        with pytest.raises(PedigreeError) as raised:
            build_pedigree(people, proband)
        used.add(raised.value.code)
    assert used == set(PEDIGREE_CODES) == {"E_PEDIGREE", "E_CAP_PEDIGREE"}
    assert str(MAX_PEDIGREE) in PEDIGREE_CODES["E_CAP_PEDIGREE"]
    assert all(isinstance(text, str) and text for text in PEDIGREE_CODES.values())
