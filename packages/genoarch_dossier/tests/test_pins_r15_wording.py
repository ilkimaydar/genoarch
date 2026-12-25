"""R15 pin for the wording guard's excerpt width (wording.py, EXCERPT_CONTEXT).

The excerpt is the part of a flagged text that a reader sees beside the rule id. No README line gives its width, so the test pins the current
width (24 characters each side of the match): a change is an owner decision. The text is invented (SYNTHETIC, not a real person).
"""

from genoarch_dossier import wording

RULES = wording.load_rules()


def _dosing_excerpt(text):
    found = [excerpt for rule, excerpt in wording.find_violations(text, RULES) if rule.id == "dosing"]
    assert len(found) == 1
    return found[0]


def test_the_excerpt_shows_24_characters_each_side_of_the_match():
    """PIN15-dossier-023: EXCERPT_CONTEXT (24) is the number of characters kept before and after the matched claim in the excerpt of a violation."""
    text = "q" * 30 + " take 5 mg per day " + "z" * 40
    normal = wording.normalise(text)
    rule = next(item for item in RULES.rules if item.id == "dosing")
    match = rule.pattern.search(normal)
    excerpt = _dosing_excerpt(text)
    assert excerpt == normal[match.start() - 24: match.end() + 24].strip()
    assert excerpt.index(match.group(0)) == 24
    assert len(excerpt) - 24 - len(match.group(0)) == 24


def test_a_match_near_the_start_keeps_only_the_text_that_exists():
    """PIN15-dossier-023: the excerpt is cut at the start of the text, so a claim at the very start has no left context."""
    excerpt = _dosing_excerpt("take 5 mg per day" + " omega" * 10)
    assert excerpt.startswith("take 5 mg") and len(excerpt) <= len("take 5 mg per day") + 24
