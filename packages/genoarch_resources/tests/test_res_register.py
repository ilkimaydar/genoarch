"""Tests for the Register: access, select, as-of, licence conflicts, owner actions, counts and loading from files."""

from datetime import date

import pytest
from genoarch_resources import (
    AmbiguousReleaseError,
    CommercialUse,
    Cost,
    DuplicateResourceError,
    IntendedUse,
    Kind,
    LicenceClass,
    OwnerActionKind,
    Register,
    RegisterValidationError,
    Rule,
    Severity,
    Status,
    UnknownResourceError,
    ValidationIssue,
)


@pytest.fixture
def rows(make_resource):
    open_row = dict(licence_class=LicenceClass.OPEN_CC_BY, cost=Cost.FREE, commercial_use=CommercialUse.YES, status=Status.VERIFIED_OPEN)
    return [
        make_resource(id="A-10", name="ten", **open_row),
        make_resource(id="A-2", name="two", **open_row),
        make_resource(id="B-1", name="reg", **{**open_row, "cost": Cost.FREE_REGISTRATION}),
        make_resource(id="C-1", name="cand", **{**open_row, "status": Status.CANDIDATE}),
        make_resource(id="D-1", name="rej", **{**open_row, "status": Status.REJECTED}),
        make_resource(
            id="E-1",
            name="nc",
            **{**open_row, "licence_class": LicenceClass.NONCOMMERCIAL_ONLY, "commercial_use": CommercialUse.NO, "cost": Cost.FREE_ACADEMIC},
        ),
        make_resource(id="F-1", name="unk", **{**open_row, "cost": Cost.UNKNOWN, "kind": Kind.SERVICE}),
        make_resource(
            id="G-1",
            name="res",
            **{
                **open_row,
                "status": Status.RESTRICTED_OWNER_ACTION,
                "licence_class": LicenceClass.RESTRICTED_DUA,
                "commercial_use": CommercialUse.NEEDS_LICENCE,
            },
        ),
    ]


@pytest.fixture
def register(rows):
    return Register.from_resources(rows)


def ids(found):
    return [r.id for r in found]


# access


def test_rows_are_in_natural_id_order(register):
    assert ids(register) == ["A-2", "A-10", "B-1", "C-1", "D-1", "E-1", "F-1", "G-1"]
    assert len(register) == 8 and "A-2" in register and "Z-9" not in register


def test_by_id_is_a_read_only_mapping(register):
    assert register.by_id["A-2"].name == "two"
    with pytest.raises(TypeError):
        register.by_id["A-2"] = None


def test_get_and_require(register):
    assert register.get("Z-9") is None
    assert register.require("A-2").id == "A-2"
    with pytest.raises(UnknownResourceError, match="Z-9"):
        register.require("Z-9")


def test_duplicate_ids_are_refused(make_resource):
    with pytest.raises(DuplicateResourceError):
        Register.from_resources([make_resource(id="A-1"), make_resource(id="A-1")])


# select


def test_select_leaves_out_candidates_and_rejected_by_default(register):
    assert ids(register.select()) == ["A-2", "A-10", "B-1", "E-1", "F-1", "G-1"]


def test_include_unverified_adds_candidates_but_never_rejected(register):
    assert "C-1" in ids(register.select(include_unverified=True))
    assert "D-1" not in ids(register.select(include_unverified=True))


def test_status_filter_is_explicit_and_can_reach_rejected(register):
    assert ids(register.select(status=[Status.REJECTED])) == ["D-1"]
    assert ids(register.select(status=[Status.CANDIDATE, Status.RESTRICTED_OWNER_ACTION])) == ["C-1", "G-1"]


def test_max_cost_free_keeps_only_known_free_rows(register):
    assert ids(register.select(max_cost=Cost.FREE)) == ["A-2", "A-10", "G-1"]


def test_max_cost_orders_the_ceiling_and_drops_unknown_costs(register):
    assert ids(register.select(max_cost=Cost.FREE_REGISTRATION)) == ["A-2", "A-10", "B-1", "G-1"]
    assert ids(register.select(max_cost=Cost.PAID)) == ["A-2", "A-10", "B-1", "E-1", "G-1"]
    assert "F-1" not in ids(register.select(max_cost=Cost.PAID))


def test_commercial_true_keeps_only_yes(register):
    assert ids(register.select(commercial=True)) == ["A-2", "A-10", "B-1", "F-1"]


def test_commercial_false_or_none_applies_no_filter(register):
    assert ids(register.select(commercial=False)) == ids(register.select()) == ids(register.select(commercial=None))


def test_kind_and_class_filters(register):
    assert ids(register.select(kind=Kind.SERVICE)) == ["F-1"]
    assert ids(register.select(licence_classes=[LicenceClass.NONCOMMERCIAL_ONLY, LicenceClass.RESTRICTED_DUA])) == ["E-1", "G-1"]


