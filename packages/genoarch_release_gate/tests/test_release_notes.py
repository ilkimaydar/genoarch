"""The release-note generator (task 6): layout, composition with the sibling's numbers section, lint, byte stability and wording."""

from __future__ import annotations

import re

import pytest
from genoarch_qa import GateVerdict, GoldenManifest, Measurement, NumbersRegister, evaluate, load_registry
from genoarch_qa.models import GoldenDiff
from genoarch_release_gate import EarlierRelease, GateSettings, NotesInput, lint_notes, render_release_notes
from genoarch_release_gate.release_notes import RUO_PLACEHOLDER

from ._helpers import FIXTURES, PINS, t1_case, toy_record

NOTICE = "APPROVED NOTICE (synthetic stand-in text, not the A9 wording)."
IDS = ("S01-A1", "S05-A2", "SL10-GOLDEN", "STEP-2a")


def verdict(measurements=(), diff=None, ids=IDS) -> GateVerdict:
    full = load_registry()
    sub = full.model_copy(update={"criteria": [c for c in full.criteria if c.criterion_id in set(ids)]})
    return evaluate(sub, "R1", "R1-test", PINS, list(measurements), diff or GoldenDiff(identical=1, changed_attributed=0, changed_unattributed=0))


def notes_input(v=None, **kw):
    base = dict(
        release_id="R1-test",
        date="2026-12-25",
        verdict=v or verdict(),
        pins_before={"hpo": "release A"},
        pins_after=PINS,
        ruo_notice=NOTICE,
        hpo_version="release B (synthetic)",
        hpo_date="2026-11-01",
        synthetic=True,
    )
    base.update(kw)
    return NotesInput(**base)


def headings(text):
    return re.findall(r"^## (.+)$", text, re.M)


def test_the_layout_follows_the_spec_example_file():
    spec = (FIXTURES / "release_notes_synthetic.md").read_text(encoding="utf-8")
    assert spec.startswith("SYNTHETIC, not a real person")
    mine = render_release_notes(notes_input())
    assert headings(mine) == headings(spec)
    assert mine.startswith("# Release notes: R1-test (SYNTHETIC EXAMPLE)\n") and mine.endswith("\n") and not mine.endswith("\n\n")


def test_the_same_input_gives_the_same_bytes():
    assert render_release_notes(notes_input()) == render_release_notes(notes_input())


def test_a_supplied_notice_passes_the_lint_and_the_placeholder_does_not():
    ok = notes_input()
    assert NOTICE in render_release_notes(ok) and lint_notes(render_release_notes(ok), ok) == []
    missing = notes_input(ruo_notice=None)
    text = render_release_notes(missing)
    assert RUO_PLACEHOLDER in text and [f.code for f in lint_notes(text, missing)] == ["RUO_NOTICE_UNSET"]


def test_other_research_use_wording_and_an_altered_hpo_date_are_found():
    inp = notes_input(changes={"Changed": ["For research purposes only, the HPO release 2020-01-01 is shown."]})
    codes = [f.code for f in lint_notes(render_release_notes(inp), inp)]
    assert "RUO_VARIANT" in codes and "HPO_ALTERED" in codes


def test_the_hpo_line_is_required_when_a_pin_is_given_and_absent_pins_are_said():
    inp = notes_input(hpo_version=None, hpo_date=None)
    assert "HPO release shown" not in render_release_notes(inp) and "HPO_PIN_UNSET" in [f.code for f in lint_notes(render_release_notes(inp), inp)]


def test_not_run_rows_carry_the_reason_code_and_what_resolves_it():
    inp = notes_input(verdict())
    section = render_release_notes(inp).split("## Not run")[1].split("## Pins")[0]
    assert "- S01-A1: reason code NOT_RUN. Resolved by: run the test for S01-A1." in section and "STEP-2a: reason code NOT_RUN" in section
    drift = verdict([Measurement(criterion_id="S05-A2", status="PASS", measured="x", pins={"hpo": "old"})])
    assert "- S05-A2: reason code PIN_DRIFT. Resolved by: re-measure S05-A2 on the candidate pins." in render_release_notes(notes_input(drift))


