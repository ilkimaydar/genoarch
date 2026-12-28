"""Tests against the real register files: the L02A and L02B licence registers and every dataset register present at test time.

The two licence registers are shipped as copies in ``seed/``, so those tests always run. Tests that read the plan folder skip with a message
when it is absent (set ``GENOARCH_PLAN_DIR`` to point at it). The dataset registers are written by other agents while this package is
built, so no test here hard-codes their row counts: they must load, unedited, without an error, whatever they hold (a warning is allowed).
"""

from pathlib import Path
from typing import Dict, List

import pytest
from genoarch_resources import (
    CommercialUse,
    Cost,
    IntendedUse,
    Kind,
    LicenceClass,
    Register,
    Severity,
    Status,
    check_licence_register,
    load_file,
    load_rules,
    render_licence_register,
)
from genoarch_resources.cli import main
from genoarch_resources.hygiene import scan_text
from genoarch_resources.l02_map import load_overrides
from genoarch_resources.rules import rule_problems
from genoarch_resources.tsv import read_tsv

L02A = "L02A_data_resources.tsv"
L02B = "L02B_models_services.tsv"

L02A_CLASS_COUNTS: Dict[str, int] = {
    "OPEN_CC0": 8,
    "OPEN_CC_BY": 11,
    "OPEN_ATTRIBUTION_OTHER": 15,
    "OPEN_SHAREALIKE": 4,
    "NONCOMMERCIAL_ONLY": 4,
    "ACADEMIC_ONLY": 2,
    "RESTRICTED_DUA": 4,
    "PAID": 0,
    "UNKNOWN": 14,
}
L02B_CLASS_COUNTS: Dict[str, int] = {
    "OPEN_CC0": 0,
    "OPEN_CC_BY": 3,
    "OPEN_ATTRIBUTION_OTHER": 24,
    "OPEN_SHAREALIKE": 3,
    "NONCOMMERCIAL_ONLY": 7,
    "ACADEMIC_ONLY": 0,
    "RESTRICTED_DUA": 18,
    "PAID": 0,
    "UNKNOWN": 12,
}


@pytest.fixture(scope="module")
def seeds() -> List[Path]:
    return [Path(__file__).resolve().parent.parent / "seed" / name for name in (L02A, L02B)]


@pytest.fixture(scope="module")
def seed_register(seeds: List[Path]) -> Register:
    return Register.from_files(seeds)


@pytest.fixture
def plan_licences(plan_dir: Path) -> Path:
    folder = plan_dir / "licences"
    if not (folder / L02A).is_file() or not (folder / L02B).is_file():
        pytest.skip(f"{folder} does not hold {L02A} and {L02B}")
    return folder


@pytest.fixture
def ds_registers(plan_dir: Path) -> List[Path]:
    found = sorted((plan_dir / "datasets").glob("DS*_register.tsv"))
    if not found:
        pytest.skip(f"no DS*_register.tsv file in {plan_dir / 'datasets'} yet; nothing to load")
    return found


# the shipped copies of L02A and L02B


def test_the_seed_folder_holds_the_two_licence_registers(seeds: List[Path]) -> None:
    assert [p.name for p in seeds] == [L02A, L02B]
    assert all(p.is_file() for p in seeds)
    assert sorted(p.name for p in seeds[0].parent.iterdir()) == [L02A, L02B]


def test_both_seed_files_load_strictly_with_no_issue_at_all(seeds: List[Path]) -> None:
    results = [load_file(path) for path in seeds]
    assert [len(r.resources) for r in results] == [62, 67]
    assert [r.issues for r in results] == [[], []]
    assert [r.source.dialect for r in results] == ["l02a", "l02b"]


def test_rows_by_licence_class_in_the_real_l02a(seeds: List[Path]) -> None:
    counts = Register.from_files([seeds[0]]).counts_by_licence_class()
    assert counts == L02A_CLASS_COUNTS
    assert sum(counts.values()) == 62


def test_rows_by_licence_class_in_the_real_l02b(seeds: List[Path]) -> None:
    counts = Register.from_files([seeds[1]]).counts_by_licence_class()
    assert counts == L02B_CLASS_COUNTS
    assert sum(counts.values()) == 67


def test_rows_by_licence_class_for_both_files_together(seed_register: Register) -> None:
    expected = {name: L02A_CLASS_COUNTS[name] + L02B_CLASS_COUNTS[name] for name in L02A_CLASS_COUNTS}
    assert seed_register.counts_by_licence_class() == expected
    assert len(seed_register) == 129


def test_rows_by_status_and_kind_for_both_files(seed_register: Register) -> None:
    assert seed_register.counts_by_status() == {"VERIFIED_OPEN": 54, "CANDIDATE": 29, "RESTRICTED_OWNER_ACTION": 46, "REJECTED": 0}
    assert seed_register.counts_by_kind() == {"data": 66, "model": 42, "service": 21}


def test_no_seed_row_is_rejected_or_pins_a_file(seed_register: Register) -> None:
    assert not [r.id for r in seed_register if r.status is Status.REJECTED or r.pins]


