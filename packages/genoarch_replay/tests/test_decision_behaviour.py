"""VER15-33: the spec's recommended defaults for owner decisions SX2-D2 and the lookup limit are pinned by behaviour, not only by the decisions table.

The owner has not decided; `decisions.py` keeps the label RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED and `test_decisions_hygiene.py` pins the table. The
reviewer's mutation run showed that changing the Lab case limit (500) or the lookups an hour (60) left every behaviour test green, so only the table test
noticed. These tests run the default objects at the edge: 500 cases are admitted on the Lab tier and 501 are refused with the tier text; 60 lookups an hour
pass and the 61st is refused; a lookup an hour later is counted afresh. When the owner decides, these literal numbers are the lines to change with the
constants (the test of the table says so too). Everything is SYNTHETIC.
"""
from __future__ import annotations

import pytest
from genoarch_replay import AdmissionContext, admit
from genoarch_replay.catalogue import SYNTHETIC_CATALOGUE
from genoarch_replay.register import WINDOW_SECONDS, LookupLimitReached, SealRegister
from genoarch_replay.synthetic import synthetic_manifest

from ._helpers import LABELS

ISSUED = "a" * 64
OTHER = "b" * 64


def admit_on(tier: str, n_cases: int):
    context = AdmissionContext(tier=tier, labels=LABELS, available=10**9, sg4_passed=True)
    return admit(synthetic_manifest(n_cases).to_dict(), context, SYNTHETIC_CATALOGUE).preview


@pytest.mark.parametrize(("tier", "limit"), [("free", 0), ("researcher", 50), ("lab", 500)])
def test_the_default_tier_limits_admit_the_limit_and_refuse_one_more(tier, limit):
    over = admit_on(tier, limit + 1)
    assert over.code == "COHORT_TIER_LIMIT" and f"{limit:,}" in over.message
    if limit:
        assert admit_on(tier, limit).code != "COHORT_TIER_LIMIT"


def test_sixty_lookups_an_hour_pass_and_the_sixty_first_is_refused_by_default():
    register = SealRegister()
    assert register.limit == 60
    for second in range(60):
        assert register.lookup(ISSUED, "acct-synth-1", 1_000_000 + second) is None
    with pytest.raises(LookupLimitReached) as caught:
        register.lookup(ISSUED, "acct-synth-1", 1_000_100)
    assert caught.value.limit == 60 and 0 < caught.value.retry_after_s <= WINDOW_SECONDS
    assert register.lookup(OTHER, "acct-synth-2", 1_000_100) is None  # the limit is per account
    assert register.lookup(ISSUED, "acct-synth-1", 1_000_000 + WINDOW_SECONDS) is None  # the first lookup has left the window
