"""Pinned resources (S02 section 7): a missing or changed asset is left out, named in the report and caps the tier at B; nothing is substituted."""

import shutil

import pytest
from genoarch_resources import Register
from genoarch_variants import Declared, PinError, ReferenceSlices, load_bundle, load_pinned_asset, run_s02
from var_helpers import AT, EXAMPLES, bundle, example_text, register, run_example


def copy_examples(tmp_path):
    target = tmp_path / "assets"
    target.mkdir()
    for name in ("synthetic_reference.tsv", "synthetic_panel.tsv", "synthetic_qc_reference.json", "synthetic_register.tsv"):
        shutil.copy(EXAMPLES / name, target / name)
    return target


def test_the_pinned_assets_load_with_their_version_facts():
    b = bundle()
    assert [p.resource_id for p in b.pins] == ["SYN-V01", "SYN-V02", "SYN-V03"] and not b.degraded and b.reference_build == "GRCh38"
    assert all(len(p.sha256) == 64 and p.version == "SYN-0" and p.released == "2026-12-25" for p in b.pins)


@pytest.mark.parametrize(
    "resource, name, code",
    [("SYN-NOPE", "synthetic_reference.tsv", "UNKNOWN_RESOURCE"), ("SYN-V01", "synthetic_panel.tsv", "NO_PIN_FOR_FILE")],
)
def test_pin_errors_have_fixed_codes(resource, name, code):
    with pytest.raises(PinError) as caught:
        load_pinned_asset(register(), resource, EXAMPLES, name)
    assert caught.value.code == code


def test_a_changed_byte_is_a_hash_mismatch_and_the_asset_is_left_out(tmp_path):
    folder = copy_examples(tmp_path)
    path = folder / "synthetic_panel.tsv"
    path.write_bytes(path.read_bytes().replace(b"\t", b"\t", 1) + b"")  # same size
    data = bytearray(path.read_bytes())
    data[-3] = ord("A") if data[-3] != ord("A") else ord("C")
    path.write_bytes(bytes(data))
    reg = Register.from_files([folder / "synthetic_register.tsv"])
    b = load_bundle(
        reg,
        folder,
        reference=("SYN-V01", "synthetic_reference.tsv"),
        panel=("SYN-V02", "synthetic_panel.tsv"),
        qc_reference=("SYN-V03", "synthetic_qc_reference.json"),
    )
    assert b.panel is None and [d.code for d in b.degraded] == ["PANEL_HASH_MISMATCH"] and len(b.pins) == 2
    run = run_s02(example_text("synthetic_single_grch38.vcf"), at=AT, run_id="run_r1", declared=Declared(assay="WES"), bundle=b)
    assert run.report.verdict == "pass" and run.report.build.verified is False and run.report.qc_tier == "B"
    assert [d.code for d in run.report.degraded] == ["PANEL_HASH_MISMATCH"]
    assert all(row.sha256 for row in run.report.resources) and len(run.report.resources) == 2


def test_a_missing_file_and_a_changed_size_are_named(tmp_path):
    folder = copy_examples(tmp_path)
    (folder / "synthetic_reference.tsv").unlink()
    (folder / "synthetic_qc_reference.json").write_bytes(b"{}")
    reg = Register.from_files([folder / "synthetic_register.tsv"])
    b = load_bundle(
        reg,
        folder,
        reference=("SYN-V01", "synthetic_reference.tsv"),
        panel=("SYN-V02", "synthetic_panel.tsv"),
        qc_reference=("SYN-V03", "synthetic_qc_reference.json"),
    )
    assert sorted(d.code for d in b.degraded) == ["QC_REFERENCE_SIZE_MISMATCH", "REFERENCE_FILE_MISSING"]


def test_the_reference_build_must_agree_with_the_determined_build():
    text = example_text("synthetic_single_grch38.vcf")
    run = run_example("synthetic_single_grch38.vcf")
    assert run.report.build.determined == "GRCh38" and not run.report.degraded
    b = bundle()
    b.reference_build = "GRCh37"  # the pinned slices claim another build than the one the content shows
    other = run_s02(text, at=AT, run_id="run_r2", declared=Declared(assay="WES"), bundle=b)
    assert other.report.qc_tier == "B" and any("REFERENCE_BUILD" in d.code for d in other.report.degraded)


def test_reference_slices_refuse_a_file_without_the_synthetic_header():
    with pytest.raises(ValueError):
        ReferenceSlices.from_text("contig\tstart\tsequence\n1\t1\tACGT\n")


def test_the_example_assets_say_synthetic_on_their_first_line():
    for name in ("synthetic_reference.tsv", "synthetic_panel.tsv", "synthetic_register.tsv"):
        first = (EXAMPLES / name).read_text(encoding="utf-8").splitlines()[0]
        assert "SYNTHETIC" in first or name.endswith("register.tsv") and "dataset_id" in first
    assert "SYNTHETIC" in (EXAMPLES / "synthetic_qc_reference.json").read_text(encoding="utf-8")[:200]
