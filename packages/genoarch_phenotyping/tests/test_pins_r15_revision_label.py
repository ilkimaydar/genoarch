"""R15 pin (IMP104, tranche A) for the lexical rules version that the proposer revision label carries.

PIN15-phenotyping-031 (LEXICAL_RULES_VERSION = 1).

`_version.py` names the rules version without a spec reference, so the test pins the current value: a change is an owner decision about when the lexical
rules count as new, not a bug fix. Found by a flip: raising it to 2 left the old suite green (no test reads the label). Uses the mini engine fixture of
the package conftest (SYNTHETIC terms).
"""
from genoarch_phenotyping import LEXICAL_RULES_VERSION


def test_the_lexical_rules_version_is_one_and_leads_the_rules_part_of_the_revision_label(mini_proposer):
    """`revision()` reads `rules <LEXICAL_RULES_VERSION>.<rule file version>`: the label changes when the lexical rules change."""
    assert LEXICAL_RULES_VERSION == 1
    parts = mini_proposer.revision().split("; ")
    assert len(parts) == 3 and parts[0].startswith("genoarch_phenotyping ")
    assert parts[1].startswith("rules 1.") and parts[2].startswith("lexicon ")
