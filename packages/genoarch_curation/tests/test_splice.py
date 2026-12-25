"""Sub-step 4b: the router, the lane gate, score retrieval, the BYO importer and the PP3/BP4 layer, on the SB4 reference cases (A1 to A5)."""

from __future__ import annotations

import hashlib
import random

import pytest
from genoarch_curation import (
    DEFAULT_SOURCES,
    ContractError,
    PinnedScoreFile,
    S03Variant,
    ScoreRow,
    admitted_sources,
    check_against_register,
    code_of,
    evaluate_splice,
    has_sequence_field,
    import_byo_scores,
    lane_table,
    refusal_reason,
    score_variants,
)
from genoarch_curation.splice import SCORE_FILE_HEADER
from genoarch_resources import Pin, Register

from .helpers import DIGEST, OTHER, REGISTER_SEED, VARIANT, load, rows_of, variant_of

CASES = load("sb4_4b_cases.json")["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_reference_case(case):
    out = score_variants(
        [variant_of(case)], rows_of(case), licence_mode=case["mode"], as_of=case.get("as_of"), filled_slots={VARIANT: case.get("slots_filled", [])}
    )
    v = out["variants"][0]
    want = case["expect"]
    assert v["route"] == want["route"]
    assert v["evidence"] == want["evidence"]
    if want["abstention"] is None:
        assert v["abstentions"] == []
    else:
        assert [(a["code"], a["detail"]) for a in v["abstentions"]] == [(want["abstention"]["code"], want["abstention"]["detail"])]
    assert v["flags"] == want.get("flags", [])
    assert not has_sequence_field(out), "A5 / G1: no nucleotide-run string anywhere in the output"


def test_the_reference_thresholds_and_calibration():
    assert code_of(0.2) == "PP3" and code_of(0.1) == "BP4" and code_of(0.15) is None and code_of(0.1000001) is None
    assert [n for n, s in DEFAULT_SOURCES.items() if s.calibrated] == ["spliceai"]


def test_lane_table_reference_rows_and_blocker_in_byo_only():
    ref = load("sb4_4b_cases.json")["lane_expect"]
    for mode, want in ref.items():
        assert admitted_sources(DEFAULT_SOURCES, mode, "non_commercial_org") == want
    assert admitted_sources(DEFAULT_SOURCES, "open_only", "non_commercial_org") == []
    assert [n for n, s in DEFAULT_SOURCES.items() if s.verdict == "BLOCKER" and s.modes != ("byo",)] == []


def test_the_commercial_operator_profile_admits_nothing_in_any_mode():
    """Decision SB4-D2 (a): a restricted source needs both the licence mode and the operator profile to allow it."""
    for mode in ("open_only", "academic_nc", "byo"):
        assert admitted_sources(DEFAULT_SOURCES, mode, "commercial") == []
    assert refusal_reason(DEFAULT_SOURCES["spliceai"], "academic_nc", "commercial") == "operator_profile"
    assert refusal_reason(DEFAULT_SOURCES["spliceai"], "open_only", "non_commercial_org") == "licence_mode"
    assert refusal_reason(DEFAULT_SOURCES["spliceai"], "made_up", "non_commercial_org") == "licence_mode"
    table = lane_table(DEFAULT_SOURCES, "commercial", run_mode="academic_nc")
    assert all(row["admitted"] == [] for row in table["rows"]) and table["run_mode"] == "academic_nc"
    assert {r["gate"] for row in table["rows"] for r in row["refused"]} <= {"licence_mode", "operator_profile"}


def test_a_denied_run_names_the_mode_and_the_gate_in_its_message():
    case = CASES[3]  # c04, open_only
    out = score_variants([variant_of(case)], rows_of(case), licence_mode="open_only")["variants"][0]
    assert out["abstentions"][0]["message"] == "spliceai was not used: its licence allows non-commercial use only and this run is open_only."
    assert out["abstentions"][0]["resolves_with"] == ["licence_mode_change"]
    out = score_variants([variant_of(case)], rows_of(case), licence_mode="academic_nc", operator_profile="commercial")["variants"][0]
    assert out["abstentions"][0]["code"] == "LICENCE_DENIED" and "commercial operator profile" in out["abstentions"][0]["message"]


def test_a1_zero_restricted_source_evidence_over_1000_random_configurations():
    rng = random.Random(4)
    for _ in range(1000):
        mode = rng.choice(["open_only", "academic_nc", "byo"])
        profile = rng.choice(["non_commercial_org", "commercial"])
        names = rng.sample(sorted(DEFAULT_SOURCES), rng.randint(1, 3))
        rows = [ScoreRow(VARIANT, s, "R", DIGEST, "T", "GRCh38", rng.random()) for s in names]
        v = S03Variant(VARIANT, "GENE_A", "splice_region", "T", "GRCh38")
        out = score_variants([v], rows, licence_mode=mode, operator_profile=profile)["variants"][0]
        admitted = [r for r in rows if refusal_reason(DEFAULT_SOURCES[r.source], mode, profile) is None]
        if out["evidence"]:
            assert mode != "open_only" and profile == "non_commercial_org" and admitted
        calibrated = [r for r in admitted if DEFAULT_SOURCES[r.source].calibrated]
        in_band = bool(calibrated) and all(code_of(r.delta_max) is None for r in calibrated)
        assert out["evidence"] or out["abstentions"] or in_band, "no silent empty result outside the no-code band"


def test_a2_every_non_coding_class_is_without_points():
    for cls in ("deep_intronic", "utr5", "utr3", "regulatory", "intergenic"):
        v = S03Variant(VARIANT, "GENE_A", cls, "T", "GRCh38")
        out = score_variants([v], [ScoreRow(VARIANT, "spliceai", "R", DIGEST, "T", "GRCh38", 0.9)], licence_mode="academic_nc")["variants"][0]
        assert out["evidence"] == [] and out["abstentions"][0]["detail"] == "NONCODING_CLASS" and out["slots"] == []
        assert all(s["calibrated"] is False for s in out["scores"])  # shown for context only, never calibrated


def test_a3_every_score_row_has_release_hash_and_transcript():
    v = S03Variant(VARIANT, "GENE_A", "splice_region", "T", "GRCh38")
    rows = [ScoreRow(VARIANT, "spliceai", "R1", DIGEST, "T", "GRCh38", 0.3), ScoreRow(VARIANT, "pangolin", "R9", DIGEST, "T", "GRCh38", 0.4)]
    scores = score_variants([v], rows, licence_mode="academic_nc")["variants"][0]["scores"]
    assert len(scores) == 2
    assert all(s["release"] and s["transcript"] and len(s["sha256"]) == 64 for s in scores)
    assert {s["source"]: s["calibrated"] for s in scores} == {"spliceai": True, "pangolin": False}


def test_a4_a_build_or_transcript_mismatch_abstains():
    v = S03Variant(VARIANT, "GENE_A", "splice_region", "T", "GRCh38")
    for row in (
        ScoreRow(VARIANT, "spliceai", "R", DIGEST, "OTHER", "GRCh38", 0.9),
        ScoreRow(VARIANT, "spliceai", "R", DIGEST, "T", "GRCh37", 0.9),
        ScoreRow(VARIANT, "spliceai", "R", DIGEST, None, "GRCh38", 0.9),
    ):
        out = score_variants([v], [row], licence_mode="academic_nc")["variants"][0]
        assert out["evidence"] == [] and out["abstentions"][0]["detail"] == "TRANSCRIPT_MISMATCH" and out["scores"] == []


def test_slots_are_opened_for_scored_variants_only_and_never_filled_by_code():
    v = S03Variant(VARIANT, "GENE_A", "splice_region", "T", "GRCh38")
    out = score_variants([v], [], licence_mode="academic_nc")["variants"][0]
    assert [(s["code"], s["state"]) for s in out["slots"]] == [("PVS1_Strength", "person_entered"), ("BP7", "person_entered"), ("PS1", "person_entered")]
    canonical = S03Variant(VARIANT, "GENE_A", "canonical_splice", "T", "GRCh38")
    assert score_variants([canonical], [], licence_mode="academic_nc")["variants"][0]["slots"] == []


def test_no_overlap_flag_without_evidence_or_without_a_filled_slot():
    v = S03Variant(VARIANT, "GENE_A", "splice_region", "T", "GRCh38")
    mid = ScoreRow(VARIANT, "spliceai", "R", DIGEST, "T", "GRCh38", 0.15)
    assert score_variants([v], [mid], licence_mode="academic_nc", filled_slots={VARIANT: ["BP7"]})["variants"][0]["flags"] == []
    hi = ScoreRow(VARIANT, "spliceai", "R", DIGEST, "T", "GRCh38", 0.5)
    assert score_variants([v], [hi], licence_mode="academic_nc")["variants"][0]["flags"] == []


def test_the_walker_date_boundary_and_the_input_checks():
    v = S03Variant(VARIANT, "GENE_A", "splice_region", "T", "GRCh38")
    row = ScoreRow(VARIANT, "spliceai", "R", DIGEST, "T", "GRCh38", 0.5)
    assert score_variants([v], [row], licence_mode="academic_nc", as_of="2023-06-21")["variants"][0]["abstentions"][0]["code"] == "RULE_NOT_YET_PUBLISHED"
    assert score_variants([v], [row], licence_mode="academic_nc", as_of="2023-06-22")["variants"][0]["evidence"] == [{"code": "PP3", "points": 1}]
    with pytest.raises(ContractError):
        score_variants([v], [row], licence_mode="free_for_all")
    with pytest.raises(ContractError):
        score_variants([v], [row], licence_mode="byo", operator_profile="academic")
    with pytest.raises(ContractError):
        score_variants([v], [ScoreRow(VARIANT, "mystery", "R", DIGEST, "T", "GRCh38", 0.5)], licence_mode="byo")
    with pytest.raises(ValueError):
        score_variants([v], [row], licence_mode="byo", as_of="not-a-date")


def test_the_risk_ledger_makes_no_guarantee_and_names_the_calibrated_source():
    out = score_variants([], [], licence_mode="byo")
    assert out["risk_ledger"]["guarantee"] == "none" and out["risk_ledger"]["calibrated_sources"] == ["spliceai"]
    assert out["notice"].startswith("Research use only")


# ---- retrieval -----------------------------------------------------------------------------------------------------------------------------
def _file(rows):
    return ("\t".join(SCORE_FILE_HEADER) + "\n" + "".join("\t".join(map(str, r)) + "\n" for r in rows)).encode()


def _pin(data, **kw):
    return Pin(path="syn.tsv", sha256=kw.get("sha256", hashlib.sha256(data).hexdigest()), size=kw.get("size", len(data)))


def test_a_pinned_score_file_is_read_when_its_pin_holds():
    data = _file([(VARIANT, "T", "GRCh38", 0.31), (OTHER, "T", "GRCh38", 0.05)])
    f = PinnedScoreFile.load("spliceai", "SYN-R1", data, _pin(data))
    assert f.problem is None and len(f.rows) == 2 and f.sha256 == hashlib.sha256(data).hexdigest()
    assert [r.delta_max for r in f.lookup(VARIANT)] == [0.31] and f.lookup("9-9-A-C") == []


@pytest.mark.parametrize(
    "bad, problem",
    [
        (b"variant\ttranscript\tbuild\tscore\n", "SOURCE_SCHEMA_CHANGED"),
        (_file([("not a key", "T", "GRCh38", 0.3)]), "BAD_ROW"),
        (_file([(VARIANT, "T", "GRCh99", 0.3)]), "BAD_ROW"),
        (_file([(VARIANT, "T", "GRCh38", 1.5)]), "BAD_ROW"),
        (_file([(VARIANT, "T", "GRCh38", "abc")]), "BAD_ROW"),
        (b"", "SOURCE_SCHEMA_CHANGED"),
    ],
)
def test_a_score_file_that_is_not_what_it_claims_reads_as_empty(bad, problem):
    f = PinnedScoreFile.load("spliceai", "SYN-R1", bad, _pin(bad))
    assert f.problem == problem and f.rows == ()


def test_a_hash_or_size_mismatch_leaves_the_file_empty_and_the_run_continues_with_no_row():
    data = _file([(VARIANT, "T", "GRCh38", 0.31)])
    for pin in (_pin(data, sha256="0" * 64), _pin(data, size=len(data) + 1)):
        f = PinnedScoreFile.load("spliceai", "SYN-R1", data, pin)
        assert f.problem == "HASH_MISMATCH" and f.rows == ()
        v = S03Variant(VARIANT, "GENE_A", "splice_region", "T", "GRCh38")
        assert score_variants([v], f.lookup(VARIANT), licence_mode="academic_nc")["variants"][0]["abstentions"][0]["detail"] == "NO_ROW"


# ---- BYO -----------------------------------------------------------------------------------------------------------------------------------
def _byo(**kw):
    rec = {"variant": VARIANT, "tool": "spliceai", "version": "syn-1", "annotation": "syn-set", "build": "GRCh38", "delta_max": 0.4, "transcript": "T"}
    rec.update(kw)
    return rec


def test_a_complete_byo_file_is_scored_in_byo_mode():
    imp = import_byo_scores([_byo()], file_sha256=DIGEST)
    assert imp.rejected == () and imp.rows[0].byo and imp.rows[0].release == "byo:syn-1" and imp.rows[0].sha256 == DIGEST
    v = S03Variant(VARIANT, "GENE_A", "splice_region", "T", "GRCh38")
    assert score_variants([v], imp.rows, licence_mode="byo")["variants"][0]["evidence"] == [{"code": "PP3", "points": 1}]


def test_a_byo_row_without_provenance_is_told_what_is_missing():
    v = S03Variant(VARIANT, "GENE_A", "splice_region", "T", "GRCh38")
    for rec, missing in ((_byo(version=None, annotation=None), "version,annotation"), (_byo(tool=None), "tool"), (_byo(annotation=""), "annotation")):
        imp = import_byo_scores([rec], file_sha256=DIGEST)
        out = score_variants([v], imp.rows, licence_mode="byo")["variants"][0]
        assert out["abstentions"][0]["code"] == "BYO_PROVENANCE_MISSING" and out["abstentions"][0]["detail"] == missing and out["evidence"] == []


@pytest.mark.parametrize(
    "rec, code",
    [
        (_byo(variant="chr1:100"), "BYO_BAD_VARIANT_KEY"),
        (_byo(build="hg19"), "BYO_BAD_BUILD"),
        (_byo(delta_max=1.2), "BYO_BAD_SCORE"),
        (_byo(delta_max=True), "BYO_BAD_SCORE"),
        (_byo(delta_max=None), "BYO_BAD_SCORE"),
        ("a string", "BYO_ROW_NOT_AN_OBJECT"),
    ],
)
def test_bad_byo_rows_are_refused_with_a_code_and_no_content(rec, code):
    imp = import_byo_scores([_byo(), rec], file_sha256=DIGEST)
    assert len(imp.rows) == 1 and imp.rejected == ({"index": 1, "code": code},)


def test_a_byo_digest_must_be_a_digest():
    with pytest.raises(ContractError):
        import_byo_scores([], file_sha256="abc")


# ---- the register, the harness ---------------------------------------------------------------------------------------------------------------
def test_the_lane_classes_agree_with_the_shipped_licence_register():
    assert check_against_register(Register.from_files([REGISTER_SEED], strict=False)) == []


def test_a_register_without_the_rows_or_with_other_classes_is_reported():
    empty = Register.from_resources([])
    assert len(check_against_register(empty)) == 4  # four rows are missing: L02B-004, 006, 007 and 008
    assert check_against_register(empty, {}) == []


def test_the_evaluation_harness_reports_shares_with_wilson_intervals():
    rows, labelled = [], []
    for i, (truth, delta) in enumerate(
        [("pathogenic", 0.5), ("pathogenic", 0.4), ("pathogenic", 0.15), ("benign", 0.05), ("benign", 0.02), ("benign", 0.5), ("benign", None)]
    ):
        vid = f"2-{1000 + i}-A-C"
        labelled.append((S03Variant(vid, "GENE_A", "splice_region", "T", "GRCh38"), truth))
        if delta is not None:
            rows.append(ScoreRow(vid, "spliceai", "R", DIGEST, "T", "GRCh38", delta))
    out = evaluate_splice(labelled, rows, licence_mode="academic_nc")
    assert (out["pathogenic_given_pp3"]["k"], out["pathogenic_given_pp3"]["n"]) == (2, 3)
    assert (out["benign_given_bp4"]["k"], out["benign_given_bp4"]["n"]) == (2, 4)  # the variant with no row abstains and stays in the denominator
    assert out["abstained"] == 1 and out["label"].startswith("SYNTHETIC")
    lo, hi = out["benign_given_bp4"]["wilson95"]
    assert 0 <= lo < 0.5 < hi <= 1
    with pytest.raises(ValueError):
        evaluate_splice([(labelled[0][0], "unknown")], rows, licence_mode="byo")
