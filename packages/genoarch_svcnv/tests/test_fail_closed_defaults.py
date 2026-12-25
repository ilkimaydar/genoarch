"""VER11-012: no table builder labels its data as a SYNTHETIC fixture by default. The `synthetic` flag of the dosage loader and the resource id of the gene,
frequency and recurrent-region tables have no default, so a fixture has to say that it is one and real-layout data cannot pass the licence gate by
omission. Every record here is SYNTHETIC (no real person)."""

from __future__ import annotations

import inspect

import pytest
from genoarch_svcnv import GeneTable, RecurrentTable, ReplayFrequencySource, analyse, load_dosage_snapshot
from genoarch_svcnv.licence import licence_gate

from ._helpers import EXAMPLES, bundle

DOSAGE_TEXT = (EXAMPLES / "synthetic_dosage_snapshot.tsv").read_text(encoding="utf-8")
GENE_TEXT = (EXAMPLES / "toy_genes.tsv").read_text(encoding="utf-8")
FREQ_TEXT = (EXAMPLES / "synthetic_gnomad_sv_replay.tsv").read_text(encoding="utf-8")
REC_TEXT = (EXAMPLES / "toy_recurrent_regions.tsv").read_text(encoding="utf-8")

# (callable, the parameter that must be stated by the caller)
MUST_BE_STATED = [
    (load_dosage_snapshot, "synthetic"),
    (GeneTable.__init__, "resource_id"),
    (GeneTable.from_text, "resource_id"),
    (ReplayFrequencySource.__init__, "resource_id"),
    (ReplayFrequencySource.from_text, "resource_id"),
    (RecurrentTable.__init__, "resource_id"),
    (RecurrentTable.from_text, "resource_id"),
]


@pytest.mark.parametrize("function, name", MUST_BE_STATED, ids=lambda item: getattr(item, "__qualname__", item))
def test_the_parameter_has_no_default(function, name):
    parameter = inspect.signature(function).parameters[name]
    assert parameter.default is inspect.Parameter.empty and parameter.kind is inspect.Parameter.KEYWORD_ONLY


def test_real_layout_data_loaded_without_the_flag_is_refused_not_labelled_synthetic():
    with pytest.raises(TypeError):
        load_dosage_snapshot(DOSAGE_TEXT, version="v1", released="2026-12-01")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        GeneTable.from_text(GENE_TEXT)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        ReplayFrequencySource.from_text(FREQ_TEXT, "d")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        RecurrentTable.from_text(REC_TEXT, "v1")  # type: ignore[call-arg]


def test_a_table_that_names_a_real_resource_goes_through_the_licence_gate():
    b = bundle()
    real_genes = GeneTable.from_text(GENE_TEXT, source="stand-in for a real table", resource_id="mane_genes")
    out = analyse(b.inp, b.files, genes=real_genes, dosage=b.dosage)
    assert out["verdict"] == "abstained" and out["events"] == []
    assert [a["code"] for a in out["abstentions"]] == ["LICENCE_DENIED"] and "mane_genes" in out["abstentions"][0]["message"]
    assert licence_gate("mane_genes", {}).allowed is False


def test_a_fixture_that_says_so_still_passes_and_is_labelled_synthetic():
    b = bundle()
    fixture_dosage = load_dosage_snapshot(DOSAGE_TEXT, version="v1", released="2026-12-01", synthetic=True)
    assert fixture_dosage.resource_id == "synthetic_dosage" and fixture_dosage.resource()["name"] == "dosage snapshot (synthetic)"
    real_dosage = load_dosage_snapshot(DOSAGE_TEXT, version="v1", released="2026-12-01", synthetic=False)
    assert real_dosage.resource_id == "clingen_dosage" and real_dosage.resource()["name"] == "dosage snapshot"
    out = analyse(b.inp, b.files, genes=b.genes, dosage=fixture_dosage)
    assert out["resources"][0]["name"] == "dosage snapshot (synthetic)"
