"""SB2 sub-step 3b: HGVS validation, normalisation and the local allele register, offline, on the SYNTHETIC reference (two 180 bp contigs, four transcripts)."""

import json
import random
from pathlib import Path

import pytest
from genoarch_annotate import HgvsError, LaneNotBuilt, Reference, analyse, parse_hgvs, run_3b
from genoarch_annotate.codes import HGVS_STATUS_OF, HGVS_WARNING_CODES, SB2_MESSAGES
from genoarch_annotate.hgvs3b import equivalent_placements, normalise, shift_edit, trim_edit

DATA = Path(__file__).resolve().parent / "data"
RUN_UTC = "2026-12-23T00:00:00Z"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def reference():
    return Reference(load("synthetic_reference.json"))


CASES = load("hgvs_cases.json")["cases"]
BUILD = load("hgvs_cases.json")["case_build"]


# --- the 42 frozen cases -----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_frozen_case(reference, case):
    check, _ = analyse(reference, case["text"], case["id"], case.get("origin", "patient"), BUILD, RUN_UTC)
    want = case["expect"]
    assert check["status"] == want["status"]
    assert sorted(check["codes"]) == sorted(want.get("codes", []))
    for field in ("key", "canonical"):
        if field in want:
            assert check.get(field) == want[field]
    if "candidates" in want:
        assert check["candidates"] == want["candidates"]
    if want["status"] in ("INVALID", "UNRESOLVED", "OUT_OF_DOMAIN", "NOT_AN_ALLELE"):
        assert not check.get("key")  # a string that is not checked as an allele gets no key


def test_every_code_a_case_expects_is_in_the_registry():
    known = set(HGVS_STATUS_OF) | set(HGVS_WARNING_CODES)
    for case in CASES:
        assert set(case["expect"].get("codes", [])) <= known, case["id"]


# --- grammar and the never-repair rule ------------------------------------------------------------------------------------------------
def test_the_reference_base_is_checked_and_never_repaired(reference):
    check, _ = analyse(reference, "SYNT_000001.1:c.4G>T", "x", "patient", BUILD, RUN_UTC)  # the base at c.4 is C
    assert check["status"] == "INVALID" and check["codes"] == ["HGVS_REF_MISMATCH"] and not check.get("key")


@pytest.mark.parametrize("text", ["", "c.4C>T", "SYNT_000001.1:c.4C>", "SYNT_000001.1:c.xyz", "SYNT_000001.1:q.4C>T"])
def test_text_outside_the_grammar_is_refused_with_a_syntax_code(text):
    with pytest.raises(HgvsError) as caught:
        parse_hgvs(text)
    assert caught.value.code in ("HGVS_SYNTAX", "HGVS_OUT_OF_DOMAIN")


@pytest.mark.parametrize("text", ["SYNT_000001.1:c.4_7inv", "SYNT_000001.1:c.4_5[3]"])
def test_constructs_outside_the_subset_are_out_of_domain(text):
    with pytest.raises(HgvsError) as caught:
        parse_hgvs(text)
    assert caught.value.code == "HGVS_OUT_OF_DOMAIN"


def test_a_version_is_never_assumed(reference):
    check, _ = analyse(reference, "SYNT_000001:c.4C>T", "x", "patient", BUILD, RUN_UTC)
    assert check["status"] == "UNRESOLVED" and check["codes"] == ["HGVS_UNVERSIONED"]


def test_a_case_build_other_than_the_pinned_one_has_no_offline_coordinates(reference):
    check, _ = analyse(reference, "SYNT_000001.1:c.4C>T", "x", "patient", "GRCh38", RUN_UTC)
    assert check["status"] == "UNRESOLVED" and check["codes"] == ["HGVS_NO_COORDS_FOR_BUILD"]


# --- normalisation: independent oracle on the synthetic contigs ---------------------------------------------------------------------
def test_shift_agrees_with_brute_force_placement_on_both_contigs(reference):
    rng = random.Random(24)
    checked = 0
    for contig in reference.contigs.values():
        sequence = contig.sequence
        for _ in range(150):
            size = rng.choice([1, 1, 2, 3])
            if rng.random() < 0.5:  # deletion
                a = rng.randrange(0, len(sequence) - size)
                edit = (a, a + size, "")
            else:  # insertion, in a repeat half of the time so that shifting matters
                a = rng.randrange(1, len(sequence) - 1)
                alt = "".join(rng.choice("ACGT") for _ in range(size)) if rng.random() < 0.5 else (sequence[a - size : a] if a >= size else "A")
                edit = (a, a, alt)
            trimmed = trim_edit(sequence, *edit)
            if trimmed[0] == trimmed[1] and not trimmed[2]:
                continue
            placements = equivalent_placements(sequence, *trimmed)
            left = shift_edit(sequence, *trimmed, "left")
            right = shift_edit(sequence, *trimmed, "right")
            assert left[0] == min(placements) and right[0] == max(placements), (edit, placements, left, right)
            applied = lambda e: sequence[: e[0]] + e[2] + sequence[e[1] :]  # noqa: E731
            assert applied(left) == applied(trimmed) == applied(right)  # the same sequence is produced wherever the edit is placed
            checked += 1
    assert checked > 200


