"""S11 B13 (licence ledger, typed negatives, denial), S11 B6 (spine), S11 B1 and SB10-01 (registry, A10 rows)."""

import pytest
from genoarch_compounds_ext import defaults, licence, registry, spine, vocab
from genoarch_resources import Register
from genoarch_schema.runs import Denial

from .helpers import PACKAGE, load

SEED = PACKAGE.parent / "genoarch_resources" / "seed" / "L02A_data_resources.tsv"


@pytest.fixture(scope="module")
def register():
    if not SEED.exists():
        pytest.skip("the seed register is not part of this checkout")
    return Register.from_files([SEED], strict=False)


def test_ledger_takes_the_class_from_the_register(register):
    rows = {r.source: r for r in licence.licence_ledger(register)}
    assert rows["drugs_fda"].effective_class == "B" and "A" in rows["drugs_fda"].spec_letters and not rows["drugs_fda"].agrees  # VER16-17
    assert rows["pubchem"].effective_class == "U" and rows["pubchem"].lane == "restricted"  # TH08: U fails closed
    assert rows["drugcentral"].looser_than_spec and rows["drugcentral"].effective_class == "C"
    assert rows["chembl"].effective_class == "C" and rows["chembl"].lane == "share_alike"
    assert licence.effective_class(register, "not_a_source") == "U"
    assert all(r.as_dict()["register_id"].startswith("L02A-") for r in rows.values())


def test_ledger_with_a_missing_row_fails_closed():
    class Empty:
        def get(self, _id):
            return None

    assert {r.effective_class for r in licence.licence_ledger(Empty())} == {"U"}


def test_lanes_and_watermark():
    assert licence.lane_states()["share_alike"] == "OFF_LICENCE"
    assert licence.lane_states(defaults.Settings(share_alike_panel=True))["share_alike"] == "RAN"
    assert licence.lane_states(errored=["open"])["open"] == "ERROR"
    with pytest.raises(ValueError):
        licence.lane_states(errored=["nonsense"])
    assert licence.taint(["A", "C"]) and not licence.taint(["A", "B"])
    assert licence.watermark(["C"]) and licence.watermark(["A"]) is None
    assert (
        licence.bindingdb_row_class("chembl_derived", False) == "C"
        and licence.bindingdb_row_class("curated", False) == "B"
        and licence.bindingdb_row_class(None, False) == "D"
    )


def test_typed_negatives_never_read_an_error_as_absence():
    """VER16-03: with rows from another lane, an errored lane still adds its own NOT_ASSESSED_ERROR negative."""
    states = licence.lane_states(errored=["open"])
    rows = licence.typed_negatives(kept_rows=2, states=states, resources=["open_targets"], as_of=None)
    assert rows[0].status == "PRESENT" and [r.claim for r in rows[1:]] == ["no_measured_actives_open"] and rows[1].status == "NOT_ASSESSED_ERROR"
    assert licence.typed_negatives(kept_rows=0, states=states, resources=[], as_of=None)[0].status == "NOT_ASSESSED_ERROR"
    assert licence.typed_negatives(kept_rows=0, states=licence.lane_states(), resources=[], as_of=None)[0].status == "NOT_ASSESSED_LICENCE"
    on = licence.lane_states(defaults.Settings(share_alike_panel=True))
    assert licence.typed_negatives(kept_rows=0, states=on, resources=[], as_of=None)[0].status == "CONFIRMED_ABSENT"


def test_licence_forbids_is_a_denial_not_an_abstention_reason():
    """VER16-07: the code is a Denial code (SF6 section 4.1); it names the one closed kind that would resolve it."""
    denial = licence.licence_denial("chembl")
    assert isinstance(denial, Denial) and denial.code == "licence_forbids" and [r.action for r in denial.resolves_with] == ["source_enabled"]
    # SB10 section 5 lists `licence_forbids` in the A10-reason column of NOT_ASSESSED_LICENCE; SF6 section 4.1, TH14 and VER16-07 make it a Denial code.
    # The mapping keeps the spec's word as data only (README, spec conflicts); the record that this package builds for a closed lane is the Denial above.
    assert vocab.A10_REASON_12["NOT_ASSESSED_LICENCE"] == "licence_forbids"


RECORDS = [
    {"molecule_chembl": "SYN-CPD-0001", "parent_chembl": None, "pref_name": "SYNTHAMIDE", "max_phase": 4, "unii": "ABCDE12345", "applications": ["NDA000001"]},
    {
        "molecule_chembl": "SYN-CPD-0101",
        "parent_chembl": "SYN-CPD-0001",
        "pref_name": "SYNTHAMIDE SALT",
        "stage_word": "APPROVAL",
        "applications": ["ANDA000002"],
    },
    {"molecule_chembl": "SYN-CPD-0002", "parent_chembl": "SYN-CPD-0002", "pref_name": "FICTAZOL", "max_phase": 2},
]


