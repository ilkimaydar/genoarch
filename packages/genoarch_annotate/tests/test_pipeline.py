"""S03 end to end on the SYNTHETIC worked example: the contract, the counts, the removal reasons, as-of replay, failure paths and provenance."""

import copy
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from genoarch_annotate import ReplaySource, S03Input, S03InputError, Sources, load_fixture, run_s03, vep_region_line, vep_request
from genoarch_annotate.codes import EXCLUSION_REASONS, S03_ABSTENTION_CODES, S03_MESSAGES
from genoarch_annotate.demo import run_s03_example
from genoarch_annotate.sources import (
    SourceRateLimited,
    SourceUnavailable,
    batched,
    drop_clinvar_after,
    end_of_period,
    fetch_in_batches,
    resolve_release,
    with_retries,
)

PACKAGE = Path(__file__).resolve().parent.parent
EXAMPLE_INPUT = PACKAGE / "examples" / "s03_trio_input.synthetic.json"
EXAMPLE_FIXTURE = PACKAGE / "examples" / "s03_annotation_fixture.synthetic.json"
GOLDEN = PACKAGE / "examples" / "s03_trio_output.golden.json"


def raw_input():
    return json.loads(EXAMPLE_INPUT.read_text(encoding="utf-8"))


def fixture_text():
    return EXAMPLE_FIXTURE.read_text(encoding="utf-8")


def run(raw=None, sources=None, **kwargs):
    inp = S03Input.from_dict(raw if raw is not None else raw_input())
    sources = sources if sources is not None else Sources(**load_fixture(fixture_text(), inp.build))
    return run_s03(inp, sources, **kwargs)


def abstention_codes(result):
    return [row["code"] for row in result["abstentions"]]


# --- the worked example --------------------------------------------------------------------------------------------------------
def test_worked_example_equals_its_golden_file():
    result = run_s03_example(str(EXAMPLE_INPUT), str(EXAMPLE_FIXTURE))
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert json.dumps(result, sort_keys=True, indent=2) == json.dumps(golden, sort_keys=True, indent=2)


def test_worked_example_keeps_the_meaning_of_the_spec_output():
    result = run()
    assert result["verdict"] == "partial" and result["case_id"] == "SYN-0001"
    by_code = {row["code"]: row for row in result["abstentions"] if row["code"] == "ANCESTRY_UNDERREPRESENTED"}
    row = by_code["ANCESTRY_UNDERREPRESENTED"]
    assert row["message"].startswith("Absence from gnomAD v4.1 cannot show this variant is rare for a patient of mid ancestry")
    assert [item["quantity"] for item in row["resolves_with"]][:2] == [22461, 53922]
    assert row["variants"] == ["7-100000100-C-T"]
    de_novo = result["models"]["de_novo"]
    assert [entry["variants"] for entry in de_novo] == [["7-100000100-C-T"]]
    assert set(de_novo[0]["flags"]) >= {"pm2_withheld", "unresolved_ancestry"}  # absence is not shown to be rarity: no PM2
    comp_het = result["models"]["ar_comp_het"]
    assert len(comp_het) == 1 and comp_het[0]["phase"] == "trans_confirmed" and comp_het[0]["gene"] == "GENE_C"
    assert result["models"]["ad_inherited"] == [] and result["models"]["ar_hom"] == []
    assert [(e["id"], e["reason"]) for e in result["excluded"]] == [("2-200000200-G-A", "common_in_patient_group")]


def test_pm2_eligibility_follows_the_frequency_state_only():
    result = run()
    for variant in result["variants"]:
        assert variant["pm2_eligible"] == (variant["freq"]["state"] == "RARE_RESOLVED")
    states = {v["id"]: v["freq"]["state"] for v in result["variants"]}
    assert states["7-100000100-C-T"] == "UNRESOLVED_ANCESTRY" and states["2-200000200-G-A"] == "COMMON"


def test_every_annotation_field_carries_source_version_and_as_of():
    result = run()
    for variant in result["variants"]:
        assert variant["annotation"], variant["id"]
        for item in variant["annotation"]:
            assert item["source"] and item["version"] and item["as_of"] and item["as_of_status"] in ("exact", "approximate")
    assert {r["id"]: r["as_of_status"] for r in result["resources"]}["clinvar"] == "approximate"  # last-evaluated dates are filtered, not replayed