def test_a_long_not_run_list_is_cut_with_counts():
    ids = [c.criterion_id for c in load_registry().criteria if c.target == "R1"]
    text = render_release_notes(notes_input(verdict(ids=ids)), max_not_run=3)
    section = text.split("## Not run")[1].split("## Pins")[0]
    assert section.count("\n- ") == 4 and " more row(s) not run: " in section and "with NOT_RUN" in section


def test_the_plain_words_follow_the_verdict():
    abstained = render_release_notes(notes_input())
    assert "No release has been declared and the previous release stays current." in abstained and "candidate, not released" in abstained
    held = verdict([Measurement(criterion_id="S01-A1", status="FAIL", measured="x", pins=PINS)])
    text = render_release_notes(notes_input(held))
    assert "The gate holds this candidate: S01-A1" in text and "held by the gate" in text
    rows = [Measurement(criterion_id="S01-A1", status="PASS", measured="x", pins=PINS)]
    released = verdict(rows, ids=("S01-A1",))
    assert released.verdict == "RELEASE"
    text = render_release_notes(notes_input(released))
    assert "owner approval pending" in text and "owner decides whether to publish" in text and "- None." in text.split("## Not run")[1]


def test_fallback_rows_appear_under_changed_and_user_items_come_first():
    fb = verdict([Measurement(criterion_id="S01-A5", status="FALLBACK", measured=0.47, note="margin gate", pins=PINS)], ids=("S01-A5",))
    text = render_release_notes(notes_input(fb, changes={"Changed": ["First."]}))
    changed = text.split("## Changed")[1].split("## Deprecated")[0]
    assert changed.index("First.") < changed.index("S01-A5: the fallback ships (margin gate).")


def test_the_changed_section_has_one_line_for_each_changed_pin_and_none_for_the_others():
    text = render_release_notes(
        notes_input(pins_before={"hpo": "release A", "same": "1", "gone": "7"}, pins_after={"hpo": "release B", "same": "1", "new": "2"})
    )
    changed = text.split("## Changed")[1].split("## Deprecated")[0]
    assert "- Pin hpo: release A to release B." in changed
    assert "- Pin gone: removed (it was 7)." in changed and "- Pin new: added at 2." in changed
    assert "Pin same" not in changed
    assert changed.count("- Pin ") == 3


def test_no_pin_change_gives_no_pin_line_and_the_caller_lines_stay_first():
    text = render_release_notes(notes_input(pins_before=PINS, pins_after=PINS, changes={"Changed": ["First."]}))
    changed = text.split("## Changed")[1].split("## Deprecated")[0]
    assert "- Pin " not in changed and "- First." in changed
    moved = render_release_notes(notes_input(changes={"Changed": ["First."]}))
    section = moved.split("## Changed")[1].split("## Deprecated")[0]
    assert section.index("- First.") < section.index("- Pin hpo:")


def test_pins_table_lists_the_union_and_marks_absent_pins():
    text = render_release_notes(notes_input(pins_before={"gone": "1"}, pins_after={"new": "2"}))
    table = text.split("## Pins")[1].split("## Evaluation labels")[0]
    assert "| gone | 1 | (absent) |" in table and "| new | (absent) | 2 |" in table