def test_the_seed_registers_record_terms_not_prices_so_no_row_passes_a_cost_ceiling_yet(seed_register: Register) -> None:
    """A documented limit: L02A and L02B hold no cost column, so only the three rows with an explicit override have a known cost."""
    known = [r.id for r in seed_register if r.cost is not Cost.UNKNOWN]
    assert known == ["L02B-002", "L02B-003", "L02B-004"]
    assert seed_register.select(max_cost=Cost.FREE, commercial=True) == []
    assert all(r.cost is Cost.FREE_ACADEMIC for r in seed_register if r.id in known)


def test_every_verified_row_has_a_resolved_licence_class_and_evidence(seed_register: Register) -> None:
    verified = [r for r in seed_register if r.status is Status.VERIFIED_OPEN]
    assert verified
    unresolved = [r.id for r in verified if r.licence_class is LicenceClass.UNKNOWN and r.status is Status.VERIFIED_OPEN]
    assert unresolved == [], "a VERIFIED_OPEN row whose class is unresolved would let a stage rely on an unread licence"
    assert [r.id for r in verified if not r.evidence_url] == []
    assert [r.id for r in verified if not r.verified_on] == []


def test_the_default_selection_never_contains_an_unverified_or_rejected_row(seed_register: Register) -> None:
    chosen = seed_register.select()
    assert chosen
    assert {r.status for r in chosen} <= {Status.VERIFIED_OPEN, Status.RESTRICTED_OWNER_ACTION}


def test_every_row_that_waits_for_the_owner_is_listed_and_nothing_else(seed_register: Register) -> None:
    listed = {a.resource_id for a in seed_register.owner_actions()}
    waiting = {r.id for r in seed_register if r.status is Status.RESTRICTED_OWNER_ACTION}
    unread = {r.id for r in seed_register if r.status is Status.CANDIDATE and r.licence_class is LicenceClass.UNKNOWN}
    assert listed == waiting | unread
    assert len(waiting) == 46 and len(listed) > 46


def test_an_unresolved_licence_class_blocks_commercial_and_sharing_uses_on_the_real_rows(seed_register: Register) -> None:
    unknown = [r.id for r in seed_register if r.licence_class is LicenceClass.UNKNOWN]
    assert unknown
    for use in (IntendedUse.COMMERCIAL_SERVICE, IntendedUse.REDISTRIBUTE, IntendedUse.THIRD_PARTY_ACCESS):
        found = seed_register.licence_conflicts(unknown, use)
        blocked = {c.resource_id for c in found if c.severity is Severity.BLOCK}
        assert blocked == set(unknown), use


def test_an_unresolved_row_is_never_conflict_free_for_patient_data_either(seed_register: Register) -> None:
    unknown = [r.id for r in seed_register if r.licence_class is LicenceClass.UNKNOWN]
    found = seed_register.licence_conflicts(unknown, IntendedUse.PATIENT_DATA)
    assert {c.resource_id for c in found if c.severity in (Severity.BLOCK, Severity.OWNER_DECISION)} == set(unknown)


def test_commercial_use_barred_rows_are_never_offered_for_a_commercial_listing(seed_register: Register) -> None:
    listed = {r.id for r in seed_register.select(commercial=True)}
    assert not [r.id for r in seed_register if r.commercial_use is not CommercialUse.YES and r.id in listed]


def test_the_curated_rules_all_point_at_rows_that_exist_and_contain_their_anchor(seed_register: Register) -> None:
    rules, issues = load_rules()
    assert issues == []
    assert len(rules) > 0
    assert len(seed_register.rules) == len(rules)
    assert seed_register.inactive_rules == ()
    assert rule_problems(rules, seed_register.by_id) == []
    assert all(rule.source_row in seed_register.by_id for rule in rules)


def test_every_restricted_or_blocker_row_has_an_override_and_every_override_matches_its_row(seeds: List[Path]) -> None:
    overrides, issues = load_overrides()
    assert issues == []
    verdicts: Dict[str, str] = {}
    for path in seeds:
        table, _ = read_tsv(path)
        assert table is not None
        verdict_at = table.columns.index("verdict")
        id_at = table.columns.index("id")
        for _, cells in table.rows:
            verdicts[cells[id_at].strip()] = cells[verdict_at].strip().upper()
    needing = {rid for rid, verdict in verdicts.items() if verdict in ("RESTRICTED", "BLOCKER")}
    assert needing <= set(overrides), sorted(needing - set(overrides))
    assert set(overrides) <= set(verdicts), sorted(set(overrides) - set(verdicts))
    assert {rid: o.verdict_when_written for rid, o in overrides.items()} == {rid: verdicts[rid] for rid in overrides}


def test_every_override_states_its_basis_in_words(seeds: List[Path]) -> None:
    overrides, _ = load_overrides()
    assert overrides
    assert all(len(o.basis.split()) >= 5 for o in overrides.values())


