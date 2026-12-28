"""Byte-for-byte determinism: the same inputs give the same bytes, in this process, across hash seeds, and against golden files."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_interop import (
    check_cascade,
    convert_to_abstention,
    export_level1,
    gate_hgvs,
    import_phenopacket,
    normalise_variant,
    read_ped,
    read_vcf,
)

from .helpers import check_golden, fixture_text, hp_resource, trio_family  # noqa: F401

PACKAGE = Path(__file__).resolve().parent.parent
HGVS_INPUTS = [
    "NC_000007.14:g.117559590A>G",
    "NC_000007.13:g.117559590A>G",
    "NC_012920.1:m.3243A>G",
    "NC_000007.14:g.117559590del",
    "NM_000492.4:c.1521_1523del",
    "chr7:g.117559590A>G",
    "7:g.117559590A>G",
    "NG_000000.1:g.5A>G",
    "banana",
    "",
]


def everything() -> str:
    """Everything the package computes from fixed inputs, as one canonical JSON text."""
    family = import_phenopacket(trio_family(), case_id="case_synth00001", created_year=2026)
    report = import_phenopacket(trio_family(), mode="report")
    exported = export_level1(family.case, hpo_version="2026-12-09", created="2026-12-23T00:00:00Z")
    vcf = read_vcf(fixture_text("vcf", "trio_grch38.synthetic.vcf"), include_genotypes=True)
    ped = read_ped(fixture_text("ped", "trio.synthetic.ped"))
    stage = {"code": "NO_EVIDENCE", "message": "no usable evidence", "resolves_with": [{"action": "supply_annotations", "quantity": 3}]}
    parts = {
        "import_report": family.report,
        "report_mode": report.report,
        "export": exported.to_dict(),
        "vcf": vcf.to_dict(),
        "ped": ped.to_dict(),
        "hgvs": [gate_hgvs(text).to_dict() for text in HGVS_INPUTS],
        "key": repr(normalise_variant("chr7", 100000100, "C", "T", build="GRCh38")),
        "abstention": repr(convert_to_abstention(stage, stage="S04")),
        "cascade": check_cascade([{"stage": "S04", "status": "complete"}], [{"stage": "S04", "status": "ABSTAINED"}]),
    }
    return json.dumps(parts, sort_keys=True, indent=1, default=str)


def test_two_runs_in_one_process_give_the_same_bytes():
    assert everything() == everything()


def test_the_export_text_is_the_same_whatever_the_case_id():
    one = import_phenopacket(trio_family(), case_id="case_synth00001", created_year=2026).case
    two = import_phenopacket(trio_family(), case_id="case_synth00002", created_year=2026).case
    first = export_level1(one, hpo_version="2026-12-09", created="2026-12-23T00:00:00Z").to_json()
    second = export_level1(two, hpo_version="2026-12-09", created="2026-12-23T00:00:00Z").to_json()
    assert first == second


def test_the_content_hash_is_the_hash_of_the_content():
    from genoarch_schema import sha256_hex

    exported = export_level1(
        import_phenopacket(trio_family(), case_id="case_synth00001", created_year=2026).case, hpo_version="2026-12-09", created="2026-12-23T00:00:00Z"
    )
    parts = {"artefact": exported.artefact, "sidecar": exported.sidecar, "loss_manifest": exported.loss_manifest, "ruo_notice": exported.ruo_notice}
    assert exported.content_sha256 == sha256_hex(parts)


def test_everything_matches_the_golden_file():
    check_golden("everything.json", everything() + "\n")


SNIPPET = """
import sys
sys.path[:0] = [{package!r}, {schema!r}]
import hashlib, json
from tests.helpers import fixture_text, trio_family
from genoarch_interop import export_level1, import_phenopacket, read_vcf, gate_hgvs
case = import_phenopacket(trio_family(), case_id="case_synth00001", created_year=2026).case
out = export_level1(case, hpo_version="2026-12-09", created="2026-12-23T00:00:00Z").to_json()
vcf = json.dumps(read_vcf(fixture_text("vcf", "trio_grch38.synthetic.vcf"), include_genotypes=True).to_dict(), sort_keys=True)
print(hashlib.sha256((out + vcf).encode()).hexdigest())
"""


@pytest.mark.parametrize("seed", ["0", "1", "12345"])
def test_the_output_does_not_depend_on_the_hash_seed(seed):
    code = SNIPPET.format(schema=str(PACKAGE.parent / "genoarch_schema"), package=str(PACKAGE))
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "TMPDIR")}
    env["PYTHONHASHSEED"] = seed
    done = subprocess.run([sys.executable, "-c", code], cwd=str(PACKAGE), env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-300:]
    digests = done.stdout.split()
    assert len(digests) == 1 and len(digests[0]) == 64
    pinned = Path(__file__).resolve().parent / "golden" / "hash_seed_digest.txt"
    if os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1":
        pinned.write_text(digests[0] + "\n", encoding="utf-8")
    assert pinned.read_text(encoding="utf-8").strip() == digests[0]