def test_spine_collapses_salts_to_parents_and_never_reads_a_stage_word_as_status():
    rows = spine.build_spine(RECORDS)
    assert [r.parent_chembl for r in rows] == ["SYN-CPD-0001", "SYN-CPD-0002"]
    first = rows[0]
    assert (
        first.members == ("SYN-CPD-0001", "SYN-CPD-0101") and first.applications == ("ANDA000002", "NDA000001") and first.ignored_stage_words == ("APPROVAL",)
    )
    assert spine.normalise_compound_ids(["SYN-CPD-0101", "SYN-CPD-0001", "SYN-CPD-0002", "SYN-CPD-0777"], rows) == [
        "SYN-CPD-0001",
        "SYN-CPD-0002",
        "SYN-CPD-0777",
    ]
    assert spine.parent_map(rows)["SYN-CPD-0101"] == "SYN-CPD-0001"


def test_spine_refuses_cycles_and_conflicts_without_repeating_values():
    with pytest.raises(spine.SpineError) as err:
        spine.build_spine(
            [{"molecule_chembl": "SYN-CPD-0001", "parent_chembl": "SYN-CPD-0002"}, {"molecule_chembl": "SYN-CPD-0002", "parent_chembl": "SYN-CPD-0001"}]
        )
    assert err.value.code == "PARENT_CYCLE" and "SYN-CPD" not in str(err.value)
    with pytest.raises(spine.SpineError) as err:
        spine.build_spine(
            [{"molecule_chembl": "SYN-CPD-0001", "parent_chembl": "SYN-CPD-0002"}, {"molecule_chembl": "SYN-CPD-0001", "parent_chembl": "SYN-CPD-0003"}]
        )
    assert err.value.code == "PARENT_CONFLICT"


def test_spine_crosswalk_fills_gaps_and_says_so():
    rows = spine.build_spine(RECORDS, [{"parent_chembl": "SYN-CPD-0002", "unii": "ZYXWV98765", "applications": ["NDA000009"]}])
    assert rows[1].unii == "ZYXWV98765" and rows[1].via == ("crosswalk_fixture",) and rows[0].via == ()


def test_spine_hands_over_the_s14_compound_shape():
    ref = spine.to_s14_compound(spine.build_spine(RECORDS)[0])
    assert ref["chembl_id"] == "SYN-CPD-0001" and ref["names"] == ["SYNTHAMIDE"] and ref["role"] == "repurposing" and "NDA000001" in ref["application_numbers"]
    assert spine.to_s14_compound(spine.build_spine(RECORDS)[1])["names"] == ["FICTAZOL"]


def test_registry_spec_strings_equal_the_spec_template_file():
    spec = load("sb10_templates.json")
    flat = {}
    for section in ("notices", "messages", "statements", "gap_sources", "gap_reasons", "direction_text"):
        for name, text in spec[section].items():
            flat[f"{section}.{name}"] = text
    flat["gap_row"] = spec["gap_row"]
    from genoarch_compounds import templates as base_templates

    matched = 0
    for key, text in flat.items():
        if key not in registry.TEMPLATES:
            assert base_templates.TEMPLATES[key] == text, key  # the 11e strings belong to `genoarch_compounds`, not to this registry
            continue
        assert registry.TEMPLATES[key] == text, key
        matched += 1
    assert matched >= 25
    assert registry.TEMPLATES["notices.s14"] == spec["s14_notice"]


def test_registry_digests_are_stable_and_every_entry_names_its_provenance():
    assert registry.registry_digest() == registry.registry_digest() and len(registry.template_digests()) == len(registry.TEMPLATES)
    assert {p for _t, p in registry._ENTRIES.values()} == {registry.SPEC, registry.PROPOSED}


def test_registry_render_is_strict():
    with pytest.raises(Exception):
        registry.render("gap_row", source="x")  # a missing placeholder
    with pytest.raises(Exception):
        registry.render("gap_row", source="x", reason="y", extra="z")  # a stray value


def test_abstention_messages_match_their_templates():
    item = registry.abstention12("NOT_ASSESSED_LICENCE", "target")
    assert item["code"] == "NOT_ASSESSED_LICENCE" and registry.message_matches(item["message"], "NOT_ASSESSED_LICENCE")
    assert not registry.message_matches(item["message"] + " Act now.", "NOT_ASSESSED_LICENCE")
    assert [r["action"] for r in item["resolves_with"]] == ["source_enabled"]


def test_a10_entries_drop_ctgov_and_stay_proposals():
    rows = registry.a10_stage_entries()
    stage11 = next(r for r in rows if r["stage"] == vocab.STAGE_S11_A10)
    assert "ctgov" not in stage11["resources"] and stage11["dropped_resources"] == ["ctgov"] and registry.DROPPED_RESOURCES[vocab.STAGE_S11_A10] == ("ctgov",)
    assert {r["stage"] for r in rows} == {vocab.STAGE_S11_A10, vocab.STAGE_REPORTS, vocab.STAGE_PROFILE, vocab.STAGE_EXPOSURE}
    assert all(r.get("status") == "PROPOSED" for r in rows)
