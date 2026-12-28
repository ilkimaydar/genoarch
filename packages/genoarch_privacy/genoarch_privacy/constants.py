"""Constants and the options of the owner decisions that the specification leaves open (SF3 section 10).

Every default below is the specification's own recommended default; each is a constant, so changing it is one visible edit, and the report
stamps the ones that change behaviour (see `Resources`). Nothing here reads the clock, the environment or the network.
"""
from __future__ import annotations

from typing import Final

SUFFIX: Final = " Nothing was sent off your device."  # SF3 section 5: every abstention message ends with this sentence

# D-SF3-2: where tau lives. Option (a): `reid_tau` is an enum on the governance projection, default 0.05 (k_hat at least 20).
TAU_CHOICES: Final = (0.02, 0.05, 0.1)
TAU_DEFAULT: Final = 0.05
MIN_K_FOR_TAU: Final = {0.02: 50, 0.05: 20, 0.1: 10}  # ceil(1 / tau), written out so no float division decides a verdict

# D-SF3-4: dates and ages. (a) year only; (b) day offsets from a user-set day 0, year on export (recommended default); (c) a per-case secret
# shift is a counsel question and is not offered.
DATE_POLICY_YEAR_ONLY: Final = "year_only"
DATE_POLICY_DAY_OFFSET: Final = "day_offset"
DATE_POLICY_CHOICES: Final = (DATE_POLICY_YEAR_ONLY, DATE_POLICY_DAY_OFFSET)
DATE_POLICY: Final = DATE_POLICY_DAY_OFFSET
AGE_BAND_WIDTH: Final = 5  # the examples show 0-4 y and 5-9 y
AGE_TOP_FROM: Final = 90  # HHS: ages above 89 are aggregated into one category

# D-SF3-6: stored tokens. Option (c) is a keyed HMAC per account (no cross-account dedup); option (b) is one key per deployment.
HASH_SCOPE_ACCOUNT: Final = "account"
HASH_SCOPE_DEPLOYMENT: Final = "deployment"
HASH_SCOPE_CHOICES: Final = (HASH_SCOPE_ACCOUNT, HASH_SCOPE_DEPLOYMENT)
HASH_SCOPE: Final = HASH_SCOPE_ACCOUNT

# The ladder of SF3 section 5 (g0 as entered, g1 drop gene and variants, g2 cap term information content, g3 organ-system ancestors,
# g4 counts only). Only g0, g1 and g3 are evaluated here; g2, g4 and the calibration of the ladder are SF3 task F3-09 (not built).
LADDER_EVALUATED: Final = ("g0", "g1", "g3")
MAX_LADDER_LEVEL: Final = "g3"  # "the highest allowed ladder level (default g3, my pick)" in SF3 section 5

# Scanning limits (SF3 section 7: long text is chunked; F3-13 tests the size).
CHUNK_CHARS: Final = 20_000
MAX_TEXT_CHARS: Final = 200_000
MODEL_MAX_TEXT_CHARS: Final = 1_000_000  # the hard bound of the request model; above MAX_TEXT_CHARS the text is blocked, not scanned
MAX_TEXTS: Final = 100
MAX_FIELDS_DEPTH: Final = 32
MAX_FIELDS_NODES: Final = 50_000

# SF3 section 3 and 6: the rules snapshot stamped on every report (read-on dates from the specification).
RULES_SNAPSHOT: Final = {"hhs_page_modified": "2026-03-20", "l02b_read": "2026-12-23"}

# SF3 section 4.5: shown with any report whose `risk.genomic` is true.
GENOME_WARNING: Final = (
    "A genome or variant list can point to you or your relatives even without a name; removing identifiers cannot fully prevent that. "
    "This case stays on this device unless you choose otherwise."
)

# The placeholders the redaction step writes, and nothing wider: a number after the class, and for a date one of three suffixes. The scanner
# leaves exactly these alone (so a second pass over its own output changes nothing); a wider pattern would let any text hide behind brackets.
PLACEHOLDER_PATTERN: Final = (
    r"\[(?:(?:NAME|CONTACT|ID|PLACE|ORG|URL_IP|UNRESOLVED)_[0-9]{1,6}"
    r"|DATE_[0-9]{1,6}(?:: (?:day -?[0-9]{1,7}|[0-9]{1,4}|no year))?)\]"
)

SPAN_CLASSES: Final = ("NAME", "CONTACT", "ID", "DATE", "AGE", "PLACE", "ORG", "FAMILY", "URL_IP", "UNRESOLVED")
SPAN_ACTIONS: Final = ("replace", "offset", "band", "review", "keep")
STEPS: Final = ("E0", "E1", "E2", "E3")
PAYLOADS: Final = ("text", "hpo", "hpo+gene", "variants", "export")
TEXT_PAYLOADS: Final = ("text", "export")  # payloads that carry the (redacted) text
SCORED_PAYLOADS: Final = ("hpo", "hpo+gene", "export")  # payloads that carry a phenotype view the corpus can score
