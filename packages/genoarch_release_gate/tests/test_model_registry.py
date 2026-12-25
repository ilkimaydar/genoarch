"""The model and index registry (task 10): versions, aliases, promotion rules, rollback, the event log and the licence row."""

from __future__ import annotations

import pytest
from genoarch_qa.models import GoldenDiff
from genoarch_release_gate import (
    FIRST_ENTRY_NAME,
    GateSettings,
    GoldenAcceptance,
    LicenceRow,
    Lineage,
    ModelRegistry,
    RegistryError,
    seed_first_entry,
)
from genoarch_release_gate.model_registry import REFUSAL_CODES, refusal_codes_seen

from ._helpers import toy_cases, toy_record

SHA = ["%040x" % n for n in (1, 2, 3, 4)]
GOOD = GoldenAcceptance(GoldenDiff(identical=3, changed_attributed=0, changed_unattributed=0))
APPROVED = GoldenAcceptance(GoldenDiff(identical=3, changed_attributed=1, changed_unattributed=0), ("owner", "second-reviewer"))
RECORD = toy_record()


def licence(cls="OPEN_CC_BY"):
    return LicenceRow(resource_id="L02B-SYNTH-01", licence_class=cls, note="synthetic fixture row")


def lineage(record_id="TOY-001"):
    return Lineage(evaluation_run_id="EVAL-RUN-001", leakage_record_id=record_id)


def fresh(n=2):
    reg = ModelRegistry()
    for i in range(n):
        reg.register("idx", SHA[i], licence(), lineage(), "2026-12-25")
    return reg


def code_of(call):
    with pytest.raises(RegistryError) as info:
        call()
    assert info.value.code in REFUSAL_CODES
    return info.value.code


def test_register_gives_versions_and_the_candidate_alias():
    reg = fresh(2)
    assert [v.version for v in reg.versions("idx")] == [1, 2] and reg.alias("idx", "candidate") == 2 and reg.alias("idx", "current") is None
    assert reg.versions("idx")[0].licence.status == "UNVERIFIED" and reg.versions("idx")[0].licence.source == "fixture"


@pytest.mark.parametrize("sha", ["main", "v1.0", "HEAD", "0123", "G" * 40, "A" * 40, ("%040x" % 1)[:-1] + "Z", "f" * 41])
def test_a_revision_must_be_a_40_hex_sha_never_a_name(sha):
    reg = ModelRegistry()
    assert code_of(lambda: reg.register("idx", sha, licence(), lineage(), "2026-12-25")) == "REVISION_NOT_PINNED" and not reg.versions("idx")


def test_a_duplicate_revision_and_a_bad_date_are_refused():
    reg = fresh(1)
    assert code_of(lambda: reg.register("idx", SHA[0], licence(), lineage(), "2026-12-26")) == "DUPLICATE_REVISION"
    assert code_of(lambda: reg.register("idx", SHA[3], licence(), lineage(), "yesterday")) == "REVISION_NOT_PINNED"


def test_the_licence_row_takes_only_register_classes_and_stays_unverified():
    with pytest.raises(ValueError):
        LicenceRow(resource_id="L02B-X", licence_class="FREE")
    with pytest.raises(ValueError):
        LicenceRow(resource_id="L02B-X", licence_class="OPEN_CC0", status="VERIFIED")  # type: ignore[arg-type]
    assert [LicenceRow(resource_id="L", licence_class=c).platform_class for c in ("OPEN_CC0", "OPEN_CC_BY", "OPEN_SHAREALIKE", "PAID", "UNKNOWN")] == [
        "A",
        "B",
        "C",
        "D",
        "U",
    ]


def test_promotion_moves_current_and_deprecates_the_one_it_replaces():
    reg = fresh(2)
    first = reg.promote("idx", 2, GOOD, RECORD, "2026-12-25")
    assert (first.version, first.replaced, first.licence_status, first.label, first.decision_id) == (2, None, "UNVERIFIED", "DEFAULT_ASSUMED", "D-SL10-3")
    reg.register("idx", SHA[2], licence(), lineage(), "2026-12-26")
    second = reg.promote("idx", 3, GOOD, RECORD, "2026-12-26")
    assert second.replaced == 2 and reg.alias("idx", "current") == 3 and reg.alias("idx", "deprecated") == 2 and reg.alias("idx", "candidate") is None


def test_only_the_candidate_can_be_promoted_and_names_must_exist():
    reg = fresh(2)
    assert code_of(lambda: reg.promote("idx", 1, GOOD, RECORD, "2026-12-25")) == "NOT_CANDIDATE"
    assert code_of(lambda: reg.promote("idx", 9, GOOD, RECORD, "2026-12-25")) == "UNKNOWN_VERSION"
    assert code_of(lambda: reg.promote("nope", 1, GOOD, RECORD, "2026-12-25")) == "UNKNOWN_MODEL"
    assert code_of(lambda: reg.rollback("nope", "2026-12-25")) == "UNKNOWN_MODEL"


@pytest.mark.parametrize(
    "diff", [GoldenDiff(identical=2, changed_attributed=0, changed_unattributed=1), GoldenDiff(identical=0, changed_attributed=0, changed_unattributed=0)]
)
def test_an_unattributed_or_empty_golden_diff_is_not_accepted(diff):
    assert code_of(lambda: fresh(1).promote("idx", 1, GoldenAcceptance(diff, ("owner", "second-reviewer")), RECORD, "2026-12-25")) == "GOLDEN_NOT_ACCEPTED"


