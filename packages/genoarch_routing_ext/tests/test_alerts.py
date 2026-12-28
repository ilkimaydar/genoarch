"""S08 task 10: notices, the look budget and the weekly digest (delivery is not built)."""

from __future__ import annotations

import pytest
from genoarch_routing import LookBudget
from genoarch_routing.common import RoutingError, verify_hash
from genoarch_routing_ext import AlertPolicy
from genoarch_routing_ext import alerts as A
from genoarch_routing_ext.common_ext import wording_findings

PREV_ABSTAIN = {"status": "ABSTAINED", "answer": None}
NEW_ANSWER = {"status": "ANSWERED", "answer": "plausible"}


def look(**changes):
    kw = dict(case_ref="cr_synth0001", prev=PREV_ABSTAIN, new=NEW_ANSWER, rule_passed=True)
    kw.update(changes)
    return A.run_look(kw.pop("budget", LookBudget(0.05, 36)), **kw)


def test_an_alert_fires_once_and_spends_one_look():
    out = look()
    assert out["status"] == "ANSWERED" and verify_hash(out)
    assert out["alert"]["fire"] is True and out["alert"]["event"] == "abstain_to_answer"
    assert out["budget"]["used"] == 1 and out["budget"]["remaining"] == 35
    (notice,) = out["notices"]
    assert notice["recipient"] == "account_holder" and notice["automated"] is True and notice["prominence"] == "high" and notice["sent"] is False
    assert notice["label"] == A.AUTOMATED_LABEL and notice["link"] == A.LINK_PLACEHOLDER and wording_findings(out["notices"]) == []


def test_no_transition_or_a_failed_rule_gives_no_notice_but_still_spends_a_look():
    assert look(prev=NEW_ANSWER, new=NEW_ANSWER)["notices"] == []
    quiet = look(rule_passed=False)
    assert quiet["notices"] == [] and quiet["budget"]["used"] == 1


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"integrity": "mismatch"}, "integrity_mismatch"),
        ({"undatable": ["clinvar"]}, "undatable_resource"),
        ({"budget": LookBudget(0.05, 2, 2)}, "look_budget_spent"),
    ],
)
def test_a_withheld_alert_gives_a_paused_notice_never_silence(changes, reason):
    out = look(**changes)
    assert out["status"] == "ABSTAINED" and out["abstention"]["reason"] == reason
    (notice,) = out["notices"]
    assert notice["kind"] == "watch_paused" and A.PAUSE_REASONS[reason] in notice["text"] and notice["text"].startswith("Watch paused")
    assert wording_findings(out) == []


def test_the_spent_budget_names_who_resolves_it_and_spends_nothing_more():
    out = look(budget=LookBudget(0.05, 2, 2))
    assert out["abstention"]["resolves_with"] == "renew_watch" and out["budget"]["remaining"] == 0 and out["budget"]["used"] == 2


def test_email_channel_writes_a_draft_with_placeholders_and_sends_nothing():
    out = look(policy=AlertPolicy(channel="email"))
    notice = out["notices"][0]
    assert notice["channel"] == "email" and notice["sent"] is False
    draft = notice["email_draft"]
    assert draft["to"] == A.ADDRESS_PLACEHOLDER and draft["provider"] is None and "@" not in str(draft)
    assert "email_draft" not in look()["notices"][0] and out["output_hash"] != look()["output_hash"]
    assert out["default_assumed"][0]["decision_ids"] == ["NO_ID_S08_10_EMAIL_PROVIDER_DPA"]


def test_notices_name_nothing_about_the_case():
    text = " ".join(str(look()["notices"][0][key]) for key in ("text", "label", "link"))
    for word in ("gene", "variant", "SYNTH", "HP:"):
        assert word not in text


def test_a_notice_kind_must_be_known():
    with pytest.raises(RoutingError):
        A.make_notice("cr_1", "unknown_kind")
    with pytest.raises(RoutingError):
        A.make_notice("cr_1", "watch_paused", reason="other")


def test_the_digest_batches_logged_events_per_case_and_iso_week():
    events = [
        {"case_id": "SYN-0001", "kind": "phenotype_update", "observed_on": "2026-12-21"},
        {"case_id": "SYN-0001", "kind": "reclassification", "observed_on": "2026-12-22"},
        {"case_id": "SYN-0001", "kind": "phenotype_update", "observed_on": "2026-12-28"},
    ]
    notices = A.digest_notices(events, case_refs={"SYN-0001": "cr_synth0001"})
    assert [n["iso_week"] for n in notices] == ["2026-W52", "2026-W53"]
    assert notices[0]["counts"] == {"phenotype_update": 1, "reclassification": 1} and all(n["sent"] is False and n["kind"] == "weekly_digest" for n in notices)
    assert "SYN-0001" not in str(notices)