def test_counts_conserve_and_every_removal_has_a_reason_and_evidence():
    result = run()
    counts = result["counts"]
    removed = counts["out_of_domain"] + counts["quality_removed"] + counts["not_carried_removed"] + counts["common_removed"]
    assert counts["in"] == removed + counts["retained"] + counts["not_processed"]
    assert counts["retained"] == counts["shortlisted"] + counts["retained_no_model"]
    assert sum(counts["states"].values()) == len(result["variants"])
    assert len(result["excluded"]) == removed
    for row in result["excluded"]:
        assert row["reason"] in EXCLUSION_REASONS and row["evidence"]


def test_output_is_deterministic_and_stamped_with_a_digest():
    first, second = run(), run()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert re.fullmatch(r"[0-9a-f]{64}", first["output_digest"])


def test_the_risk_ledger_never_claims_a_guarantee_it_does_not_have():
    result = run()
    assert result["risk_ledger"]["guarantee"] == "none" and result["risk_ledger"]["reason"]
    assert [row["stratum"] for row in result["abstentions"] if row["code"] == "NO_CALIBRATION_STRATUM"] == ["ar_comp_het", "de_novo"]


def test_research_use_notice_and_no_clinical_vocabulary_in_the_output():
    text = json.dumps(run()).lower()
    assert "research use only" in text
    for word in ("pathogenic", "likely pathogenic", "benign", "acmg", "diagnosis:", "treatment", "dose"):
        assert word not in text.replace("not a diagnosis", ""), word


# --- abstentions keep one shape --------------------------------------------------------------------------------------------------
def test_every_abstention_has_the_code_message_resolves_shape_and_the_exact_message():
    from genoarch_interop import detect_shape

    result = run()
    assert result["abstentions"]
    for row in result["abstentions"]:
        assert detect_shape(row) == "code_message_resolves"
        assert row["code"] in S03_ABSTENTION_CODES and row["message"] and row["resolves_with"]
        assert all({"action", "quantity"} <= set(item) for item in row["resolves_with"])
    assert S03_MESSAGES["NO_CALIBRATION_STRATUM"].startswith("The shortlist has no recall guarantee")


def test_unsupported_build_abstains_and_asks_for_a_liftover():
    raw = raw_input()
    raw["build"] = "T2T-CHM13"
    result = run(raw, sources=Sources())
    assert result["verdict"] == "abstained" and abstention_codes(result) == ["BUILD_UNSUPPORTED"]
    assert result["abstentions"][0]["message"] == "Annotation is not available for build T2T-CHM13."
    assert result["variants"] == [] and result["counts"]["shortlisted"] == 0


def test_missing_sources_are_unreachable_not_empty():
    # S03 section 7: VEP unreachable after retries is VEP_UNAVAILABLE, and frequency and the models still run (the verdict is partial)
    result = run(sources=Sources())
    assert result["verdict"] == "partial" and "VEP_UNAVAILABLE" in abstention_codes(result)
    assert all(v["vep"] is None and v["pm2_eligible"] is False for v in result["variants"])
    assert all(v["freq"]["state"] == "UNRESOLVED_ANCESTRY" for v in result["variants"])  # a source that was not consulted shows no rarity
    message = next(a["message"] for a in result["abstentions"] if a["code"] == "ANCESTRY_UNDERREPRESENTED")
    assert "(not consulted)" in message


def test_a_proband_failing_the_gates_is_removed_with_its_reason():
    raw = raw_input()
    raw["variants"][0]["gt"]["SYN-0001-P"]["dp"] = 3
    result = run(raw)
    reasons = {e["id"]: e["reason"] for e in result["excluded"]}
    assert reasons[raw["variants"][0]["id"]] == "proband_genotype_fails_quality_gate"


def test_a_variant_the_proband_does_not_carry_is_removed_with_its_reason():
    raw = raw_input()
    raw["variants"][0]["gt"]["SYN-0001-P"] = {"gt": "0/0", "dp": 38, "gq": 99, "ad": [38, 0]}
    result = run(raw)
    reasons = {e["id"]: e["reason"] for e in result["excluded"]}
    assert reasons[raw["variants"][0]["id"]] == "proband_does_not_carry_variant"


def test_a_variant_outside_the_key_domain_is_listed_not_dropped():
    raw = raw_input()
    raw["variants"].append({"id": "GL000220.1-100-A-G", "gt": copy.deepcopy(raw["variants"][0]["gt"])})
    result = run(raw)
    assert ("GL000220.1-100-A-G", "out_of_domain") in {(e["id"], e["reason"]) for e in result["excluded"]}
    assert result["counts"]["out_of_domain"] == 1


