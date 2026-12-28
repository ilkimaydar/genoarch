"""R15 pins for the AlphaGenome 2 adapter and the AlphaMissense lookup: the assembly label shape and the track label shape (PIN15-models-008 and -009).

The inputs come from the stored SYNTHETIC examples (SYNTHETIC, not a real person) and the response bodies are invented in the tests. No network, no
model, no key and no machine path is needed.
"""
import copy

import pytest
from genoarch_models import AdapterInputError, ResponseParseError, get_adapter

from ._helpers import FIXTURE_REVISION, TODAY, example

GOOD_ASSEMBLIES = ["hg", "h" * 24, "GRCh38.p14", "T2T-CHM13v2.0", "a_b", "9a"]
BAD_ASSEMBLIES = ["", "h", "h" * 25, ".hg38", "-hg38", "_hg38", "hg 38", "hg38/", "hg38\u00e9"]


@pytest.mark.parametrize("name", ["alphagenome", "alphamissense"])
def test_the_assembly_label_is_two_to_twenty_four_plain_characters_for_both_adapters(name):
    """ASSEMBLY (alphagenome.py, imported by alphamissense.py) is the shape of a genome assembly label such as hg38: 2 to 24 characters, the first a
    letter or digit, the rest letters, digits, dot, underscore or hyphen. The adapter lists the assembly key as UNVERIFIED (the supported assemblies
    were not stated in the text read), so no source gives the limit 24: the test pins the current shape (a change is an owner decision, not a bug)."""
    adapter = get_adapter(name)

    def with_assembly(value):
        raw = copy.deepcopy(example(name))
        raw["assembly"] = value
        return raw

    for good in GOOD_ASSEMBLIES:
        assert adapter.validate_input(with_assembly(good)).assembly == good
    for bad in BAD_ASSEMBLIES:
        with pytest.raises(AdapterInputError) as raised:
            adapter.validate_input(with_assembly(bad))
        assert "assembly" in str(raised.value)


def test_a_track_label_is_one_to_sixty_four_plain_characters():
    """OUTPUT_TYPE (alphagenome.py) is the shape of the label of one returned track: 1 to 64 characters, the first a letter or digit, the rest letters,
    digits, underscore, space, dot, colon or hyphen. No source states the length or the character set (the response format was not read, so the
    key names are this package's own); the test pins the current shape (a change is an owner decision, not a bug)."""
    adapter = get_adapter("alphagenome")
    request = adapter.prepare_request(
        adapter.validate_input(example("alphagenome")), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True
    )

    def body(label):
        return {"tracks": [{"output_type": label, "ref_value": 1.0, "alt_value": 3.0}]}

    for good in ["a", "a" * 64, "9", "RNA_SEQ:UBERON.0000001 cell-line", "x y"]:
        assert adapter.parse_response(body(good), request).result["tracks"][0]["output_type"] == good
    for bad in ["", "a" * 65, " a", ".a", "-a", "_a", "a/b", "a,b", "a\u00e9"]:
        with pytest.raises(ResponseParseError) as raised:
            adapter.parse_response(body(bad), request)
        assert "output_type" in str(raised.value)
