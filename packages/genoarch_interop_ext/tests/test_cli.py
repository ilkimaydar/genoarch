"""SF4 task 10: the command line. Exit status 0 passes, 1 is a failed check or gate, 2 is bad input."""

import io
import json
from pathlib import Path

import pytest
from genoarch_interop_ext import build_document, dump_document
from genoarch_interop_ext.cli import main

from .helpers import PACKAGE_DIR, load_example

COMMITTED = PACKAGE_DIR / "openapi" / "openapi.v1.json"
ABSENT_NAME = "absent-input.json"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    status = main([str(a) for a in argv], out=out, err=err)
    return status, out.getvalue(), err.getvalue()


def test_the_committed_openapi_document_is_the_one_the_builder_writes(tmp_path):
    target = tmp_path / "openapi.json"
    status, _, _ = run("build-openapi", "--out", target)
    assert status == 0
    assert target.read_text(encoding="utf-8") == COMMITTED.read_text(encoding="utf-8") == dump_document(build_document())


def test_build_without_out_writes_the_document_to_the_output_stream():
    status, out, _ = run("build-openapi")
    assert status == 0 and out == COMMITTED.read_text(encoding="utf-8")


def test_check_passes_for_the_committed_document_and_fails_for_a_broken_one(tmp_path):
    status, out, _ = run("check-openapi", COMMITTED)
    assert status == 0 and out.strip().endswith("openapi check: PASS")
    broken = json.loads(COMMITTED.read_text(encoding="utf-8"))
    del broken["info"]
    path = tmp_path / "broken.json"
    path.write_text(json.dumps(broken), encoding="utf-8")
    status, out, _ = run("check-openapi", path)
    assert status == 1 and out.strip().endswith("openapi check: FAIL")


def test_the_diff_gate_passes_the_same_document_and_fails_a_removed_property(tmp_path):
    status, out, _ = run("diff-openapi", COMMITTED, COMMITTED, "--today", "2026-12-25")
    assert status == 0 and json.loads(out)["ok"] is True
    changed = json.loads(COMMITTED.read_text(encoding="utf-8"))
    schema = changed["components"]["schemas"]["CaseSpec"]
    del schema["properties"][sorted(schema["properties"])[0]]
    path = tmp_path / "new.json"
    path.write_text(json.dumps(changed), encoding="utf-8")
    status, out, _ = run("diff-openapi", COMMITTED, path, "--today", "2026-12-25")
    report = json.loads(out)
    assert status == 1 and report["ok"] is False and "S06_PROPERTY_REMOVED" in {f["rule"] for f in report["findings"]}


def test_the_diff_gate_needs_a_date_because_nothing_here_reads_a_clock():
    status, _, _ = run("diff-openapi", COMMITTED, COMMITTED)
    assert status == 2


def test_a_bad_date_or_a_missing_file_is_bad_input_and_prints_no_path():
    status, _, err = run("diff-openapi", COMMITTED, COMMITTED, "--today", "not-a-date")
    assert status == 2 and "error:" in err
    status, _, err = run("check-openapi", ABSENT_NAME)
    assert status == 2 and ABSENT_NAME not in err


def test_import_check_runs_the_server_library_on_the_users_side(tmp_path):
    good = tmp_path / "trio.json"
    good.write_text(json.dumps(load_example("family_trio.input.synthetic.json")), encoding="utf-8")
    status, out, _ = run("import-check", "phenopacket-v2", good)
    assert status == 0 and json.loads(out)["ok"] is True
    vcf = tmp_path / "one.vcf"
    vcf.write_text(
        "##fileformat=VCFv4.2\n##contig=<ID=7,length=159345973>\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n7\t100000100\t.\tC\tT\t.\t.\t.\n",
        encoding="utf-8",
    )
    status, out, _ = run("import-check", "vcf", vcf)
    assert status == 0 and json.loads(out) == {"codes": [], "ok": True, "profile": "vcf"}


def test_import_check_fails_for_a_bad_file_and_refuses_a_profile_it_cannot_check(tmp_path):
    bad = tmp_path / "bad.vcf"
    bad.write_text("this is not a variant file\n", encoding="utf-8")
    status, out, _ = run("import-check", "vcf", bad)
    assert status == 1 and json.loads(out)["ok"] is False and json.loads(out)["codes"]
    status, _, err = run("import-check", "unknown-profile", bad)
    assert status == 2 and "SdkError" in err
    not_json = tmp_path / "not.json"
    not_json.write_text("{", encoding="utf-8")
    status, _, _ = run("import-check", "phenopacket-v2", not_json)
    assert status == 2


def test_the_notebook_command_writes_the_notebook_and_its_lock(tmp_path):
    notebook, lock = tmp_path / "run.ipynb", tmp_path / "requirements.lock"
    status, out, _ = run("notebook", "run_abc123", "--out", notebook, "--lock-out", lock, "--pin", "httpx=0.29.0", "--pin", "pydantic=2.14.4")
    assert status == 0 and out.startswith("content_sha256 ")
    document = json.loads(notebook.read_text(encoding="utf-8"))
    assert document["nbformat"] == 4 and document["nbformat_minor"] == 5
    lines = lock.read_text(encoding="utf-8").splitlines()
    assert lines == sorted(lines) and {"httpx==0.29.0", "pydantic==2.14.4"} <= set(lines)


def test_the_notebook_command_refuses_a_bad_run_id_and_a_bad_pin(tmp_path):
    out_path, lock_path = tmp_path / "n.ipynb", tmp_path / "l.lock"
    status, _, err = run("notebook", "bad id", "--out", out_path, "--lock-out", lock_path)
    assert status == 2 and "NotebookError" in err and not Path(out_path).exists()
    status, _, _ = run("notebook", "run_abc123", "--out", out_path, "--lock-out", lock_path, "--pin", "no-equals-sign")
    assert status == 2 and not Path(out_path).exists()


@pytest.mark.parametrize("argv", [[], ["no-such-command"]])
def test_an_unknown_command_is_bad_input(argv):
    status, _, _ = run(*argv)
    assert status == 2