def test_no_pedigree_means_no_model_and_unconfirmed_views_only():
    raw = raw_input()
    raw["pedigree"] = None
    result = run(raw)
    assert "NO_PEDIGREE" in abstention_codes(result)
    assert all(not entries for entries in result["models"].values())
    assert result["unconfirmed_views"]


def test_a_pedigree_with_a_proband_sex_that_disagrees_with_the_sex_check_is_inconsistent():
    raw = raw_input()
    raw["sex_check"] = {"SYN-0001-P": "female"}  # the pedigree says male
    result = run(raw)
    assert "PEDIGREE_INCONSISTENT" in abstention_codes(result)


@pytest.mark.parametrize(
    "mutate, code",
    [
        (lambda r: r.update(build=38), "IN_BAD_BUILD"),
        (lambda r: r.update(as_of="yesterday"), "IN_BAD_DATE"),
        (lambda r: r.update(variants="none"), "IN_BAD_VARIANTS"),
        (lambda r: r["variants"].append(copy.deepcopy(r["variants"][0])), "IN_DUPLICATE_VARIANT"),
        (lambda r: r["variants"][0]["gt"]["SYN-0001-P"].update(gt=5), "IN_BAD_GENOTYPE"),
        (lambda r: r["variants"][0]["gt"]["SYN-0001-P"].update(ad=[1]), "IN_BAD_AD"),
        (lambda r: r.update(ancestry={"source": "self", "weights": {"mid": 1.5}}), "IN_BAD_ANCESTRY"),
        (lambda r: r["params"].update(alpha=2.0), "IN_BAD_PARAMS"),
        (lambda r: r.update(calibration={"de_novo": -1}), "IN_BAD_CALIBRATION"),
        (lambda r: r.update(sex_check={"x": "maybe"}), "IN_BAD_SEX_CHECK"),
    ],
)
def test_malformed_input_is_refused_with_a_code_and_a_path(mutate, code):
    raw = raw_input()
    mutate(raw)
    with pytest.raises(S03InputError) as caught:
        S03Input.from_dict(raw)
    assert caught.value.code == code and caught.value.path


# --- as-of replay (S03 section 6) -----------------------------------------------------------------------------------------------
def test_release_resolution_takes_the_newest_not_after_the_date():
    from genoarch_annotate.sources import Release

    releases = [Release("a", "2024-01", {}), Release("b", "2025-06-15", {}), Release("c", "2026-12-22", {})]
    assert resolve_release(releases, "2025-06-14").version == "a"
    assert resolve_release(releases, "2025-06-15").version == "b"
    assert resolve_release(releases, "2023-12-31") is None
    assert resolve_release(releases, None).version == "c"
    assert end_of_period("2024-02") == "2024-02-29"  # a month-only release date counts as its last day


def test_clinvar_records_evaluated_after_the_date_are_dropped_and_counted():
    records = {"1-1-A-C": {"last_evaluated": "2026-01-01"}, "1-2-A-C": {"last_evaluated": "2026-12-01"}, "1-3-A-C": {}}
    kept, dropped = drop_clinvar_after(records, "2026-06-30")
    assert sorted(kept) == ["1-1-A-C"] and dropped == 2  # a record with no evaluation date cannot be placed before the date


def test_a_date_before_every_release_gives_a_named_abstention():
    raw = raw_input()
    raw["as_of"] = "2020-01-01"
    result = run(raw)
    assert "ASOF_UNAVAILABLE" in abstention_codes(result) or "VEP_UNAVAILABLE" in abstention_codes(result)
    assert result["verdict"] in ("abstained", "partial")


# --- sources: batching, retries, rate limits --------------------------------------------------------------------------------------
def test_batches_follow_the_documented_sizes():
    keys = ["1-%d-A-C" % (100 + i) for i in range(450)]
    assert [len(batch) for batch in batched(keys, 200)] == [200, 200, 50]  # VEP: 200 per POST (S03 section 4.1)
    assert [len(batch) for batch in batched(keys[:30], 25)] == [25, 5]
    with pytest.raises(ValueError):
        list(batched(keys, 0))