def test_vcf_key_is_left_aligned_and_anchored(reference):
    contig = reference.contigs["SYNC_000001.1"]
    parts, trimmed, left = normalise(contig.sequence, 34, 35, "T")  # a substitution keeps its place
    assert parts == (35, contig.sequence[34], "T") and trimmed == left


# --- the register and the run --------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def full_run(reference):
    items = [{"ref": c["id"], "text": c["text"], "origin": c.get("origin", "patient")} for c in CASES]
    return run_3b(reference, items, case_id="SYN-0002", build=BUILD, run_utc=RUN_UTC)


def test_one_allele_per_key_and_counts_conserve(full_run):
    counts = full_run["counts"]
    keys = {c["key"] for c in full_run["checks"] if c.get("key")}
    assert counts["in"] == len(CASES) == len(full_run["checks"])
    assert counts["alleles"] == len(full_run["alleles"]) == len(keys)
    assert sum(counts["by_status"].values()) == counts["in"]
    assert counts["keyed"] == sum(1 for c in full_run["checks"] if c.get("key"))
    assert all(allele["vrs"] is None and allele["caid"] is None for allele in full_run["alleles"])  # no registry lane in this release


def test_every_allele_lists_the_refs_that_reached_it_and_the_edges_say_so(full_run):
    edges = {(e["from"], e["to"]) for e in full_run["graph_edges"]}
    for allele in full_run["alleles"]:
        assert allele["refs"] and allele["forms"][-1]["kind"] == "vcf" and allele["forms"][-1]["text"] == allele["key"]
        assert {(ref, allele["key"]) for ref in allele["refs"]} <= edges
    assert all(edge["type"] == "same_allele" and edge["source"] == "3b" for edge in full_run["graph_edges"])


def test_different_spellings_of_one_change_land_on_one_allele(full_run):
    by_ref = {c["ref"]: c for c in full_run["checks"]}
    assert by_ref["B04"]["key"] == by_ref["B05"]["key"]  # c.6del and the VCF key of the same deletion
    allele = next(a for a in full_run["alleles"] if "B04" in a["refs"])
    assert {"B04", "B05"} <= set(allele["refs"]) and any(f.get("as_written") for f in allele["forms"])


def test_abstentions_use_the_exact_messages_and_name_their_items(full_run):
    from genoarch_interop import detect_shape

    assert full_run["abstentions"]
    for row in full_run["abstentions"]:
        assert detect_shape(row) == "code_message_resolves" and row["refs"] and row["code"] in SB2_MESSAGES
    assert full_run["verdict"] == "partial"


def test_the_five_item_demo_matches_the_frozen_output(reference):
    frozen = load("case_3b_output.example.json")
    items = [{"ref": c["id"], "text": c["text"], "origin": c["origin"]} for c in CASES if c["id"] in ("B04", "B05", "B16", "B20", "B35")]
    out = run_3b(reference, items, case_id="SYN-0002", build=BUILD, run_utc=RUN_UTC)
    for mine, want in zip(out["checks"], frozen["checks"]):
        assert (mine["ref"], mine["status"], mine["codes"], mine.get("key"), mine.get("canonical")) == (
            want["ref"],
            want["status"],
            want["codes"],
            want.get("key"),
            want.get("canonical"),
        )
    assert [(a["key"], a["forms"], a["refs"]) for a in out["alleles"]] == [(a["key"], a["forms"], a["refs"]) for a in frozen["alleles"]]
    assert [(a["code"], a["message"], a["refs"]) for a in out["abstentions"]] == [(a["code"], a["message"], a["refs"]) for a in frozen["abstentions"]]
    assert out["graph_edges"] == frozen["graph_edges"] and out["verdict"] == frozen["verdict"]


def test_canonical_text_is_a_fixed_point(reference, full_run):
    """Feeding the canonical text back in gives the same key and no warning: normalisation is idempotent."""
    for check in full_run["checks"]:
        if check["status"] in ("VALID", "VALID_NORMALIZED", "VALID_ASSUMED") and check["canonical"] != check["key"]:
            again, _ = analyse(reference, check["canonical"], "again", "patient", BUILD, RUN_UTC)
            assert again["key"] == check["key"] and again["status"] == "VALID", (check["ref"], again)


def test_the_service_and_registry_lanes_are_not_built(reference):
    with pytest.raises(LaneNotBuilt):
        run_3b(reference, [], case_id="x", build=BUILD, run_utc=RUN_UTC, lanes={"service": "on"})
    with pytest.raises(LaneNotBuilt):
        run_3b(reference, [], case_id="x", build=BUILD, run_utc=RUN_UTC, lanes={"registry_read": "on"})
    assert run_3b(reference, [], case_id="x", build=BUILD, run_utc=RUN_UTC, lanes={"service": "off"})["counts"]["in"] == 0