def test_the_numbers_section_comes_from_the_sibling_and_gaps_are_listed():
    old = GoldenManifest.model_validate({"_label": "SYNTHETIC", "manifest_version": "1", "pins": {}, "tiers": {"T1": "x"}, "cases": [t1_case(value="D1")]})
    new = old.model_copy(update={"cases": [t1_case(value="D2")]})
    reg = NumbersRegister.model_validate(
        {
            "label": "SYNTHETIC",
            "entries": [
                {
                    "number_id": "N-1",
                    "description": "Top disease",
                    "case_id": "SYN-A",
                    "path": "disease",
                    "quoted_in": ["notes"],
                    "as_of_label": "latest release",
                },
                {
                    "number_id": "N-2",
                    "description": "Elsewhere",
                    "case_id": "SYN-ZZ",
                    "path": "disease",
                    "quoted_in": ["notes"],
                    "as_of_label": "latest release",
                },
            ],
        }
    )
    text = render_release_notes(notes_input(old_manifest=old, new_manifest=new, register=reg, causes={"SYN-A": "code"}))
    section = text.split("## Numbers that moved")[1].split("## Added")[0]
    assert "- Top disease moved from D1 to D2 (as-of label: latest release; cause: code); the old number may not be quoted." in section
    assert "Not compared (the case or field is missing from one manifest): N-2." in section and "1 registered number(s) moved" in text
    assert "No earlier manifest or register was supplied" in render_release_notes(notes_input()).split("## Added")[0]


def test_evaluation_labels_follow_the_leakage_record_and_the_d_sl10_4_setting():
    record = toy_record()
    allowed = render_release_notes(notes_input(leakage=record)).split("## Evaluation labels")[1]
    assert 'only as "latest-release, 37.5% own-source overlap"' in allowed and "DEFAULT_ASSUMED (D-SL10-4)" in allowed
    blocked = render_release_notes(notes_input(leakage=record), GateSettings(accuracy_before_e0b="block")).split("## Evaluation labels")[1]
    assert "No accuracy number may be quoted" in blocked and "37.5%" not in blocked
    assert "No leakage record was supplied" in render_release_notes(notes_input())


def test_earlier_releases_are_newest_first_and_yanked_ones_say_why():
    inp = notes_input(
        earlier=[
            EarlierRelease("R0", "2026-01-01"),
            EarlierRelease("R1-rc1", "2026-12-20", True, "changed without an attribution"),
            EarlierRelease("R1-rc0", "2026-12-01", True),
        ]
    )
    block = render_release_notes(inp).split("## Earlier releases")[1]
    lines = [ln for ln in block.splitlines() if ln.startswith("- ")]
    assert lines == ["- R1-rc1 (2026-12-20) [YANKED]. Reason: changed without an attribution", "- R1-rc0 (2026-12-01) [YANKED].", "- R0 (2026-01-01)"]
    assert "- None." in render_release_notes(notes_input()).split("## Earlier releases")[1]


def test_the_headline_pair_check_runs_on_the_notes():
    inp = notes_input(changes={"Changed": ["Step 1 disease top-1 is now 0.613 in the notes."]})
    assert any(f.code.startswith("HEADLINE") or "HEADLINE" in f.code or "headline" in f.code.lower() for f in lint_notes(render_release_notes(inp), inp))


def test_an_unknown_changelog_section_is_ignored_not_invented():
    text = render_release_notes(notes_input(changes={"Invented": ["x"]}))
    assert "Invented" not in text


@pytest.mark.parametrize("flag", [True, False])
def test_the_synthetic_line_follows_the_flag(flag):
    text = render_release_notes(notes_input(synthetic=flag))
    assert ("SYNTHETIC EXAMPLE" in text) is flag


@pytest.mark.parametrize(
    "line",
    [
        "Start the patient on a 50 mg daily dose and stop the current treatment",
        "Dose changed to 5 mcg",
        "This output is patient-ready",
        "Prescribe the medication",
    ],
)
def test_a_dose_or_a_treatment_instruction_in_the_notes_is_a_lint_finding(line):
    # VER20-59-4: before the fix lint_notes returned no finding for these lines.
    inp = notes_input()
    text = render_release_notes(inp) + "\n- " + line + "\n"
    assert "NOTES_DIRECTIVE" in [f.code for f in lint_notes(text, inp)]
    assert "NOTES_DIRECTIVE" not in [f.code for f in lint_notes(render_release_notes(inp), inp)]
