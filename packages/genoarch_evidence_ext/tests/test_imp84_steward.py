"""IMP84 steward tests: each test is named after the review finding it makes permanent and failed on the base branch (see the commit message of its fix).

SYNTHETIC data only: nothing here is a real person's data.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

import pytest
from genoarch_connectors import ReplayTransport, fetch
from genoarch_connectors.errors import ParseError
from genoarch_connectors.fixtures_io import SYNTHETIC, Fixture
from genoarch_connectors.wire import Response
from genoarch_curation import BridgeInput, PointTables, S03Variant, bridge, score_variants
from genoarch_evidence_ext import (
    ConstraintRow,
    CspecSpecifications,
    HaploRow,
    ReleaseInfo,
    Transcription,
    choose_release,
    draft_case_evidence,
    gene_context,
    retrieve_splice_scores,
    review_output,
    synthetic_response_body,
)

from .helpers import AS_OF, PACKAGE, accepted_workspace, clock, example_doc, splice_transport

FIXED_AS_OF_MESSAGE = "as_of must be a calendar date written YYYY-MM-DD"
BAD_AS_OF = ["20260101", "2026-W01-1", "2026-1-1", "2026-01-01T00:00", " 2026-01-01", "typed-by-the-caller-1", ""]


# ---- VER21-012: one strict day reader for the as-of text and the release dates of the gnomAD context -----------------------------------------------
@pytest.mark.parametrize("as_of", BAD_AS_OF)
def test_ver21_012_choose_release_reads_only_yyyy_mm_dd_and_repeats_no_text(as_of):
    with pytest.raises(ValueError) as caught:
        choose_release(as_of)
    assert str(caught.value) == FIXED_AS_OF_MESSAGE


@pytest.mark.parametrize("as_of", BAD_AS_OF)
def test_ver21_012_gene_context_reads_only_yyyy_mm_dd_and_repeats_no_text(as_of):
    with pytest.raises(ValueError) as caught:
        gene_context(["HGNC:1"], [], [], as_of=as_of)
    assert str(caught.value) == FIXED_AS_OF_MESSAGE


def test_ver21_012_a_release_listed_with_a_date_not_written_yyyy_mm_dd_is_not_dated():
    # On Python 3.11 and later date.fromisoformat reads 2026-W01-1 as 2025-12-29 (3.10 refuses it): the answer must not depend on the interpreter.
    odd = ReleaseInfo("vOdd", "2026-W01-1", True, 0.40, "SYNTHETIC")
    plain = ReleaseInfo("vPlain", "2025-12-01", True, 0.40, "SYNTHETIC")
    out = choose_release("2026-01-15", (odd, plain))
    assert out["release"] is plain and out["refused"] == ["vOdd"] and out["abstention"] is None
    undated_run = choose_release(None, (odd, plain))
    assert undated_run["release"] is plain and undated_run["refused"] == []


def test_ver21_012_an_empty_release_list_abstains_and_does_not_raise():
    out = choose_release(None, ())
    assert out["release"] is None and out["refused"] == []
    assert out["abstention"]["code"] == "NO_RELEASE_LISTED"
    assert out["abstention"]["resolves_with"] == ["supply_release_list"]
    assert "none" not in out["abstention"]["message"].split()  # the sentence does not name a date that was never given


def test_ver21_012_a_dated_run_with_an_empty_release_list_keeps_its_earlier_refusal_word():
    out = choose_release("2026-01-01", ())
    assert out["release"] is None and out["abstention"]["code"] == "ASOF_BEFORE_FIRST_RELEASE"


def test_ver21_012_gene_context_without_any_release_shows_the_abstention_for_every_gene():
    context = gene_context(
        ["HGNC:2", "HGNC:1"], [ConstraintRow("HGNC:1", "v4.1.1", 0.1)], [HaploRow("HGNC:1", "2026-06-01", 3)], as_of=None, releases=()
    )
    assert [g["hgnc_id"] for g in context["genes"]] == ["HGNC:1", "HGNC:2"]
    for gene in context["genes"]:
        assert gene["constraint"]["reading"] == "no_value" and gene["constraint"]["notes"][0]["code"] == "NO_RELEASE_LISTED"
        assert gene["adds_points"] is False


# ---- VER21-013: the risk-ledger entry of the sibling output stays in the output of this package -----------------------------------------------------
def test_ver21_013_the_splice_retrieval_keeps_the_ledger_entry_of_the_4b_output_on_every_path():
    variants = [S03Variant.from_dict(v) for v in example_doc()["variants"]]
    kw = dict(clock=clock, release="SYN-REL-1", as_of=AS_OF)
    paths = [
        ("academic_nc", retrieve_splice_scores(variants, splice_transport(), licence_mode="academic_nc", egress_gate_passed=True, **kw)),  # scored
        ("open_only", retrieve_splice_scores(variants, splice_transport(), licence_mode="open_only", egress_gate_passed=True, **kw)),  # source refused
        ("academic_nc", retrieve_splice_scores(variants, splice_transport(), licence_mode="academic_nc", egress_gate_passed=False, **kw)),  # egress gate
        ("academic_nc", retrieve_splice_scores(variants, ReplayTransport([]), licence_mode="academic_nc", egress_gate_passed=True, **kw)),  # no row
    ]
    for mode, out in paths:
        sibling = score_variants(variants, [], licence_mode=mode, operator_profile="non_commercial_org", as_of=AS_OF)["risk_ledger"]
        assert out["risk_ledger"] == sibling and sibling["stage"] == "4b" and sibling["guarantee"] == "none"


def test_ver21_013_the_4f_draft_output_keeps_the_ledger_entry():
    inp = BridgeInput.from_dict(dict(example_doc()["svi"]["bridge"], as_of=AS_OF))
    tables = PointTables(ruleset="SYN", ps2={"L_mid": 2})
    assert draft_case_evidence(inp, tables)["risk_ledger"] == bridge(inp, tables)["risk_ledger"] == {"stage": "4f", "guarantee": "none"}


def test_ver21_013_the_4g_review_output_keeps_the_ledger_entry():
    ws, _ = accepted_workspace()
    at = "2026-12-11T00:00:00Z"
    assert review_output(ws, at, {})["risk_ledger"] == ws.output(at)["risk_ledger"] == {"stage": "4g", "guarantee": "none"}


# ---- VER21-021: the command of the README runs as written -------------------------------------------------------------------------------------------
def test_ver21_021_the_readme_command_runs_as_written_from_the_repository_root_and_prints_the_golden_text():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    found = re.search(r"^ {4}PYTHONPATH=(\S+) \\\n {8}python -m genoarch_evidence_ext\.worked_example (\S+)$", readme, re.M)
    assert found is not None, "the README shows the PYTHONPATH line before the command"
    path_value, input_file = found.groups()
    # Only the PYTHONPATH of the README is given to the child process: the path setup of the test run (conftest) does not help it.
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": path_value}
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_evidence_ext.worked_example", input_file], cwd=PACKAGE.parents[1], env=env, capture_output=True, timeout=120
    )
    assert done.returncode == 0 and done.stderr == b""
    assert done.stdout == (PACKAGE / "examples" / "example_output.golden.txt").read_bytes()


# ---- IMP84-N01: the day of a transcription and the date of a listed specification are read only as YYYY-MM-DD (same class as VER21-001 and VER21-012) ----
NOT_A_YYYY_MM_DD_DAY = ["20261201", "2026-W49-1", "2026-12-1", " 2026-12-01", "2026-12-01T00:00", "not a day", ""]


@pytest.mark.parametrize("day", NOT_A_YYYY_MM_DD_DAY)
def test_imp84_n01_a_transcription_day_must_be_written_yyyy_mm_dd(day):
    assert Transcription("rev_A", "SYN-CITE-1", day, {"L_high": 4}, {}, {}).complete() is False


def test_imp84_n01_a_transcription_written_yyyy_mm_dd_is_complete():
    assert Transcription("rev_A", "SYN-CITE-1", "2026-12-01", {"L_high": 4}, {}, {}).complete() is True


def _listed_with_date(published):
    spec = [{"spec_id": "SYN-SPEC-1", "gene": "GENE_A", "version": "1.0", "published": published, "status": "released"}]
    fixture = Fixture(
        kind=SYNTHETIC,
        fixture_id="syn_cspec_n01",
        adapter=CspecSpecifications.name,
        request=CspecSpecifications().build_request(gene="GENE_A"),
        response=Response(200, (("content-type", "application/json"),), synthetic_response_body(spec)),
        header={},
    )
    return fetch(CspecSpecifications(), ReplayTransport([fixture]), clock=clock, gene="GENE_A")


@pytest.mark.parametrize("published", ["20260301", "2026-W10-1", "2026-3-1", " 2026-03-01", "2026-03-01T00:00", "not a day"])
def test_imp84_n01_a_listed_specification_date_must_be_written_yyyy_mm_dd(published):
    with pytest.raises(ParseError) as caught:
        _listed_with_date(published)
    assert str(caught.value) == "a specification date is not a day"


def test_imp84_n01_a_listed_specification_date_written_yyyy_mm_dd_is_read():
    assert [s.published for s in _listed_with_date("2026-03-01").specifications] == ["2026-03-01"]
