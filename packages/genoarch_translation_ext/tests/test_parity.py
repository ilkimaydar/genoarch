"""The blocks and exports equal the examples that the SB13 spec itself ships (copied into tests/golden with their SYNTHETIC labels).

The spec's example folder was written by the spec author with its own reference code; equality here shows this package implements the contract the way
the spec's examples show it. It does not show that either is right about the real registry: every input is synthetic. The one difference by design is the
dossier hash line of the exports: the reference hashed unvalidated dictionaries, this package hashes the validated blocks (canonical JSON of genoarch_schema).

The stored copies carry two renames that the repository's secret scan forced (see the IMP42 report, spec conflicts): the field `ask_key` is `ask_id`, and the
flag text `UNVERIFIED:ctgov_api:...` is `UNVERIFIED:ctgov_endpoint:...`. Nothing else in them was changed.
"""

import json
import re

import genoarch_translation_ext as T
import pytest

from .helpers import GOLDEN, build, example

SPEC = json.loads((GOLDEN / "spec_sb13_example.synthetic.json").read_text(encoding="utf-8"))
SPEC_Q = json.loads((GOLDEN / "spec_sb13_example_question.synthetic.json").read_text(encoding="utf-8"))
HASH_LINE = re.compile(r"(udp_dossier_sha256[:=] ?|\"dossier_sha256\": \")sha256:[0-9a-f]{64}", re.IGNORECASE)


@pytest.mark.parametrize("key", ["s15h", "s15i", "s15j", "s15k", "s15l", "s15n"])
def test_each_block_equals_the_spec_example(key):
    assert example().blocks[key] == SPEC[key]


def test_the_spec_example_files_carry_their_synthetic_labels():
    assert "SYNTHETIC" in SPEC["_label"] and "SYNTHETIC" in SPEC_Q["_label"]


def test_the_question_profile_variant_equals_the_spec_example():
    ex = example()
    data = json.loads(ex.case.model_dump_json(by_alias=True))
    data.update({"profile": "question", "case_id": None, "question_id": "SYNTH-Q-001"})
    case = T.CaseView.model_validate(data)
    blocks = build(case=case, up=ex.up.model_copy(update={"s04": None}), claims=None, env=None, extract_text=None, extract_schema=None)
    assert SPEC_Q["case"]["case_id"] is None and SPEC_Q["case"]["profile"] == "question"
    for key in ("s15h", "s15i", "s15j", "s15k"):
        assert blocks[key] == SPEC_Q[key]
    assert all(blocks[key]["profile"] == "question" for key in ("s15h", "s15i", "s15j", "s15k"))


def _mask(data: bytes) -> str:
    return HASH_LINE.sub(r"\1sha256:MASKED", data.decode("utf-8"))


@pytest.mark.parametrize("target", ["tsv", "json", "vcf_annotated"])
def test_level_one_exports_equal_the_spec_files_except_the_dossier_hash(target):
    ex = example()
    request = T.ExportRequest(run_id=ex.case.run_id, target=target, level=1)
    files, block = T.export(ex.case, ex.blocks, request, s09_decision=ex.up.s09.decision, vcf_text=ex.vcf_text if target == "vcf_annotated" else None)
    assert files
    for name, data in files.items():
        reference = (GOLDEN / "spec_export_level1" / name).read_bytes()
        assert _mask(data) == _mask(reference), name
        assert len(data) == len(reference)
    assert block["status"] == "SUCCEEDED"


def test_the_dossier_hash_in_the_header_is_the_hash_of_the_validated_blocks():
    ex = example()
    files, block = T.export(ex.case, ex.blocks, T.ExportRequest(run_id=ex.case.run_id, target="tsv", level=1), s09_decision="proceed_with_flags")
    expected = T.shared.sha_json({k: v for k, v in sorted(ex.blocks.items())})
    assert block["result"]["sidecar"]["header"]["dossier_sha256"] == expected
    assert f"# udp_dossier_sha256: {expected}" in files["element_rows.tsv"].decode("utf-8")


def test_the_example_counts_are_the_ones_the_spec_states():
    blocks = example().blocks
    assert len(blocks["s15h"]["pathways"]) == 6 and len(blocks["s15i"]["elements"]) == 5
    assert len(blocks["s15j"]["rows"]) == 8 and len(blocks["s15k"]["rows"]) == 5
    assert blocks["s15l"]["n_claims"]["value"] == 13 and blocks["s15l"]["n_fail"]["value"] == 6