def test_the_committed_document_is_current_for_the_seed_files(seed_register: Register, package_dir: Path) -> None:
    """The ENG-005 guard as a test: ``docs/LICENCE_REGISTER.md`` must equal a fresh generation from the register files."""
    committed = package_dir.parent.parent / "docs" / "LICENCE_REGISTER.md"
    if not committed.is_file():
        pytest.skip(f"{committed} is not in this checkout")
    ok, message = check_licence_register(seed_register, committed)
    assert ok, message


def test_the_generated_document_lists_every_seed_row_once(seed_register: Register) -> None:
    lines = render_licence_register(seed_register).split("\n")
    start = lines.index("## Register")
    end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith("## "))
    first_cells = [line.split(" | ")[0].removeprefix("| ") for line in lines[start:end] if line.startswith("| ")]
    assert first_cells[0] == "Id"
    assert sorted(first_cells[1:]) == sorted(r.id for r in seed_register)
    assert "Rows in total: 129." in lines


def test_the_default_command_line_summary_reads_the_shipped_seeds(capsys: pytest.CaptureFixture) -> None:
    assert main(["summary"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Rows loaded: 129\n")
    assert f"{L02A}: 62 rows (l02a layout" in out and f"{L02B}: 67 rows (l02b layout" in out


def test_the_models_and_services_of_l02b_are_not_data(seed_register: Register) -> None:
    kinds = {r.id: r.kind for r in seed_register if r.id.startswith("L02B-")}
    assert {kinds["L02B-001"], kinds["L02B-002"], kinds["L02B-003"], kinds["L02B-013"]} == {Kind.DATA}
    assert Kind.SERVICE in kinds.values() and Kind.MODEL in kinds.values()


# the plan folder: copies are current, and the live registers load unedited


def test_the_seed_copies_are_byte_identical_to_the_plan_files(seeds: List[Path], plan_licences: Path) -> None:
    stale = [p.name for p in seeds if p.read_bytes() != (plan_licences / p.name).read_bytes()]
    assert stale == [], f"the plan file changed after the seed was copied; copy {stale} into seed/ and run `python -m genoarch_resources gen-docs`"


def test_the_plan_licence_files_load_strictly(plan_licences: Path) -> None:
    for name in (L02A, L02B):
        result = load_file(plan_licences / name)
        assert [str(i) for i in result.issues] == [], name
        assert len(result.resources) > 0


def test_every_dataset_register_present_loads_unedited_without_an_error(ds_registers: List[Path]) -> None:
    problems: List[str] = []
    for path in ds_registers:
        result = load_file(path)
        assert result.source.dialect == "register"
        problems.extend(str(issue) for issue in result.issues if issue.severity == "error")
        assert len(result.resources) > 0, path.name
    assert problems == []


def test_every_url_cell_kept_as_written_in_a_dataset_register_is_matched_by_a_warning_and_no_url(ds_registers: List[Path]) -> None:
    for path in ds_registers:
        result = load_file(path)
        kept = [(r, key) for r in result.resources for key in r.extra if key.endswith(" (as written)")]
        warned = [i for i in result.issues if i.severity == "warning" and "no URL was recorded" in i.message]
        assert len(kept) == len(warned), path.name
        for resource, key in kept:
            assert resource.extra[key] not in (resource.landing_url, resource.evidence_url)
            assert key.removesuffix(" (as written)") in {i.column for i in warned if i.row == resource.source_row}


def test_dataset_registers_and_licence_registers_load_together_without_an_id_collision(ds_registers: List[Path], plan_licences: Path) -> None:
    paths = [plan_licences / L02A, plan_licences / L02B] + ds_registers
    register = Register.from_files(paths)
    expected = sum(len(load_file(p).resources) for p in paths)
    assert len(register) == expected
    assert len(register.sources) == len(paths)


def test_dataset_rows_with_an_unresolved_class_block_commercial_use(ds_registers: List[Path]) -> None:
    register = Register.from_files(ds_registers)
    unknown = [r.id for r in register if r.licence_class is LicenceClass.UNKNOWN]
    if not unknown:
        pytest.skip("no dataset row has an UNKNOWN licence class at present")
    blocked = {c.resource_id for c in register.licence_conflicts(unknown, IntendedUse.COMMERCIAL_SERVICE) if c.severity is Severity.BLOCK}
    assert blocked == set(unknown)


def test_dataset_rows_barred_from_commercial_use_are_never_listed_as_commercial(ds_registers: List[Path]) -> None:
    register = Register.from_files(ds_registers)
    listed = {r.id for r in register.select(commercial=True, include_unverified=True)}
    assert not [r.id for r in register if r.commercial_use is not CommercialUse.YES and r.id in listed]


def test_the_document_for_every_register_present_is_deterministic_and_clean(ds_registers: List[Path], plan_licences: Path) -> None:
    register = Register.from_files([plan_licences / L02A, plan_licences / L02B] + ds_registers)
    document = render_licence_register(register)
    assert document == render_licence_register(Register.from_files(list(reversed([plan_licences / L02A, plan_licences / L02B] + ds_registers))))
    assert scan_text(document) == []
    assert f"Rows in total: {len(register)}." in document
