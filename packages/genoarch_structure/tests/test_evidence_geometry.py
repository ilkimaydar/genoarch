"""Evidence models, the SYNTHETIC coordinate parser and task 5 (windows, lDDT-C-alpha, pair builder, loose and strict sets)."""

from datetime import date

import pytest
from genoarch_structure.evidence import CaAtom, CaTable, NotSyntheticError, PocketRecord, UniProtRecord, format_ca_tsv, parse_ca_tsv
from genoarch_structure.geometry import build_pair, lddt_ca, split_loose_strict, window_mean_plddt, window_positions
from pydantic import ValidationError

from ._helpers import BUILDER, SEQ, helix


def line(n: int) -> CaTable:
    """Atoms on a straight line, 3.8 angstrom apart, pLDDT 80."""
    return CaTable(atoms=[CaAtom(position=i, aa="A", x=3.8 * (i - 1), y=0.0, z=0.0, plddt=80.0) for i in range(1, n + 1)])


def test_a_file_without_the_synthetic_header_is_refused():
    with pytest.raises(NotSyntheticError):
        parse_ca_tsv("position\taa\tx\ty\tz\tplddt\n1\tA\t0\t0\t0\t90\n")
    with pytest.raises(NotSyntheticError):
        parse_ca_tsv("")


def test_parse_and_format_round_trip_and_na_means_no_plddt():
    table = CaTable(atoms=[CaAtom(position=1, aa="A", x=0.0, y=0.0, z=0.0, plddt=None), CaAtom(position=2, aa="C", x=1.5, y=2.25, z=-3.0, plddt=91.5)])
    text = format_ca_tsv(table)
    assert text.startswith("# SYNTHETIC")
    assert parse_ca_tsv(text) == table
    assert "\tNA\n" in text


@pytest.mark.parametrize(
    "body",
    [
        "position\taa\tx\ty\tz\n1\tA\t0\t0\t0\n",  # wrong columns
        "position\taa\tx\ty\tz\tplddt\n1\tA\t0\t0\n",  # short row
        "position\taa\tx\ty\tz\tplddt\n1\tB\t0\t0\t0\t90\n",  # not a standard letter
        "position\taa\tx\ty\tz\tplddt\n2\tA\t0\t0\t0\t90\n1\tA\t1\t0\t0\t90\n",  # unsorted
        "position\taa\tx\ty\tz\tplddt\n1\tA\t0\t0\t0\t190\n",  # pLDDT above 100
    ],
)
def test_malformed_coordinate_text_is_refused(body):
    with pytest.raises((ValueError, ValidationError)):
        parse_ca_tsv("# SYNTHETIC, test\n" + body)


def test_sequence_and_pocket_validation():
    with pytest.raises(ValidationError):
        UniProtRecord(accession="P0SYN1", sequence="abc", retrieved=date(2026, 1, 1))
    with pytest.raises(ValidationError):
        PocketRecord(pocket_id="x", detector="p2rank", native_score=1.0, residues=[])


def test_window_on_a_line_and_on_the_helix():
    table = line(10)
    assert window_positions(table, 5, 4.0) == [4, 5, 6]  # 3.8 apart: only the two neighbours fit in 4 angstrom
    assert window_positions(table, 1, 8.0) == [1, 2, 3]
    assert window_positions(table, 99, 8.0) == []
    assert window_positions(helix(60), 30, 10.0) == list(range(24, 37))  # the ideal helix of the examples: plus or minus six residues


def test_window_mean_plddt_and_missing_values():
    assert window_mean_plddt(line(10), 5, 4.0) == pytest.approx(80.0)
    assert window_mean_plddt(line(10), 99, 4.0) is None
    holes = CaTable(atoms=[a if a.position != 6 else a.model_copy(update={"plddt": None}) for a in line(10).atoms])
    assert window_mean_plddt(holes, 5, 4.0) is None  # fail closed when any member lacks a value
    assert window_mean_plddt(holes, 1, 4.0) == pytest.approx(80.0)


def test_lddt_of_a_structure_against_itself_is_one_and_a_shifted_chain_is_lower():
    ref = helix(40)
    assert set(lddt_ca(ref, ref).values()) == {1.0}
    bent = CaTable(atoms=[a.model_copy(update={"x": a.x + (0.0 if a.position < 20 else 6.0)}) for a in ref.atoms])
    scores = lddt_ca(ref, bent)
    assert scores[1] == 1.0 and scores[20] < 1.0  # residue 1 has no neighbour across the break
    assert all(0.0 <= v <= 1.0 for v in scores.values())
    assert min(scores.values()) < 1.0


def test_lddt_counts_a_missing_model_residue_as_not_kept_and_skips_lonely_residues():
    ref = line(5)
    partial = CaTable(atoms=[a for a in ref.atoms if a.position != 3])
    assert lddt_ca(ref, partial)[1] == pytest.approx(
        2 / 3
    )  # residue 1 has neighbours 2, 3 and 4 inside 15 angstrom; the pair with the missing residue 3 is lost
    far = CaTable(atoms=[CaAtom(position=1, aa="A", x=0, y=0, z=0), CaAtom(position=2, aa="A", x=100, y=0, z=0)])
    assert lddt_ca(far, far) == {}


def test_lddt_restricts_to_the_positions_asked_for():
    ref = helix(30)
    assert set(lddt_ca(ref, ref, positions=[5, 6])) == {5, 6}


def test_build_pair_and_the_loose_and_strict_sets():
    ref = helix(40)
    model = CaTable(atoms=[a.model_copy(update={"plddt": 90.0}) for a in ref.atoms])
    pair = build_pair("p1", ref, model, date(2020, 1, 1), date(2025, 1, 1), tau=0.7, radius=10.0)
    assert len(pair.residues) == 40 and {r.y for r in pair.residues} == {1}
    late = build_pair("p2", ref, model, date(2025, 6, 1), date(2025, 1, 1), tau=0.7, radius=10.0)
    loose, strict = split_loose_strict([pair, late], date(2018, 4, 30))
    assert [p.pair_id for p in loose] == ["p1", "p2"]
    assert [p.pair_id for p in strict] == ["p2"]  # released after the model was made


def test_the_example_builder_is_deterministic():
    assert BUILDER.synth_sequence(30, "x", {3: "W"}) == BUILDER.synth_sequence(30, "x", {3: "W"})
    assert BUILDER.synth_sequence(30, "x", {3: "W"})[2] == "W"
    assert set(SEQ) <= set("ACDEFGHIKLMNPQRSTVWY")
