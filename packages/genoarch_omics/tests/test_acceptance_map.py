"""The acceptance map in the package names exactly the criteria that genoarch_qa registers for S07, and every test file it cites exists."""

import re

from genoarch_omics.acceptance import S07_ACCEPTANCE, SB6_ACCEPTANCE
from genoarch_qa import load_registry
from helpers import PACKAGE_DIR

STATUS = {"BUILT", "PARTIAL", "BLOCKED"}


def test_s07_ids_equal_the_registry():
    registered = sorted(c.criterion_id for c in load_registry().criteria if c.stage == "S07")
    assert registered and sorted(S07_ACCEPTANCE) == registered


def test_status_words_are_closed_and_every_cited_test_file_exists():
    for table in (S07_ACCEPTANCE, SB6_ACCEPTANCE):
        for key, (status, note) in table.items():
            assert status in STATUS and note, key
            for cited in re.findall(r"tests/(test_[a-z0-9_]+\.py)", note):
                assert (PACKAGE_DIR / "tests" / cited).exists(), (key, cited)


def test_blocked_items_say_what_they_need():
    for table in (S07_ACCEPTANCE, SB6_ACCEPTANCE):
        for key, (status, note) in table.items():
            if status == "BLOCKED":
                assert "needs" in note, key
