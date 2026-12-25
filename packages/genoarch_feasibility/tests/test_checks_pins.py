"""Two rules of the note checks that the earlier tests left open (found by flipping one operator at a time in a scratch copy of `checks.py`).

Both follow the spec's reference note builder (`S18_examples/s18_note.py`): a note that no row fits keeps the genome editing line, and the no-tissue
abstention is decided before the no-row finding. SYNTHETIC data only.
"""

from __future__ import annotations

import copy

from genoarch_feasibility.checks import n04_fixed_lines, n08_upstream_abstention_carried

from .helpers import example_target, one_target_request, run_target


def test_n04_catches_a_missing_genome_editing_line_on_a_note_that_no_row_fits(notes):
    note = copy.deepcopy(notes["T4"])
    assert note["screen_state"] == "NOT_OFFERED" and "genome_editing_not_assessed" in note["fixed"] and n04_fixed_lines(note, None) == []
    note["fixed"] = [name for name in note["fixed"] if name != "genome_editing_not_assessed"]
    found = n04_fixed_lines(note, None)
    assert [(item.code, item.rule, item.path) for item in found] == [("N04", "R5", "/fixed")]


def test_n08_accepts_the_no_tissue_abstention_when_s09_also_found_no_fitting_row(bundle):
    raw = example_target(bundle, "T4")
    assert raw["s09"]["decision"] == "no_modality_fit"
    raw["tissues"] = []
    note, _, source = run_target(bundle, raw)
    target = one_target_request(raw, bundle["request"]).targets[0]
    assert (note["screen_state"], note["abstentions"][0]["code"]) == ("ABSTAINED", "NO_TISSUE") and source.calls == []
    assert n08_upstream_abstention_carried(note, target) == []