def test_the_queue_example_call_free_commercial_asof(make_resource):
    open_row = dict(licence_class=LicenceClass.OPEN_CC0, cost=Cost.FREE, commercial_use=CommercialUse.YES, status=Status.VERIFIED_OPEN)
    reg = Register.from_resources(
        [
            make_resource(id="S-1", series="s", release_date=date(2024, 1, 1), **open_row),
            make_resource(id="S-2", series="s", release_date=date(2025, 1, 1), **open_row),
            make_resource(id="T-1", release_date=date(2024, 6, 1), **{**open_row, "cost": Cost.PAID}),
        ]
    )
    assert ids(reg.select(asof=date(2025, 6, 1), max_cost=Cost.FREE, commercial=True)) == ["S-2"]


def test_asof_reduces_each_series_and_withholds_undated_rows(make_resource):
    open_row = dict(licence_class=LicenceClass.OPEN_CC0, cost=Cost.FREE, commercial_use=CommercialUse.YES, status=Status.VERIFIED_OPEN)
    reg = Register.from_resources(
        [
            make_resource(id="S-1", series="s", release_date=date(2024, 1, 1), **open_row),
            make_resource(id="S-2", series="s", release_date=date(2025, 1, 1), **open_row),
            make_resource(id="S-3", series="s", release_date=date(2026, 1, 1), **open_row),
            make_resource(id="U-1", **open_row),
            make_resource(id="L-1", release_date=date(2030, 1, 1), **open_row),
        ]
    )
    assert ids(reg.select(asof=date(2025, 6, 1))) == ["S-2"]
    assert ids(reg.select(asof=date(2025, 1, 1))) == ["S-2"]
    assert ids(reg.select(asof=date(2025, 1, 1), asof_rule="strictly_before")) == ["S-1"]
    assert ids(reg.select(asof=date(2023, 1, 1))) == []
    with pytest.raises(ValueError):
        reg.select(asof=date(2025, 1, 1), asof_rule="nearest")


def test_asof_never_falls_back_to_an_older_release_that_passes_the_filters(make_resource):
    open_row = dict(licence_class=LicenceClass.OPEN_CC0, cost=Cost.FREE, commercial_use=CommercialUse.YES)
    reg = Register.from_resources(
        [
            make_resource(id="S-1", series="s", release_date=date(2024, 1, 1), status=Status.VERIFIED_OPEN, **open_row),
            make_resource(id="S-2", series="s", release_date=date(2025, 1, 1), status=Status.CANDIDATE, **open_row),
        ]
    )
    assert ids(reg.select(asof=date(2026, 1, 1))) == []
    assert ids(reg.select(asof=date(2026, 1, 1), include_unverified=True)) == ["S-2"]


def test_asof_with_tied_newest_dates_raises(make_resource):
    reg = Register.from_resources(
        [make_resource(id="S-1", series="s", release_date=date(2025, 1, 1)), make_resource(id="S-2", series="s", release_date=date(2025, 1, 1))]
    )
    with pytest.raises(AmbiguousReleaseError):
        reg.select(asof=date(2026, 1, 1), include_unverified=True)


def test_series_filter(make_resource):
    reg = Register.from_resources([make_resource(id="S-1", series="s"), make_resource(id="T-1", series="t")])
    assert ids(reg.select(series="s", include_unverified=True)) == ["S-1"]


def test_releases_are_oldest_first_with_undated_last(make_resource):
    reg = Register.from_resources(
        [
            make_resource(id="S-3", series="s"),
            make_resource(id="S-2", series="s", release_date=date(2025, 1, 1)),
            make_resource(id="S-1", series="s", release_date=date(2024, 1, 1)),
            make_resource(id="T-1", series="t"),
        ]
    )
    assert ids(reg.releases("s")) == ["S-1", "S-2", "S-3"]
    assert reg.releases("none") == []


# conflicts


def test_licence_conflicts_for_a_stage(register):
    found = register.licence_conflicts(["A-2", "E-1", "NOPE-1"], IntendedUse.COMMERCIAL_SERVICE)
    assert [(c.resource_id, c.code) for c in found] == [("E-1", "COMMERCIAL_USE_BARRED"), ("NOPE-1", "UNREGISTERED_RESOURCE")]
    assert found[0].severity is Severity.BLOCK and found[1].source_row is None


def test_duplicates_in_the_stage_list_are_counted_once(register):
    assert len(register.licence_conflicts(["E-1", "E-1"], "COMMERCIAL_SERVICE")) == 1


