"""VER22-017: an unreviewed dataset whose licence reading is CC0 is class D, not A; the class is printed in the panel while `used` stays false."""

from __future__ import annotations

from genoarch_target.models import MaveDataset
from genoarch_target_sub_ext import mave

from ._helpers import example_doc
from .test_mave import panel

DOC = example_doc()["mave"]
ROW = DOC["registry"]["SYNTH:GENE_E"][0]


def dataset(**change):
    return MaveDataset(**{**ROW, **change})


def test_the_class_is_a_only_for_a_reviewed_cc0_dataset():
    assert (ROW["reviewed"], ROW["licence"]) == (True, "CC0") and mave.dataset_class(dataset()) == "A"
    assert mave.dataset_class(dataset(reviewed=False)) == "D"
    assert mave.dataset_class(dataset(licence="UNREAD")) == "D"
    assert mave.dataset_class(dataset(reviewed=False, licence="UNREAD")) == "D"
    assert mave.dataset_class(None) == "D"


def test_the_panel_prints_class_d_for_an_unreviewed_cc0_dataset_and_leaves_used_false():
    out = panel("SYNTH:GENE_E", registry={"SYNTH:GENE_E": [dataset(reviewed=False)]})
    assert out["used"] is False and [r["licence_class"] for r in out["datasets"]] == ["D"]
    reviewed = panel("SYNTH:GENE_E", registry={"SYNTH:GENE_E": [dataset()]})
    assert reviewed["used"] is True and [r["licence_class"] for r in reviewed["datasets"]] == ["A"]
