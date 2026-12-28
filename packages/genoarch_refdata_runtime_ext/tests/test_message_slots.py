"""VER20-07, second sentence (FIX06-T06): the message builders of texts.py never put a value that is not one plain token into the package's own sentence.

The callers were traced: `asof._abstention` and `asof.resolve` (registry and request values) and `pins.replay_readiness` (the pins of a stored run). A resource
id, a release id, an as-of date, an earliest release date and a digest each have a fixed shape; a value outside it is replaced by a fixed placeholder that
repeats nothing. A caller that needs the value can log its digest. The builders `abstained_message`, `denied_message` and `failed_message` have no caller
in the package and take phrases, so they are not changed here.
"""

import pytest
from genoarch_refdata_runtime_ext import texts

CANARY = "CANARYQZ7"
NOT_AN_ID = "(not a resource id)"
NOT_A_RELEASE_ID = "(not a release id)"
NOT_A_DATE = "(not a date)"
NOT_A_DIGEST = "(not a digest)"
FREE = "take 5 mg daily " + CANARY
SHA = "ab" * 32


def test_a_plain_message_is_unchanged_for_plain_values():
    text = texts.no_snapshot_message("2026-12-25", "hpo.ontology", "on_or_before", earliest="2026-10-01", reason="no_release_before_asof")
    assert text.startswith("This run cannot be reproduced as of 2026-12-25: no release of hpo.ontology dated on or before that day is held")
    assert "The earliest held release is dated 2026-10-01;" in text and "released before it" in text
    replay = texts.replay_impossible_message("clinvar.monthly", "2026-11", SHA)
    assert "clinvar.monthly release 2026-11 is no longer available" in replay and "starts " + SHA[:12] + "," in replay


@pytest.mark.parametrize("resource", [FREE, CANARY + " with a space", "x" * 65, "", "a/b " + CANARY])
def test_no_snapshot_message_never_repeats_a_resource_that_is_not_an_id(resource):
    for kwargs in ({}, {"earliest": "2026-10-01"}, {"reason": "unregistered_resource"}):
        text = texts.no_snapshot_message("2026-12-25", resource, "strictly_before", **kwargs)
        assert CANARY not in text and "mg daily" not in text and NOT_AN_ID in text


@pytest.mark.parametrize("asof", [FREE, CANARY, "2026-13-45", "20261225", ""])
def test_no_snapshot_message_never_repeats_an_as_of_text_that_is_not_a_date(asof):
    text = texts.no_snapshot_message(asof, "hpo.ontology", "on_or_before", earliest="2026-10-01")
    assert CANARY not in text and "mg daily" not in text and NOT_A_DATE in text


@pytest.mark.parametrize("earliest", [FREE, CANARY, "2026-13-45", ""])
def test_no_snapshot_message_never_repeats_an_earliest_date_that_is_not_a_date(earliest):
    text = texts.no_snapshot_message("2026-12-25", "hpo.ontology", "on_or_before", earliest=earliest)
    assert CANARY not in text and "mg daily" not in text and NOT_A_DATE in text


@pytest.mark.parametrize(
    ("resource", "release", "placeholders"),
    [
        (FREE, "2026-11", [NOT_AN_ID]),
        ("clinvar.monthly", FREE, [NOT_A_RELEASE_ID]),
        (CANARY + " x", CANARY + " y", [NOT_AN_ID, NOT_A_RELEASE_ID]),
        ("", "", [NOT_AN_ID, NOT_A_RELEASE_ID]),
    ],
)
def test_replay_impossible_message_never_repeats_a_resource_or_release_that_is_not_an_id(resource, release, placeholders):
    text = texts.replay_impossible_message(resource, release, SHA)
    assert CANARY not in text and "mg daily" not in text and all(p in text for p in placeholders)


@pytest.mark.parametrize("sha", [FREE, CANARY, "AB" * 32, "ab" * 31, ""])
def test_replay_impossible_message_never_repeats_a_digest_that_is_not_64_lower_case_hex(sha):
    text = texts.replay_impossible_message("clinvar.monthly", "2026-11", sha)
    assert CANARY not in text and "mg daily" not in text and NOT_A_DIGEST in text


def test_the_resolver_and_the_replay_check_use_the_same_placeholder_for_a_resource_that_is_not_an_id():
    from genoarch_refdata_runtime_ext import asof

    assert asof.NOT_AN_ID == texts.NOT_AN_ID == NOT_AN_ID
