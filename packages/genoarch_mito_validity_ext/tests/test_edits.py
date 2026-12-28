"""SB3-06: proposed edits kept as data; the committed PATCH_NOTES.md equals the rendered text. SYNTHETIC data only."""

import re

import genoarch_mito_validity_ext as ext
import pytest
from genoarch_mito_validity_ext.edits import S05_VARIANT_ID_NOW, S05_VARIANT_ID_PROPOSED

from ._helpers import REPO


def test_edit_ids_are_unique_and_every_edit_is_a_proposal():
    ids = [e.edit_id for e in ext.EDITS]
    assert ids == sorted(set(ids)) and {e.status for e in ext.EDITS} == {"proposed_only"}
    assert all(e.target and e.anchor and e.change and e.why for e in ext.EDITS)


def test_the_committed_patch_notes_equal_the_rendered_text():
    path = REPO / "docs" / "impl" / "IMP63" / "PATCH_NOTES.md"
    if not path.exists():
        pytest.skip("PATCH_NOTES.md is not part of this checkout")
    assert path.read_text(encoding="utf-8") == ext.render_patch_notes()


def test_patch_notes_cite_the_finding_ids_and_the_id_mix_up():
    text = ext.render_patch_notes()
    for finding in ("VER12-012", "VER12-014", "VER12-015", "VER12-016", "VER12-017", "VER12-018", "VER12-019", "VER13-012", "VER16-01"):
        assert finding in text
    assert "VER12-009" in text and "IMP23" in text and "VER12-012" in text


def test_the_proposed_s05_pattern_is_a_superset_of_the_current_one():
    now, proposed = re.compile(S05_VARIANT_ID_NOW), re.compile(S05_VARIANT_ID_PROPOSED)
    for good in ("1-100-A-G", "X-5-C-T", "M-100-A-G", "22-1-A-C"):
        assert now.match(good) and proposed.match(good)
    assert not now.match("MT-3500-A-G") and proposed.match("MT-3500-A-G")
    for bad in ("MT-A-A-G", "MTX-1-A-G", "1-1-A", "chrM-1-A-G"):
        assert not proposed.match(bad)


def test_the_shipped_s05_pattern_still_refuses_chrm_ids():
    # probe of finding VER13-012: when the reconcile package is fixed, this test fails and edit E01 can be dropped
    base = pytest.importorskip("genoarch_reconcile._base", reason="the reconcile package is a sibling that may be absent from a bare checkout")
    from pydantic import TypeAdapter, ValidationError

    adapter = TypeAdapter(base.VariantId)
    adapter.validate_python("1-100-A-G")
    with pytest.raises(ValidationError):
        adapter.validate_python("MT-3500-A-G")


def test_render_is_deterministic_and_ends_with_a_newline():
    assert ext.render_patch_notes() == ext.render_patch_notes() and ext.render_patch_notes().endswith("\n")


def test_the_ver12_019_row_says_what_the_base_package_says_now():
    """VER28A-006: e4df97c changed the two base messages from 'recommended' to 'listed', so the old row (the base string is unchanged) is out of date."""
    from genoarch_mito_validity.mt_forms import validate_form

    row = next(d for d in ext.DEPENDENCIES if d.finding == "VER12-019")
    assert "unchanged" not in row.here and "'listed'" in row.here and "No such wording is emitted by this package" in row.here
    messages = validate_form("PP3", {"predictor": "APOGEE"}, "rRNA") + validate_form("PP3", {"predictor": "APOGEE"}, "tRNA")
    assert len(messages) == 2 and all("listed" in m and "recommended" not in m for m in messages), messages
