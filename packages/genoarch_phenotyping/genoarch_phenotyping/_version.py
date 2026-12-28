"""Package version, and the revision labels that go into provenance."""
__version__ = "0.1.0"
# Bumped by hand whenever the rule file, the spelling rules, the stemmer or the confidence arithmetic changes, because any of them changes
# the output for the same text. The golden files under tests/golden must be regenerated (and the change approved) when this changes.
LEXICAL_RULES_VERSION = 1
