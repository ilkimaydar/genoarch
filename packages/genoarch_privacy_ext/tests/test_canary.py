"""F3-12, AT-5: seeded canaries in text, label, comments and Phenopacket fields must not turn up in rows, logs, traces, caches, reports or exports."""

import json
import re

import pytest
from genoarch_privacy import assess, load_fixture_corpus, make_context, synthetic_label_table
from genoarch_privacy_ext.canary import PER_REQUEST, SINK_KINDS, Sinks, canary_request, make_canaries, run_canary_audit, run_reference_pipeline, scan_sinks

CORPUS = load_fixture_corpus()
CTX = make_context(table=synthetic_label_table())


def test_canaries_are_unique_seeded_and_shaped():
    canaries = make_canaries(1000)
    assert len(set(canaries)) == 1000 and all(re.fullmatch(r"zqc[0-9a-z]{10}", c) for c in canaries)
    assert canaries == make_canaries(1000) and canaries != make_canaries(1000, seed=1)
    assert all(re.fullmatch(r"zqc[a-y]{10}", c) for c in canaries[1::5])  # the name canaries are letters only
    assert not any(re.fullmatch(r"[0-9a-f]+", c) for c in canaries)  # a canary can never be a fragment of a hexadecimal digest
    assert all(any(ch.isdigit() for ch in c) for i, c in enumerate(canaries) if i % 5 != 1)  # the MRN form needs a digit to be read as an identifier


def test_a_request_plants_ten_canaries_and_the_detectors_remove_the_text_ones():
    group = make_canaries(10)
    request, label = canary_request(group, 0)
    assert label == group[9]
    report = assess(request, corpus=CORPUS, context=CTX)
    text_canaries = group[:4]
    surface = request["texts"][0]["text"].lower()
    assert all(c in surface for c in text_canaries) and report.spans
    assert not any(c in report.redacted[0].text.lower() for c in text_canaries)
    assert not any(c in report.model_dump_json().lower() for c in group)
    with pytest.raises(ValueError):
        canary_request(group[:9], 0)


def test_at5_one_thousand_canaries_leave_no_trace_in_any_sink():
    result = run_canary_audit(1000)
    assert result.canaries == 1000 and result.found == 0 and result.clean
    assert dict(result.by_sink) == {kind: 0 for kind in SINK_KINDS}


@pytest.mark.parametrize("sink", SINK_KINDS)
def test_the_scan_fails_when_a_leak_is_seeded_into_any_sink(sink):
    """A clean result means nothing unless the scanner can fail: the device-only label is written into one sink, and exactly that sink must show it."""
    canaries = make_canaries(100)
    result = scan_sinks(run_reference_pipeline(canaries, CORPUS, CTX, leak=sink), canaries)
    assert not result.clean and result.found == 100 // PER_REQUEST
    assert {kind: n for kind, n in result.by_sink.items() if n} == {sink: 10}


def test_the_scan_finds_a_canary_in_any_letter_case_and_in_hexadecimal():
    canaries = make_canaries(10)
    sinks = Sinks(
        rows=[canaries[0].upper()],
        logs=[canaries[1].encode().hex()],
        traces=['{"x": "' + canaries[2].capitalize() + '"}'],
        caches=["clean"],
        reports=[canaries[3].encode().hex().upper()],
    )
    result = scan_sinks(sinks, canaries)
    assert result.found == 4 and result.by_sink == {"rows": 1, "logs": 1, "traces": 1, "caches": 0, "reports": 1, "exports": 0}


def test_the_scan_ignores_text_that_is_not_a_planted_canary():
    canaries = make_canaries(10)
    other = make_canaries(10, seed=7)
    assert scan_sinks(Sinks(rows=list(other), logs=["zqc"], reports=["zqcabcdefghi"]), canaries).clean


def test_the_audit_result_names_numbers_not_canaries():
    canaries = make_canaries(100)
    result = scan_sinks(run_reference_pipeline(canaries, CORPUS, CTX, leak="logs"), canaries)
    blob = json.dumps(result.to_dict())
    assert not any(c in blob for c in canaries) and result.numbers == tuple(range(9, 100, 10))
    assert result.to_dict()["assumed"] == {"label": "DEFAULT_ASSUMED", "decisions": ["D-SF3-1", "D-SF3-6"]}


def test_pipeline_arguments_are_checked():
    with pytest.raises(ValueError):
        run_reference_pipeline(make_canaries(15), CORPUS, CTX)
    with pytest.raises(ValueError):
        run_reference_pipeline(make_canaries(10), CORPUS, CTX, leak="memory")


def test_the_pipeline_writes_every_sink_and_the_export_holds_no_free_text():
    sinks = run_reference_pipeline(make_canaries(20), CORPUS, CTX)
    assert all(getattr(sinks, kind) for kind in SINK_KINDS)
    assert all(json.loads(line)["hash"] for line in sinks.traces)  # the traces are real genoarch_prov events (hash-chained)
    bodies = [json.loads(e) for e in sinks.exports if '"body"' in e]
    assert bodies and all(b["kind"] == "export" and "texts" not in b["body"] for b in bodies)


def test_the_scan_agrees_with_the_report_text_for_a_digit_free_mrn_token():
    """The first run of AT-5 found 4 of 1,000 digit-free MRN canaries in the redacted text. Whatever the detectors do with such a token, the scan
    must say so."""
    group = list(make_canaries(10))
    group[3] = "zqcddnmymdfbj"  # a digit-free token in the MRN position
    request, _label = canary_request(tuple(group), 0)
    report = assess(request, corpus=CORPUS, context=CTX)
    still_there = group[3] in report.model_dump_json().lower()
    result = scan_sinks(Sinks(reports=[report.model_dump_json()]), tuple(group))
    assert (result.found == 1) is still_there
