"""Hygiene: no address, credential, proxy or personal path in any package file, every fixture is plainly SYNTHETIC, and no real genomic file is present."""

import json
import re
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent
AT = chr(64)
# Patterns are built from fragments so that this file does not match its own scan.
PATTERNS = {
    "email address": re.compile(r"[A-Za-z0-9._%+-]+" + AT + r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"),
    "credentials in a URL": re.compile(r"[a-z]+://[^\s/:" + AT + r"]+:[^\s/" + AT + r"]+" + AT),
    "github token": re.compile("gh" + r"[pousr]_[A-Za-z0-9]{20,}"),
    "hugging face token": re.compile("hf" + r"_[A-Za-z0-9]{20,}"),
    "cloud access key": re.compile("AK" + "IA" + r"[0-9A-Z]{16}"),
    "api secret": re.compile("s" + "k-" + r"[A-Za-z0-9_-]{20,}"),
    "bearer token": re.compile("Bear" + "er " + r"[A-Za-z0-9._-]{20,}"),
    "private key": re.compile("-----BEGIN " + r"[A-Z ]*PRIVATE" + " KEY"),
    "personal path": re.compile(r"(?:/home/|/Users/|/root/|C:\\Users\\)(?!syn\b)[A-Za-z0-9_.-]+"),  # /home/syn is the planted, synthetic path in two fixtures
    "session path": re.compile(r"/sessions/[A-Za-z0-9_-]+"),
    "mount path": re.compile("/mnt/" + "user-data"),
    "proxy variable": re.compile(r"(?:HTTPS?|ALL)_" + r"PROXY\s*="),
    "phone number": re.compile(r"\b\d{3}[-. ]\d{3}[-. ]\d{4}\b"),
}
TEXT_SUFFIXES = {".py", ".md", ".json", ".toml", ".vcf", ".ped", ".txt", ".cfg", ".tsv"}
CACHES = {"__pycache__", ".hypothesis", ".pytest_cache", ".ruff_cache"}
OWN = [p for p in PACKAGE.rglob("*") if p.is_file() and not CACHES & set(p.relative_to(PACKAGE).parts)]
FILES = sorted(p for p in OWN if p.suffix in TEXT_SUFFIXES)


def test_there_are_files_to_scan():
    assert len(FILES) > 40


@pytest.mark.parametrize("name", sorted(PATTERNS))
def test_no_package_file_matches_the_pattern(name):
    hits = [f"{path.relative_to(PACKAGE)}:{m.start()}" for path in FILES for m in PATTERNS[name].finditer(path.read_text(encoding="utf-8"))]
    assert hits == []


def test_the_scanner_finds_what_it_is_meant_to_find():
    planted = {
        "email address": "name" + AT + "example.org",
        "credentials in a URL": "https://user:secret" + AT + "host.example/x",
        "github token": "gh" + "p_" + "a" * 24,
        "private key": "-----BEGIN " + "RSA PRIVATE" + " KEY-----",
        "personal path": "/home/" + "someone/x",
        "phone number": "555" + "-123-" + "4567",
    }
    for name, text in planted.items():
        assert PATTERNS[name].search(text), name


def test_every_fixture_is_named_synthetic():
    fixtures = [p for p in (PACKAGE / "tests" / "fixtures").rglob("*") if p.is_file()]
    assert len(fixtures) >= 10
    assert [p.name for p in fixtures if "synthetic" not in p.name] == []


def test_no_real_genomic_file_is_in_the_package():
    forbidden = {".gz", ".bgz", ".bcf", ".bam", ".cram", ".sam", ".fa", ".fasta", ".fastq", ".2bit", ".tbi", ".csi", ".bed", ".gff", ".gtf", ".zip", ".tar"}
    assert [str(p) for p in OWN if p.suffix.lower() in forbidden] == []


@pytest.mark.parametrize("path", sorted((PACKAGE / "tests" / "fixtures").rglob("*.vcf")), ids=lambda p: p.name)
def test_a_vcf_fixture_is_tiny_and_uses_only_synthetic_sample_names(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    records = [line for line in lines if line and not line.startswith("#")]
    assert 1 <= len(records) <= 40 and path.stat().st_size < 20_000
    header = next((line for line in lines if line.startswith("#CHROM")), None)
    if header is not None:
        samples = header.split("\t")[9:]
        assert all(sample.startswith("SYN") for sample in samples), samples


@pytest.mark.parametrize("path", sorted((PACKAGE / "tests" / "fixtures").rglob("*.ped")), ids=lambda p: p.name)
def test_a_ped_fixture_is_tiny_and_uses_only_synthetic_ids(path):
    rows = [line.split() for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith(("#", "FID"))]
    assert 1 <= len(rows) <= 12
    assert all(row[0].startswith("SYN") for row in rows)


def test_no_package_file_is_large():
    assert [str(p.relative_to(PACKAGE)) for p in FILES if p.stat().st_size > 150_000] == []


def test_the_vectors_say_they_are_synthetic():
    doc = json.loads((PACKAGE / "vectors" / "variant_key.vectors.json").read_text(encoding="utf-8"))
    assert doc["synthetic"] is True and doc["format"] == "genoarch-interop-variant-vectors/1"
