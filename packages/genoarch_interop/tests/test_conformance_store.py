"""Conformance subset against the Phenopacket Store (read-only): runs when GENOARCH_PHENOPACKET_STORE_DIR names a directory, and skips visibly otherwise.

Files are sampled as IMP01 samples them: `sorted(glob("*/*.json"))[::stride]`, with the stride from GENOARCH_STORE_STRIDE (default 100).
Nothing is copied from the store: the test reads each file, checks the package's behaviour on it and keeps only counts.
The last test prints the counts (shown without `-s` too).
"""

import json
import os
from collections import Counter
from pathlib import Path

import pytest
from genoarch_interop import IMPORT_CODES, _paths, export_level1, import_phenopacket

STORE = os.environ.get("GENOARCH_PHENOPACKET_STORE_DIR", "")
STRIDE = max(1, int(os.environ.get("GENOARCH_STORE_STRIDE", "100") or "100"))
PACKAGE = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(
    not STORE or not Path(STORE).is_dir(),
    reason="GENOARCH_PHENOPACKET_STORE_DIR is not set to a directory: the optional Phenopacket Store conformance subset did not run",
)
MIN_LENGTH = 8  # shorter strings are too generic to count as an identifier or a diagnosis string


def specific(text):
    """A string that identifies something: at least MIN_LENGTH characters and not one plain lower-case word (such as `individual`, a schema word)."""
    return len(text) >= MIN_LENGTH and not (text.isalpha() and text.islower())


def strings_that_identify(doc):
    """Packet, subject, creator and variant ids and every disease id and label of one store file: the strings that must not reach any output."""
    found = {doc.get("id"), (doc.get("subject") or {}).get("id"), (doc.get("metaData") or {}).get("createdBy")}
    for item in doc.get("diseases", []):
        found.update({(item.get("term") or {}).get("id"), (item.get("term") or {}).get("label")})
    for interpretation in doc.get("interpretations", []):
        found.add(interpretation.get("id"))
        disease = (interpretation.get("diagnosis") or {}).get("disease") or {}
        found.update({disease.get("id"), disease.get("label")})
        for gi in (interpretation.get("diagnosis") or {}).get("genomicInterpretations", []):
            descriptor = ((gi.get("variantInterpretation") or {}).get("variationDescriptor")) or {}
            found.update({descriptor.get("id"), descriptor.get("label"), descriptor.get("description")})
    return {s for s in found if isinstance(s, str) and specific(s)}


def keys_of(value, into):
    if isinstance(value, dict):
        for key, item in value.items():
            into.add(key)
            keys_of(item, into)
    elif isinstance(value, list):
        for item in value:
            keys_of(item, into)
    return into


@pytest.fixture(scope="module")
def sample():
    files = sorted(Path(STORE).glob("*/*.json"))[::STRIDE]
    rows = []
    for path in files:
        doc = json.loads(path.read_text(encoding="utf-8"))
        strict = import_phenopacket(doc, case_id="case_synth00001", created_year=2026)
        report = import_phenopacket(doc, mode="report")
        row = {"keys": keys_of(doc, set()), "identifying": strings_that_identify(doc), "strict": strict, "report": report}
        if strict.case is not None:
            exported = export_level1(strict.case, hpo_version="2026-12-09")
            again = import_phenopacket(exported.artefact, case_id="case_synth00002", created_year=2026)
            row.update(exported=exported, again=again)
        rows.append(row)
    return {"files": len(sorted(Path(STORE).glob("*/*.json"))), "rows": rows}


def test_the_sample_is_not_empty(sample):
    assert len(sample["rows"]) >= 1 and sample["files"] >= len(sample["rows"])


def test_every_file_is_imported_or_refused_with_a_named_code(sample):
    for row in sample["rows"]:
        strict = row["strict"]
        assert (strict.case is None) != (strict.refusal is None)
        assert strict.refusal is None or strict.refusal.code in IMPORT_CODES or strict.refusal.code.startswith("E_")


def test_report_mode_never_makes_a_case(sample):
    assert all(row["report"].case is None and row["report"].report["dropped"] is not None for row in sample["rows"])


def test_report_mode_names_the_reason_strict_mode_refuses_for(sample):
    for row in sample["rows"]:
        if row["strict"].refusal is not None:
            assert row["strict"].refusal.code in {finding.code for finding in row["report"].findings}
        else:
            assert row["report"].refusal is None


def test_the_terms_survive_an_export_and_a_second_import(sample):
    checked = 0
    for row in sample["rows"]:
        if "exported" in row:
            first = [(t.hpo_id, t.status) for t in row["strict"].case.phenotype_terms]
            second = [(t.hpo_id, t.status) for t in row["again"].case.phenotype_terms]
            assert sorted(first) == sorted(second)
            checked += 1
    assert checked >= 1


def test_the_loss_manifest_names_what_the_export_left_out(sample):
    for row in sample["rows"]:
        if "exported" in row:
            assert isinstance(row["exported"].loss_manifest, (list, dict)) and row["exported"].ruo_notice
            assert '"diagnosis"' not in row["exported"].to_json()


def test_no_identifying_string_of_a_file_reaches_its_case_report_or_export(sample):
    for row in sample["rows"]:
        outputs = [json.dumps(row["report"].report), repr(row["strict"]), repr(row["report"])]
        if "exported" in row:
            outputs += [row["strict"].case.model_dump_json(), row["exported"].to_json(), row["again"].case.model_dump_json()]
        text = "\n".join(outputs)
        assert [s for s in row["identifying"] if s in text] == []


def test_every_key_in_the_sample_is_a_listed_field_name(sample):
    seen = set().union(*(row["keys"] for row in sample["rows"]))
    assert sorted(seen - _paths.FIELD_NAMES) == []


def test_no_store_identifier_or_diagnosis_string_is_in_the_package(sample):
    text = "\n".join(
        p.read_text(encoding="utf-8")
        for p in sorted(PACKAGE.rglob("*"))
        if p.is_file()
        and p.suffix in {".py", ".md", ".json", ".toml", ".vcf", ".ped", ".txt", ".tsv"}
        and "__pycache__" not in p.parts
        and p.name != Path(__file__).name
    )
    strings = set().union(*(row["identifying"] for row in sample["rows"]))
    assert [s for s in strings if s in text] == []


def test_the_counts_printed_for_the_report(sample, capsys):
    rows = sample["rows"]
    shown = [row["report"].report for row in rows]
    counts = {
        "store files": sample["files"],
        "stride": STRIDE,
        "sampled": len(rows),
        "strict ok": sum(1 for row in rows if row["strict"].case is not None),
        "refused": dict(sorted(Counter(row["strict"].refusal.code for row in rows if row["strict"].refusal is not None).items())),
        "exported and re-imported": sum(1 for row in rows if "exported" in row),
        "with a keyed variant": sum(1 for report in shown if report["variants"]["keyed"]),
        "with an unresolved variant": sum(1 for report in shown if report["variants"]["unresolved"]),
        "drop-report paths in total": sum(len(report["dropped"]) for report in shown),
        "key names seen": len(set().union(*(row["keys"] for row in rows))),
    }
    with capsys.disabled():
        print("\nconformance: " + ", ".join(f"{name} {value}" for name, value in counts.items()))
    assert counts["sampled"] >= 1
