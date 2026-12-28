"""Shipped examples: every input is labelled SYNTHETIC, the copies of the spec files are byte-identical, and nothing identifying or secret-shaped is in the
package."""

import json
import os
import re
from pathlib import Path

import pytest

from ._helpers import EXAMPLES, ORACLE_DIR, PACKAGE_DIR

# The spec folder is outside the repository: GENOARCH_SPEC_DIR names the planning `stages` folder; without it the byte comparison is skipped with its reason.
_SPEC_ROOT = os.environ.get("GENOARCH_SPEC_DIR", "")
SPEC_DIR = Path(_SPEC_ROOT) / "S20_examples" if _SPEC_ROOT else None
INPUT_TEXT = [
    "synthetic_sv.vcf",
    "synthetic_dosage_snapshot.tsv",
    "synthetic_gnomad_sv_replay.tsv",
    "synthetic_caller2.cnv.bed",
    "toy_genes.tsv",
    "toy_recurrent_regions.tsv",
]
COPIES = [
    (EXAMPLES, "synthetic_sv.vcf", "synthetic_sv.vcf"),
    (EXAMPLES, "synthetic_dosage_snapshot.tsv", "synthetic_dosage_snapshot.tsv"),
    (EXAMPLES, "s20_reference.py.txt", "s20_reference.py"),
    (ORACLE_DIR, "S20_worked_example.synthetic.json", "S20_worked_example.synthetic.json"),
    (ORACLE_DIR, "clinvar_cnv_label_counts.tsv", "clinvar_cnv_label_counts.tsv"),
]
AT, DOT = chr(64), chr(46)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+" + AT + r"[A-Za-z0-9-]+" + re.escape(DOT) + r"[A-Za-z]{2,}")
SECRET_SHAPES = [
    "gh" + "p_[A-Za-z0-9]{20,}",
    "github" + "_pat_",
    "AK" + "IA[A-Z0-9]{12,}",
    "x" + "ox[abp]-",
    "s" + "k-[A-Za-z0-9]{20,}",
    "ey" + "J[A-Za-z0-9_-]{20,}",
    "BEGIN (RSA |EC |OPENSSH )?PRIVATE" + " KEY",
    "Bear" + "er [A-Za-z0-9._-]{20,}",
    "[A-Za-z0-9+/]{40,}={0,2}",
]
PROXY_SHAPES = ["prox" + "y[.-][a-z0-9.-]+[.][a-z]{2,}", "[a-z0-9-]+[.]prox" + "y[.]", "10[.]\\d+[.]\\d+[.]\\d+:\\d{4}", "http" + "s?://"]


def package_texts():
    for path in sorted(PACKAGE_DIR.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix in {".py", ".json", ".tsv", ".vcf", ".bed", ".md", ".toml", ".txt"}:
            yield path, path.read_text(encoding="utf-8")


@pytest.mark.parametrize("name", INPUT_TEXT)
def test_every_input_table_says_synthetic_at_the_top(name):
    head = "\n".join((EXAMPLES / name).read_text(encoding="utf-8").splitlines()[:6])
    assert "SYNTHETIC" in head


@pytest.mark.parametrize("name", ["case.synthetic.json", "case_multicaller.synthetic.json"])
def test_case_files_carry_the_header_and_a_synthetic_case_label(name):
    data = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    assert data["header"] == "SYNTHETIC, not a real person" and re.fullmatch(r"SYN-\d{4}", data["input"]["case_id"])


@pytest.mark.parametrize("folder, name, original", COPIES, ids=[c[1] for c in COPIES])
def test_copies_of_the_spec_files_are_byte_identical(folder, name, original):
    if SPEC_DIR is None or not SPEC_DIR.is_dir():
        pytest.skip("GENOARCH_SPEC_DIR is not set, or it holds no S20_examples folder; it must name the planning `stages` folder, which contains S20_examples/")
    if not (SPEC_DIR / original).is_file():
        pytest.skip(f"GENOARCH_SPEC_DIR must name the planning `stages` folder, whose S20_examples/ folder holds {original}; this folder does not (VER26-002)")
    assert (folder / name).read_bytes() == (SPEC_DIR / original).read_bytes()


def test_no_email_shaped_text_anywhere_in_the_package():
    found = [(str(p.relative_to(PACKAGE_DIR)), m.group()) for p, text in package_texts() for m in EMAIL.finditer(text)]
    assert found == []


def test_no_token_shaped_or_proxy_shaped_text_anywhere_in_the_package():
    found = []
    for path, text in package_texts():
        for shape in SECRET_SHAPES + PROXY_SHAPES:
            for m in re.finditer(shape, text):
                if re.fullmatch(r"[0-9a-f]+", m.group()):
                    continue  # a hex digest (sha256 and the like) is a fingerprint of data, not a secret
                found.append((str(path.relative_to(PACKAGE_DIR)), shape[:12], m.group()[:30]))
    assert found == []


def test_the_package_metadata_names_no_person():
    text = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert "authors" not in text and 'name = "genoarch-svcnv"' in text and 'version = "0.1.0"' in text
