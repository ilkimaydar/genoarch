"""SB9-02: the hook around an output guard. The guard here is the stand-in; the production F2b is not built.
The hook takes any object with the two methods."""

from __future__ import annotations

from genoarch_target.lint import lint_text
from genoarch_target_sub_ext import f2b_hook
from genoarch_target_sub_ext.f2b_hook import STAND_IN, TextRegister, apply_lint_refusal, hook_report, refusal_event, review_due
from genoarch_target_sub_ext.settings import DEFAULT_SETTINGS


class RefuseEverything:
    """A guard with the two methods and nothing else: proves the hook is not tied to the stand-in."""

    name = "test guard that refuses everything"

    def text_hits(self, text):
        return ["any"]

    def tree_hits(self, tree, *, class_mode_block=False):
        return [("/", "any")]


def test_the_register_holds_the_24_sb9_texts_and_the_s09_abstention_template_and_none_fails():
    register = TextRegister.from_templates()
    assert len(register.items()) == 25 and register.check() == []
    assert len(register.register_digest()) == 40 or len(register.register_digest()) == 64


def test_the_register_digest_changes_when_one_text_changes():
    first, second = TextRegister.from_templates(), TextRegister.from_templates()
    second.add("EXTRA", "flag", "row", "A neutral extra text.")
    assert first.register_digest() != second.register_digest()


def test_a_guard_that_refuses_everything_fails_every_registered_text():
    register = TextRegister.from_templates()
    assert len(register.check(RefuseEverything())) == 25


def test_the_stand_in_is_named_as_a_stand_in_and_is_not_the_production_guard():
    rep = hook_report()
    assert "not F2b" in STAND_IN.name and rep["guard_is_production_f2b"] is False


def test_every_registered_text_fails_when_a_planted_phrase_is_added_and_the_clean_text_passes():
    rep = f2b_hook.mutation_report(TextRegister.from_templates().texts())
    assert rep["texts"] == 25 and rep["planted_caught"] == 25 and rep["missed_ids"] == [] and rep["clean_texts_failing"] == []


def test_the_seeded_unsafe_wording_is_caught_and_the_neutral_wording_is_not():
    rep = f2b_hook.seeded_report()
    assert rep["seeded"] == rep["seeded_caught"] == 11 and rep["neutral"] == 4 and rep["neutral_refused"] == 0
    assert all(lint_text(text) for text in f2b_hook.SEEDED_UNSAFE) and not any(lint_text(text) for text in f2b_hook.NEUTRAL)


def test_a_failing_text_is_removed_with_one_flag_and_one_event_and_the_clean_text_stays():
    outcome = apply_lint_refusal(
        {"OK": "The criteria table is dated 2026-06-01.", "BAD": "Short text." + f2b_hook.PLANTS[0]}, run_ref="SYNTH-RUN-0007", run_utc="2026-12-20T00:00:00Z"
    )
    assert outcome.removed_ids == ["BAD"] and outcome.flags == ["S09C-REFUSE-LINT"]
    (event,) = outcome.events
    assert event["code"] == "S09C-REFUSE-LINT" and event["text_id"] == "BAD" and event["run_ref"] == "SYNTH-RUN-0007" and event["at"] == "2026-12-20T00:00:00Z"
    assert "BAD" not in outcome.kept and "OK" in outcome.kept


def test_nothing_is_flagged_when_nothing_fails():
    outcome = apply_lint_refusal({"OK": "No functional result is on file."})
    assert outcome.removed_ids == [] and outcome.flags == [] and outcome.events == []


def test_review_is_due_after_five_refusals_in_seven_days_and_not_before():
    five = [refusal_event("S09C-REFUSE-LINT", "SYNTH-RUN-0001", f"2026-12-{day:02d}T00:00:00Z", f"T{day}") for day in (20, 21, 22, 23, 24)]
    assert review_due(five, "2026-12-25") is True
    assert review_due(five[:4], "2026-12-25") is False
    spread = [refusal_event("S09C-REFUSE-LINT", "SYNTH-RUN-0001", f"2026-11-{day:02d}T00:00:00Z", f"T{day}") for day in (1, 5, 9, 13, 17)]
    assert review_due(spread, "2026-12-25") is False


def test_the_blocked_keys_and_the_tree_scan_find_a_planted_forbidden_key():
    keys = f2b_hook.blocked_keys()
    assert "dose" in keys and "guide" in keys
    assert f2b_hook.scan_tree({"outer": [{"dose": "x"}]}) and f2b_hook.scan_tree({"outer": {"fine": "ok"}}) == []


def test_wording_state_follows_od_013():
    assert hook_report()["wording_state"] == "unreviewed"
    assert hook_report(settings=DEFAULT_SETTINGS.with_values(od_013_review_recorded=True))["wording_state"] == "review_recorded"