def test_use_may_be_given_as_a_string_and_must_be_valid(register):
    assert register.licence_conflicts(["E-1"], "commercial service") == register.licence_conflicts(["E-1"], IntendedUse.COMMERCIAL_SERVICE)
    with pytest.raises(ValueError):
        register.licence_conflicts(["E-1"], "SELLING")


def test_a_single_string_instead_of_a_list_is_refused(register):
    with pytest.raises(TypeError):
        register.licence_conflicts("E-1", IntendedUse.RESEARCH)


def test_an_empty_stage_has_no_conflicts(register):
    assert register.licence_conflicts([], IntendedUse.COMMERCIAL_SERVICE) == []


def test_curated_rules_are_applied_and_inactive_rules_are_listed(make_resource):
    active = Rule("R-1", "X-1", frozenset({IntendedUse.RESEARCH}), Severity.NOTE, "CODE_X", "anchor text", "m")
    inactive = Rule("R-2", "X-9", frozenset(), Severity.BLOCK, "CODE_Y", "anchor text", "m")
    reg = Register.from_resources([make_resource(id="X-1", licence_class=LicenceClass.OPEN_CC0, status=Status.VERIFIED_OPEN)], rules=[active, inactive])
    assert [c.rule_id for c in reg.licence_conflicts(["X-1"], IntendedUse.RESEARCH)] == ["R-1"]
    assert reg.rules == (active,) and reg.inactive_rules == (inactive,)


# owner actions


def test_owner_actions_list_restricted_and_unresolved_candidate_rows(make_resource):
    reg = Register.from_resources(
        [
            make_resource(
                id="A-1",
                status=Status.RESTRICTED_OWNER_ACTION,
                licence_class=LicenceClass.RESTRICTED_DUA,
                landing_url="https://example.org/apply",
                evidence_note="note",
            ),
            make_resource(id="A-2", status=Status.CANDIDATE, licence_class=LicenceClass.UNKNOWN),
            make_resource(id="A-3", status=Status.CANDIDATE, licence_class=LicenceClass.OPEN_CC_BY),
            make_resource(id="A-4", status=Status.REJECTED),
            make_resource(id="A-5", status=Status.VERIFIED_OPEN, licence_class=LicenceClass.OPEN_CC0),
        ]
    )
    actions = reg.owner_actions()
    assert [(a.resource_id, a.kind) for a in actions] == [("A-1", OwnerActionKind.DECIDE_OR_AGREE), ("A-2", OwnerActionKind.READ_AND_RECORD_TERMS)]
    assert actions[0].landing_url == "https://example.org/apply" and actions[0].note == "note"
    assert "never accepts terms" in actions[0].reason
    assert "SF5 section 4.2" in actions[1].reason


def test_owner_actions_contain_data_only(register):
    for action in register.owner_actions():
        assert set(action.model_dump()) == {"resource_id", "name", "kind", "reason", "licence_class", "landing_url", "evidence_url", "note"}


# counts


def test_counts_list_every_class_status_and_kind(register):
    by_class = register.counts_by_licence_class()
    assert list(by_class) == [str(m) for m in LicenceClass] and sum(by_class.values()) == len(register)
    assert by_class["PAID"] == 0 and by_class["NONCOMMERCIAL_ONLY"] == 1
    assert register.counts_by_status() == {"VERIFIED_OPEN": 5, "CANDIDATE": 1, "RESTRICTED_OWNER_ACTION": 1, "REJECTED": 1}
    assert register.counts_by_kind() == {"data": 7, "model": 0, "service": 1}


# loading from files


def test_from_files_loads_several_files_and_remembers_sources(tmp_path, ds_table):
    one = ds_table.write(tmp_path / "one.tsv", [ds_table.row(dataset_id="A-1")])
    two = ds_table.write(tmp_path / "two.tsv", [ds_table.row(dataset_id="B-1"), ds_table.row(dataset_id="B-2")])
    reg = Register.from_files([one, two])
    assert ids(reg) == ["A-1", "B-1", "B-2"]
    assert [(s.file, s.rows, s.dialect) for s in reg.sources] == [("one.tsv", 1, "register"), ("two.tsv", 2, "register")]
    assert all(len(s.sha256) == 64 for s in reg.sources)


def test_from_files_strict_raises_one_error_listing_every_problem(tmp_path, ds_table):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(dataset_id="A-1", cost="CHEAP"), ds_table.row(dataset_id="A-2", status="DONE")])
    with pytest.raises(RegisterValidationError) as caught:
        Register.from_files([path])
    assert [(i.file, i.row, i.column) for i in caught.value.issues] == [("r.tsv", 2, "cost"), ("r.tsv", 3, "status")]
    assert "r.tsv:2:cost" in str(caught.value)