def test_a_vep_request_carries_coordinates_and_alleles_only():
    assert vep_region_line("7-100000100-C-T") == "7 100000100 . C T . . ."
    request = vep_request("GRCh38", ["7-100000100-C-T", "2-200000200-G-A"])
    text = json.dumps(request)
    assert urlsplit(request["url"]).hostname == "rest.ensembl.org" and "grch37" not in text  # the host is compared whole, not as a substring of the text
    assert "7 100000100 . C T . . ." in text
    assert "SYN-0001" not in text  # no case, sample or person identifier leaves the machine
    assert urlsplit(vep_request("GRCh37", ["7-100000100-C-T"])["url"]).hostname == "grch37.rest.ensembl.org"


def test_retry_gives_up_after_three_tries_and_waits_between_them():
    waits = []
    calls = []

    def always_down():
        calls.append(1)
        raise SourceUnavailable()

    with pytest.raises(SourceUnavailable):
        with_retries(always_down, waits.append)
    assert len(calls) == 4 and len(waits) == 3  # one try and three retries


def test_a_429_waits_for_retry_after_then_succeeds():
    waits = []
    answers = [SourceRateLimited(7.0), "ok"]

    def call():
        item = answers.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    assert with_retries(call, waits.append) == "ok"
    assert waits == [7.0]


def test_an_outage_of_vep_is_reported_after_retries_and_nothing_is_guessed():
    inp = S03Input.from_dict(raw_input())
    replay = load_fixture(fixture_text(), inp.build)
    section = dict(json.loads(fixture_text())["sources"]["vep"], synthetic=True)
    replay["vep"] = ReplaySource("vep", section, inp.build, failures=[SourceUnavailable()] * 4)
    waits = []
    result = run_s03(inp, Sources(**replay), sleeper=waits.append)
    assert "VEP_UNAVAILABLE" in abstention_codes(result) and len(waits) == 3  # three retries, then the abstention
    assert all(v["vep"] is None for v in result["variants"])  # nothing was guessed for the consequence
    assert any(v["freq"]["state"] == "COMMON" for v in result["variants"])  # frequency still ran


def test_fetch_in_batches_calls_the_source_once_per_batch_and_merges_the_records():
    class Spy:
        def __init__(self, inner):
            self.inner, self.sizes = inner, []

        def lookup(self, keys, build, as_of):
            self.sizes.append(len(keys))
            return self.inner.lookup(keys, build, as_of)

    spy = Spy(load_fixture(fixture_text(), "GRCh38")["vep"])
    known = [variant["id"] for variant in raw_input()["variants"]]
    keys = known + ["1-%d-A-C" % (100 + i) for i in range(450 - len(known))]
    result = fetch_in_batches(spy, keys, "GRCh38", "2026-12-23", 200, lambda seconds: None)
    assert spy.sizes == [200, 200, 50]  # VEP: 200 variants per POST
    assert result is not None and set(known) <= set(result.records)  # records from the first batch survive the later batches


def test_a_source_with_no_release_before_the_date_stops_the_loop_and_answers_none():
    class Empty:
        def __init__(self):
            self.sizes = []

        def lookup(self, keys, build, as_of):
            self.sizes.append(len(keys))

    source = Empty()
    assert fetch_in_batches(source, ["1-%d-A-C" % (100 + i) for i in range(450)], "GRCh38", None, 200, lambda seconds: None) is None
    assert source.sizes == [200]


# --- provenance ------------------------------------------------------------------------------------------------------------------
def test_events_go_to_an_injected_provenance_log_and_the_chain_verifies(tmp_path):
    from genoarch_prov import ProvenanceLog, verify_chain

    log = ProvenanceLog(tmp_path / "prov.jsonl")
    ticks = iter("2026-12-23T00:00:%02dZ" % i for i in range(60))
    result = run(sink=log.append, clock=lambda: next(ticks), run_id="run_imp24_test")
    assert result["verdict"] == "partial"
    report = verify_chain(tmp_path / "prov.jsonl")
    assert report.ok and report.count >= 3
    kinds = [event["kind"] for event in log.events()]
    assert kinds[0] == "stage_started" and kinds[-1] == "stage_succeeded"


def test_a_sink_without_a_clock_is_refused_because_the_package_never_reads_the_time(tmp_path):
    from genoarch_prov import ProvenanceLog

    log = ProvenanceLog(tmp_path / "prov.jsonl")
    with pytest.raises(ValueError):
        run(sink=log.append)