def test_attributed_changes_need_the_approvals_and_another_setting_changes_it():
    one = GoldenAcceptance(APPROVED.diff, ("owner",))
    assert code_of(lambda: fresh(1).promote("idx", 1, one, RECORD, "2026-12-25")) == "SNAPSHOT_UNAPPROVED"
    assert code_of(lambda: fresh(1).promote("idx", 1, GoldenAcceptance(APPROVED.diff), RECORD, "2026-12-25")) == "SNAPSHOT_UNAPPROVED"
    relaxed = ModelRegistry(GateSettings(min_approvers=1))
    relaxed.register("idx", SHA[0], licence(), lineage(), "2026-12-25")
    assert relaxed.promote("idx", 1, one, RECORD, "2026-12-25").version == 1
    assert fresh(1).promote("idx", 1, APPROVED, RECORD, "2026-12-25").version == 1


def test_an_unstratified_leakage_record_and_a_wrong_lineage_are_refused():
    from genoarch_release_gate import build_leakage_record, declared_from

    cases, index = toy_cases()
    bare = build_leakage_record("TOY-001", declared_from({}, None, None, None), cases, index, [])
    assert code_of(lambda: fresh(1).promote("idx", 1, GOOD, bare, "2026-12-25")) == "LEAKAGE_UNSTRATIFIED"
    other = ModelRegistry()
    other.register("idx", SHA[0], licence(), lineage("OTHER-RECORD"), "2026-12-25")
    assert code_of(lambda: other.promote("idx", 1, GOOD, RECORD, "2026-12-25")) == "LINEAGE_MISMATCH"
    none = ModelRegistry()
    none.register("idx", SHA[0], licence(), Lineage(evaluation_run_id="EVAL-RUN-001"), "2026-12-25")
    assert code_of(lambda: none.promote("idx", 1, GOOD, RECORD, "2026-12-25")) == "LINEAGE_MISMATCH"


def test_an_unresolved_licence_class_fails_closed_and_leaves_the_aliases_alone():
    reg = ModelRegistry()
    reg.register("idx", SHA[0], licence("UNKNOWN"), lineage(), "2026-12-25")
    assert code_of(lambda: reg.promote("idx", 1, GOOD, RECORD, "2026-12-25")) == "LICENCE_UNRESOLVED"
    assert reg.alias("idx", "current") is None and reg.alias("idx", "candidate") == 1


def test_rollback_moves_the_alias_back_and_swaps_deprecated():
    reg = fresh(2)
    reg.promote("idx", 2, GOOD, RECORD, "2026-12-25")
    reg.register("idx", SHA[2], licence(), lineage(), "2026-12-26")
    reg.promote("idx", 3, GOOD, RECORD, "2026-12-26")
    assert reg.rollback("idx", "2026-12-27") == 2
    assert (reg.alias("idx", "current"), reg.alias("idx", "deprecated")) == (2, 3)
    assert code_of(lambda: reg.rollback("idx", "2026-12-28")) == "NOTHING_TO_ROLL_BACK"
    assert code_of(lambda: fresh(1).rollback("idx", "2026-12-28")) == "NOTHING_TO_ROLL_BACK"


def test_the_first_entry_is_the_calibration_index_and_only_the_first():
    reg = ModelRegistry()
    version = seed_first_entry(reg, SHA[0], licence(), "EVAL-RUN-001", "2026-12-25", "TOY-001")
    assert version.name == FIRST_ENTRY_NAME == "genoarch_calibration_index" and version.version == 1
    assert code_of(lambda: seed_first_entry(reg, SHA[1], licence(), "EVAL-RUN-002", "2026-12-26")) == "NOT_FIRST_ENTRY"


def test_every_action_and_every_refusal_is_in_the_append_only_log():
    reg = fresh(1)
    code_of(lambda: reg.promote("idx", 1, GoldenAcceptance(GoldenDiff(identical=0, changed_attributed=0, changed_unattributed=1)), RECORD, "2026-12-25"))
    reg.promote("idx", 1, GOOD, RECORD, "2026-12-25")
    kinds = [e["kind"] for e in reg.events]
    assert kinds == ["register", "refusal", "promote"] and [e["seq"] for e in reg.events] == [1, 2, 3]
    assert refusal_codes_seen(reg.events) == ["GOLDEN_NOT_ACCEPTED"]
    reg.events[0]["kind"] = "tampered"  # the tuple holds copies
    assert reg.events[0]["kind"] == "register"


def test_the_snapshot_digest_is_stable_and_changes_with_every_action():
    a, b = fresh(2), fresh(2)
    assert a.registry_digest() == b.registry_digest() and len(a.registry_digest()) == 64
    before = a.registry_digest()
    a.promote("idx", 2, GOOD, RECORD, "2026-12-25")
    assert a.registry_digest() != before and a.snapshot()["models"]["idx"]["aliases"] == {"current": 2}
    assert b.registry_digest() == before


def test_an_alias_name_is_checked():
    with pytest.raises(ValueError):
        fresh(1).alias("idx", "latest")
