"""S06 task 4: CellGuide markers, tissue specificity, versioned ids and the request-scoped GTEx view."""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_connectors.client import fetch
from genoarch_connectors.errors import InvalidArgumentError
from genoarch_connectors.transports import ReplayTransport
from genoarch_mechanism_ext import ASSUMED, CellGuideMarkers, GtexRequestScope, VersionedIdMap, cellguide_pin, marker_membership, tissue_specificity_tau
from genoarch_mechanism_ext.s06_expression import GENCODE_OF_DATASET, strip_version
from helpers import EXAMPLES, clock

TRANSPORT = ReplayTransport.from_directory(EXAMPLES / "fixtures")
GOOD = {"snapshot": "SYNTH-SNAP-1", "cl_id": "SYNTH:CELL_A"}


@pytest.mark.parametrize("snapshot", ["", " x", "a/b", "../x", "x" * 41, "x y", None, 5])
def test_cellguide_refuses_a_bad_snapshot(snapshot):
    with pytest.raises(InvalidArgumentError):
        CellGuideMarkers().build_request(snapshot=snapshot, cl_id="SYNTH:CELL_A")


@pytest.mark.parametrize("cl_id", ["", "CL:123", "cl:0000001", "SYNTH:lower", "CL:0000001/../x", "CL:00000011", None, 7])
def test_cellguide_refuses_a_bad_cell_type_id(cl_id):
    with pytest.raises(InvalidArgumentError):
        CellGuideMarkers().build_request(snapshot="SYNTH-SNAP-1", cl_id=cl_id)


@pytest.mark.parametrize("cl_id", ["CL:0000540", "CL_0000540", "SYNTH:CELL_A"])
def test_cellguide_builds_a_get_request_with_only_the_cell_type(cl_id):
    request = CellGuideMarkers().build_request(snapshot="SYNTH-SNAP-1", cl_id=cl_id)
    assert request.method == "GET" and request.url.endswith(f"/SYNTH-SNAP-1/computational_marker_genes/{cl_id}.json")
    assert "GENE" not in request.url and "HP:" not in request.url


def test_cellguide_replay_parses_sorted_markers():
    result = fetch(CellGuideMarkers(), TRANSPORT, clock=clock, **GOOD)
    assert result.markers == (("GENE_A", 0.91), ("GENE_X", 0.55))


def test_a_cell_type_without_a_fixture_is_not_invented():
    with pytest.raises(Exception):
        fetch(CellGuideMarkers(), TRANSPORT, clock=clock, snapshot="SYNTH-SNAP-1", cl_id="SYNTH:CELL_Z")


def test_cellguide_policy_marks_the_host_and_shape_unverified():
    unverified = " ".join(CellGuideMarkers.policy.unverified)
    assert "live allow-list" in unverified and "response shape" in unverified


def test_marker_membership_counts_cell_types_that_list_the_gene():
    results = {cl: fetch(CellGuideMarkers(), TRANSPORT, clock=clock, snapshot="SYNTH-SNAP-1", cl_id=cl) for cl in ("SYNTH:CELL_A", "SYNTH:CELL_B")}
    a = marker_membership("GENE_A", results)
    assert (a.cell_types, a.marker_in, a.fraction, a.best_score) == (2, 1, 0.5, 0.91)
    none = marker_membership("GENE_Q", results)
    assert none.marker_in == 0 and none.best_score is None
    assert marker_membership("GENE_A", {}).fraction == 0.0


@pytest.mark.parametrize(
    "as_of, pins, expected",
    [
        (None, [{"snapshot": "s1", "published_at": "2026-01-01"}, {"snapshot": "s2", "published_at": "2026-06-01"}], "s2"),
        (date(2026, 3, 1), [{"snapshot": "s1", "published_at": "2026-01-01"}, {"snapshot": "s2", "published_at": "2026-06-01"}], "s1"),
        (date(2025, 1, 1), [{"snapshot": "s1", "published_at": "2026-01-01"}], None),
        (None, [], None),
    ],
)
def test_cellguide_pin_selection(as_of, pins, expected):
    snapshot, block = cellguide_pin(as_of, pins)
    assert snapshot == expected and (block is None) == (expected is not None)


@pytest.mark.parametrize(
    "values, expected",
    [([1.0, 1.0, 1.0], 0.0), ([5.0, 0.0, 0.0], 1.0), ([4.0, 2.0], 0.5), ([1.0], None), ([], None), ([0.0, 0.0], None), ([-1.0, 2.0], None)],
)
def test_tissue_specificity_tau(values, expected):
    assert tissue_specificity_tau(values) == expected


@pytest.mark.parametrize("ensg, expected", [("ENSG_SYNTH_A.1", "ENSG_SYNTH_A"), ("ENSG_SYNTH_A", "ENSG_SYNTH_A"), ("A.B.2", "A.B.2")])
def test_strip_version(ensg, expected):
    assert strip_version(ensg) == expected


def test_gencode_releases_of_the_two_gtex_datasets():
    assert GENCODE_OF_DATASET == {"gtex_v8": "v26", "gtex_v10": "v39"}


def test_a_versioned_id_maps_and_a_missing_one_is_ambiguous_never_not_expressed():
    table = {"gtex_v8": {"ENSG_SYNTH_A": "ENSG_SYNTH_A.1", "ENSG_SYNTH_B": "ENSG_SYNTH_Z.3", "ENSG_SYNTH_C": "bad id"}}
    mapper = VersionedIdMap(table)
    assert mapper.map("ENSG_SYNTH_A", "gtex_v8").outcome == "ok"
    for gene in ("ENSG_SYNTH_Q", "ENSG_SYNTH_B", "ENSG_SYNTH_C"):
        assert mapper.map(gene, "gtex_v8").outcome == "ambiguous_mapping"
    assert mapper.map("ENSG_SYNTH_A", "gtex_v10").outcome == "ambiguous_mapping"


def test_gtex_rows_exist_only_inside_the_request_scope():
    with GtexRequestScope(TRANSPORT, clock) as scope:
        rows = scope.median("ENSG_SYNTH_A.1", "gtex_v8")
        assert rows["SYNTH:ORGAN_A"] == 90.0 and scope.rows
        descriptor = dict(scope.descriptor)
    assert scope.closed
    with pytest.raises(RuntimeError):
        scope.rows
    with pytest.raises(RuntimeError):
        scope.median("ENSG_SYNTH_A.1", "gtex_v8")
    assert set(descriptor) == {"id", "sha256", "pin"} and len(descriptor["sha256"]) == 64


@pytest.mark.parametrize("versioned", ["ENSG_SYNTH_A", "", "bad id.1", "ENSG.1234"])
def test_gtex_needs_a_versioned_id(versioned):
    with GtexRequestScope(TRANSPORT, clock) as scope:
        with pytest.raises(InvalidArgumentError):
            scope.median(versioned, "gtex_v8")


def test_zero_rows_is_ambiguous_not_unexpressed():
    with GtexRequestScope(ReplayTransport.from_directory(EXAMPLES / "fixtures"), clock) as scope:
        with pytest.raises(Exception):
            scope.median("ENSG_SYNTH_Z.1", "gtex_v8")  # no fixture for this id: nothing is invented


def test_the_stored_descriptor_never_holds_a_value_by_default():
    with GtexRequestScope(TRANSPORT, clock, ASSUMED) as scope:
        scope.median("ENSG_SYNTH_A.1", "gtex_v8")
        stored = scope.storable(derived_llr=1.2)
    assert stored["values_stored"] is False and "derived_llr" not in stored and "90.0" not in str(stored)