def test_from_files_lenient_keeps_valid_rows_and_exposes_the_problems(tmp_path, ds_table):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(dataset_id="A-1"), ds_table.row(dataset_id="A-2", cost="CHEAP")])
    reg = Register.from_files([path], strict=False)
    assert ids(reg) == ["A-1"] and [i.column for i in reg.issues] == ["cost"]


def test_warnings_do_not_stop_a_strict_load(tmp_path, ds_table):
    path = ds_table.write(tmp_path / "r.tsv", [ds_table.row(licence_class="UNKNOWN", status="VERIFIED_OPEN")])
    reg = Register.from_files([path])
    assert len(reg) == 1 and [i.severity for i in reg.issues] == ["warning"]


def test_the_same_id_in_two_files_is_an_error_naming_the_first_file(tmp_path, ds_table):
    one = ds_table.write(tmp_path / "one.tsv", [ds_table.row(dataset_id="A-1")])
    two = ds_table.write(tmp_path / "two.tsv", [ds_table.row(dataset_id="A-1")])
    with pytest.raises(RegisterValidationError) as caught:
        Register.from_files([one, two])
    (issue,) = caught.value.issues
    assert (issue.file, issue.row, issue.column) == ("two.tsv", 2, "id") and "one.tsv row 2" in issue.message


def test_a_missing_file_is_a_usage_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        Register.from_files([tmp_path / "absent.tsv"])


def test_a_rule_whose_anchor_left_its_row_fails_the_load(tmp_path, l02a_table):
    rows = l02a_table.write(tmp_path / "a.tsv", [l02a_table.row(id="L02A-01")])
    rules = tmp_path / "rules.tsv"
    rules.write_text(
        "rule_id\tsource_row\tintended_use\tseverity\tcode\tanchor\tmessage\nR-1\tL02A-01\tANY\tNOTE\tCODE_X\tphrase that is not there\tm\n",
        encoding="utf-8",
    )
    with pytest.raises(RegisterValidationError) as caught:
        Register.from_files([rows], rules_path=rules)
    assert caught.value.issues[0].column == "anchor"
    empty = tmp_path / "empty_rules.tsv"
    empty.write_text("rule_id\tsource_row\tintended_use\tseverity\tcode\tanchor\tmessage\n", encoding="utf-8")
    assert len(Register.from_files([rows], rules_path=empty)) == 1


def test_overrides_path_is_used_for_l02_rows(tmp_path, l02a_table):
    ov = tmp_path / "ov.tsv"
    ov.write_text(
        "resource_id\tverdict_when_written\tlicence_class\tcommercial_use\tkind\tstatus\tcost\tbasis\nL02A-77\tBLOCKER\tNONCOMMERCIAL_ONLY\t\t\t\t\tbecause\n",
        encoding="utf-8",
    )
    path = l02a_table.write(tmp_path / "a.tsv", [l02a_table.row(id="L02A-77", verdict="BLOCKER", commercial_use="NO")])
    reg = Register.from_files([path], overrides_path=ov)
    assert reg.require("L02A-77").licence_class is LicenceClass.NONCOMMERCIAL_ONLY


def test_resources_are_a_tuple_in_natural_id_order(make_resource):
    register = Register.from_resources([make_resource(id="T-10"), make_resource(id="T-2"), make_resource(id="T-1")])
    assert isinstance(register.resources, tuple)
    assert [r.id for r in register.resources] == ["T-1", "T-2", "T-10"]


def test_an_unusable_file_stops_a_strict_load_and_is_skipped_by_a_lenient_one(tmp_path, example_path):
    empty = tmp_path / "empty.tsv"
    empty.write_bytes(b"")
    with pytest.raises(RegisterValidationError) as caught:
        Register.from_files([example_path, empty])
    assert [str(i) for i in caught.value.issues] == ["empty.tsv:1:*: error: file is empty"]
    register = Register.from_files([example_path, empty], strict=False)
    assert len(register) == 10 and [s.file for s in register.sources] == [example_path.name]
    assert [str(i) for i in register.issues] == ["empty.tsv:1:*: error: file is empty"]


def test_the_validation_error_lists_twenty_issues_and_says_how_many_more_there_are():
    issues = [ValidationIssue("a.tsv", number, "cost", "bad") for number in range(2, 27)]
    error = RegisterValidationError(issues)
    assert len(error.issues) == 25
    lines = str(error).split("\n")
    assert lines[0] == "register validation failed:" and len(lines) == 22
    assert lines[1] == "a.tsv:2:cost: error: bad" and lines[-1] == "... and 5 more"


def test_a_validation_error_with_few_issues_lists_them_all_and_adds_no_tail():
    error = RegisterValidationError([ValidationIssue("a.tsv", 2, "cost", "bad")])
    assert str(error) == "register validation failed:\na.tsv:2:cost: error: bad"
