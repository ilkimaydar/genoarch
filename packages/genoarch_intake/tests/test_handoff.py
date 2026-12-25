"""The c. to g. hand-off contract (S19 backlog task 5, second half).

The mapper is a SYNTHETIC double that returns what a test tells it to; no transcript data, no real accession and no network call is involved.
"""
import typing

import pytest
from genoarch_intake import handoff
from genoarch_intake.handoff import (
    ABSTAIN_CODES,
    ABSTAIN_MESSAGES,
    AbstainCode,
    Handoff,
    HandoffOutcome,
    HandoffReport,
    HandoffRequest,
    TranscriptMapper,
    TranscriptSnapshotRef,
    build_requests,
    is_c_form,
)
from pydantic import ValidationError

from ._cases import blob, build, c_variant, imported_top_level, variant, variant_ops

SNAP38 = TranscriptSnapshotRef(snapshot_id="SYNTH-SNAPSHOT-38", build="GRCh38", released="2026-01-01")
SNAP37 = TranscriptSnapshotRef(snapshot_id="SYNTH-SNAPSHOT-37", build="GRCh37", released="2026-01-01")
C_FORM = "NM_999000001.1:c.1234A>T"


class Double:
    """A SYNTHETIC transcript mapper: returns `answer` (or calls it with the request) and records every call."""

    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def map_c_to_g(self, request, snapshot):
        self.calls.append((request.variant_id, snapshot.snapshot_id))
        return self.answer(request) if callable(self.answer) else self.answer


def req(**changes):
    base = dict(
        variant_id="V01", test_id="T01", gene="GENEA", hgvs_c=C_FORM, hgvs_g=None, reported_assembly="UNKNOWN", target_assembly="GRCh38", report_year=2024,
    )
    base.update(changes)
    return HandoffRequest(**base)


def code_of(outcome):
    assert outcome.status == "ABSTAINED"
    return outcome.code


# ---- until a snapshot is supplied -------------------------------------------------------------------------------------------------
def test_without_a_snapshot_every_c_only_variant_abstains():
    outcomes = Handoff().report([req(variant_id=f"V{n:02d}") for n in range(1, 6)]).outcomes
    assert [code_of(o) for o in outcomes] == ["HANDOFF_NO_TRANSCRIPT_SNAPSHOT"] * 5
    assert all(o.key is None and o.snapshot_id is None and o.source == "hgvs_c" for o in outcomes)


def test_the_abstention_message_is_the_fixed_text_of_its_code():
    outcome = Handoff().resolve(req())
    assert outcome.message == ABSTAIN_MESSAGES["HANDOFF_NO_TRANSCRIPT_SNAPSHOT"]
    assert "snapshot" in outcome.message


def test_a_snapshot_alone_is_not_enough_a_mapper_is_needed():
    assert code_of(Handoff(SNAP38).resolve(req())) == "HANDOFF_MAPPER_NOT_WIRED"


def test_a_mapper_alone_is_not_enough_a_snapshot_is_needed_and_the_mapper_is_never_called():
    double = Double("chr1:g.1000000A>G")
    outcome = Handoff(None, double).resolve(req())
    assert code_of(outcome) == "HANDOFF_NO_TRANSCRIPT_SNAPSHOT" and double.calls == []


def test_with_a_snapshot_and_a_mapper_the_c_change_is_mapped_and_the_snapshot_is_named():
    double = Double("chr1:g.1000000A>G")
    outcome = Handoff(SNAP38, double).resolve(req())
    assert (outcome.status, outcome.key, outcome.source, outcome.snapshot_id) == ("MAPPED", "1-1000000-A-G", "hgvs_c", "SYNTH-SNAPSHOT-38")
    assert outcome.code is None and outcome.message is None
    assert double.calls == [("V01", "SYNTH-SNAPSHOT-38")]


# ---- every abstention code, with a case that triggers it and one that does not ---------------------------------------------------------
ABSTENTIONS = [
    ("HANDOFF_NO_TRANSCRIPT_SNAPSHOT", req(), Handoff(), req(), Handoff(SNAP38, Double("chr1:g.5A>G"))),
    (
        "HANDOFF_ASSEMBLY_UNKNOWN", req(hgvs_c=None, hgvs_g="chr1:g.5A>G"), Handoff(),
        req(hgvs_c=None, hgvs_g="chr1:g.5A>G", reported_assembly="GRCh38"), Handoff(),
    ),
    (
        "HANDOFF_TARGET_ASSEMBLY_UNKNOWN", req(hgvs_c=None, hgvs_g="chr1:g.5A>G", reported_assembly="GRCh38", target_assembly=None), Handoff(),
        req(hgvs_c=None, hgvs_g="chr1:g.5A>G", reported_assembly="GRCh38"), Handoff(),
    ),
    (
        "HANDOFF_LIFTOVER_NEEDED", req(hgvs_c=None, hgvs_g="chr1:g.5A>G", reported_assembly="GRCh37"), Handoff(),
        req(hgvs_c=None, hgvs_g="chr1:g.5A>G", reported_assembly="GRCh38"), Handoff(),
    ),
    ("HANDOFF_NO_HGVS", req(hgvs_c=None), Handoff(SNAP38, Double("chr1:g.5A>G")), req(), Handoff(SNAP38, Double("chr1:g.5A>G"))),
    (
        "HANDOFF_NON_CODING_FORM", req(hgvs_c="NR_999000001.1:n.100A>G"), Handoff(SNAP38, Double("chr1:g.5A>G")),
        req(hgvs_c="NM_999000001.1:c.100A>G"), Handoff(SNAP38, Double("chr1:g.5A>G")),
    ),
    (
        "HANDOFF_G_NOT_REPRESENTABLE", req(hgvs_c=None, hgvs_g="chr99:g.5A>G", reported_assembly="GRCh38"), Handoff(),
        req(hgvs_c=None, hgvs_g="chr22:g.5A>G", reported_assembly="GRCh38"), Handoff(),
    ),
    ("HANDOFF_SNAPSHOT_BUILD_MISMATCH", req(), Handoff(SNAP37, Double("chr1:g.5A>G")), req(), Handoff(SNAP38, Double("chr1:g.5A>G"))),
    ("HANDOFF_MAPPER_NOT_WIRED", req(), Handoff(SNAP38), req(), Handoff(SNAP38, Double("chr1:g.5A>G"))),
    ("HANDOFF_MAPPER_NO_RESULT", req(), Handoff(SNAP38, Double(None)), req(), Handoff(SNAP38, Double("chr1:g.5A>G"))),
    ("HANDOFF_MAPPER_RESULT_INVALID", req(), Handoff(SNAP38, Double("not a coordinate")), req(), Handoff(SNAP38, Double("chr1:g.5A>G"))),
]


@pytest.mark.parametrize(("code", "trigger", "handoff_on", "other", "handoff_off"), ABSTENTIONS, ids=[row[0] for row in ABSTENTIONS])
def test_each_abstention_code_is_given_for_its_case_and_not_for_a_neighbouring_one(code, trigger, handoff_on, other, handoff_off):
    positive = handoff_on.resolve(trigger)
    assert positive.status == "ABSTAINED" and positive.code == code and positive.message == ABSTAIN_MESSAGES[code]
    negative = handoff_off.resolve(other)
    assert negative.code != code and negative.status in ("PASSED_THROUGH", "MAPPED", "ABSTAINED")


def test_every_code_has_a_message_and_the_tests_cover_every_code():
    assert set(ABSTAIN_MESSAGES) == set(typing.get_args(AbstainCode)) == {row[0] for row in ABSTENTIONS}
    assert ABSTAIN_CODES == tuple(ABSTAIN_MESSAGES) and len(ABSTAIN_CODES) == 11
    assert all(text.endswith(".") and "@" not in text for text in ABSTAIN_MESSAGES.values())
    assert len(set(ABSTAIN_MESSAGES.values())) == len(ABSTAIN_MESSAGES)


def test_a_mitochondrial_c_style_form_is_not_mapped_either():
    assert code_of(Handoff(SNAP38, Double("chr1:g.5A>G")).resolve(req(hgvs_c="NC_999000.1:m.100A>G"))) == "HANDOFF_NON_CODING_FORM"


# ---- the genomic route --------------------------------------------------------------------------------------------------------------
def test_a_coordinate_on_the_cases_assembly_passes_through_without_a_snapshot_or_a_mapper():
    outcome = Handoff().resolve(req(hgvs_c=None, hgvs_g="chr7:g.55000001C>T", reported_assembly="GRCh38"))
    assert (outcome.status, outcome.key, outcome.source) == ("PASSED_THROUGH", "7-55000001-C-T", "hgvs_g")
    assert outcome.snapshot_id is None


@pytest.mark.parametrize(
    ("text", "key"),
    [("chr1:g.5A>G", "1-5-A-G"), ("1:g.5A>G", "1-5-A-G"), ("chrX:g.99C>T", "X-99-C-T"), ("chrY:g.99C>T", "Y-99-C-T"), ("chrM:g.100A>G", "MT-100-A-G"),
     ("chr22:g.1234567890A>G", "22-1234567890-A-G"), ("chr2:g.10AC>G", "2-10-AC-G")],
)
def test_the_chr_prefix_is_dropped_and_m_becomes_mt(text, key):
    assert Handoff().resolve(req(hgvs_c=None, hgvs_g=text, reported_assembly="GRCh38")).key == key


@pytest.mark.parametrize("text", ["chr23:g.5A>G", "chr0:g.5A>G", "chr1:g.0A>G", "chr1:g.05A>G", "chr1:g.12345678901A>G", "chr1:g.5" + "A" * 51 + ">G"])
def test_a_coordinate_that_does_not_fit_the_key_format_abstains(text):
    outcome = Handoff().resolve(req(hgvs_c=None, hgvs_g=text, reported_assembly="GRCh38"))
    assert code_of(outcome) == "HANDOFF_G_NOT_REPRESENTABLE"


def test_the_genomic_coordinate_wins_and_the_mapper_is_not_called():
    double = Double("chr9:g.9A>G")
    outcome = Handoff(SNAP38, double).resolve(req(hgvs_g="chr2:g.200000001C>T", reported_assembly="GRCh38"))
    assert (outcome.status, outcome.key, outcome.source) == ("PASSED_THROUGH", "2-200000001-C-T", "hgvs_g")
    assert double.calls == []


def test_when_the_coordinate_needs_liftover_the_c_change_is_tried():
    double = Double("chr9:g.9A>G")
    outcome = Handoff(SNAP38, double).resolve(req(hgvs_g="chr2:g.200000001C>T", reported_assembly="GRCh37"))
    assert (outcome.status, outcome.key, outcome.source) == ("MAPPED", "9-9-A-G", "hgvs_c")


def test_when_both_routes_abstain_the_more_informative_reason_is_given():
    both = req(hgvs_g="chr2:g.200000001C>T", reported_assembly="GRCh37")
    assert code_of(Handoff().resolve(both)) == "HANDOFF_LIFTOVER_NEEDED"  # the c. route only lacks a snapshot
    assert code_of(Handoff(SNAP38).resolve(both)) == "HANDOFF_LIFTOVER_NEEDED"  # or a mapper
    assert code_of(Handoff(SNAP38, Double(None)).resolve(both)) == "HANDOFF_MAPPER_NO_RESULT"  # the mapper tried and failed
    assert code_of(Handoff(SNAP37, Double("chr1:g.5A>G")).resolve(both)) == "HANDOFF_SNAPSHOT_BUILD_MISMATCH"


# ---- what the mapper may answer -----------------------------------------------------------------------------------------------------
REFUSED_ANSWERS = ["", "garbage", "chr99:g.5A>G", "chr1:g.0A>G", "chr1:g.5A>N", "chr1:g.5A>", "NM_999000001.1:c.5A>G", 17, b"chr1:g.5A>G", ["chr1:g.5A>G"]]


@pytest.mark.parametrize("answer", REFUSED_ANSWERS)
def test_a_mapper_answer_that_is_not_a_genomic_change_is_refused(answer):
    assert code_of(Handoff(SNAP38, Double(answer)).resolve(req())) == "HANDOFF_MAPPER_RESULT_INVALID"


@pytest.mark.parametrize("answer", ["chr1:g.5A>G", "1:g.5A>G", "chrM:g.5A>G", "chr3:g.999999999T>C"])
def test_a_mapper_answer_that_is_a_genomic_change_is_taken(answer):
    assert Handoff(SNAP38, Double(answer)).resolve(req()).status == "MAPPED"


def test_the_mapper_sees_the_request_and_the_snapshot_once_per_c_variant():
    double = Double(lambda request: f"chr1:g.{int(request.variant_id[1:]) + 100}A>G")
    report = Handoff(SNAP38, double).report([req(variant_id="V01"), req(variant_id="V02"), req(variant_id="V03", hgvs_c=None)])
    assert double.calls == [("V01", "SYNTH-SNAPSHOT-38"), ("V02", "SYNTH-SNAPSHOT-38")]
    assert [o.key for o in report.outcomes[:2]] == ["1-101-A-G", "1-102-A-G"]


def test_an_exception_in_the_mapper_is_not_hidden():
    def boom(_request):
        raise RuntimeError("mapper bug")

    with pytest.raises(RuntimeError, match="mapper bug"):
        Handoff(SNAP38, Double(boom)).resolve(req())


def test_the_mapper_protocol_is_checked_by_method_name():
    assert isinstance(Double(None), TranscriptMapper)
    assert not isinstance(object(), TranscriptMapper)


# ---- the models -----------------------------------------------------------------------------------------------------------------------
def test_the_snapshot_reference_is_checked():
    assert SNAP38.build == "GRCh38"
    for bad in (dict(snapshot_id="x"), dict(build="GRCh36"), dict(released="2026/01/01"), dict(released="26-01-01"), dict(snapshot_id="has space")):
        with pytest.raises(ValidationError):
            TranscriptSnapshotRef(**{**SNAP38.model_dump(), **bad})
    with pytest.raises(ValidationError):
        TranscriptSnapshotRef(**SNAP38.model_dump(), extra=1)


def test_the_request_is_checked_with_the_shapes_the_intake_already_enforces():
    bad_fields = (
        dict(variant_id="V1"), dict(test_id="T1"), dict(hgvs_c="c.123A>T"), dict(hgvs_g="chr1:123A>G"), dict(gene="not a gene"), dict(report_year=1800),
    )
    for bad in bad_fields:
        with pytest.raises(ValidationError):
            req(**bad)
    with pytest.raises(ValidationError):
        req(unexpected=1)


def test_an_outcome_must_agree_with_its_status():
    ok = dict(variant_id="V01", status="PASSED_THROUGH", source="hgvs_g", key="1-5-A-G")
    assert HandoffOutcome(**ok).key == "1-5-A-G"
    bad = [
        {**ok, "key": None}, {**ok, "key": "1-5-A-G", "code": "HANDOFF_NO_HGVS"}, {**ok, "source": "hgvs_c"}, {**ok, "key": "chr1-5-A-G"},
        dict(variant_id="V01", status="MAPPED", source="hgvs_c", key="1-5-A-G"),  # a mapped variant names its snapshot
        dict(variant_id="V01", status="ABSTAINED"), dict(variant_id="V01", status="ABSTAINED", code="HANDOFF_NO_HGVS", message="other text"),
        dict(variant_id="V01", status="ABSTAINED", code="HANDOFF_NO_HGVS", message=ABSTAIN_MESSAGES["HANDOFF_NO_HGVS"], key="1-5-A-G"),
    ]
    for fields in bad:
        with pytest.raises(ValidationError):
            HandoffOutcome(**fields)


# ---- on cases --------------------------------------------------------------------------------------------------------------------------
def test_requests_are_built_in_intake_order_with_the_case_assembly_and_the_test_year():
    case, intake = build(*variant_ops(variant("V01"), c_variant("V02", test_id="T02")))
    first, second = build_requests(case, intake)
    assert (first.variant_id, first.target_assembly, first.report_year, first.reported_assembly) == ("V01", "GRCh38", 2024, "GRCh38")
    assert (second.variant_id, second.test_id, second.report_year, second.hgvs_c, second.hgvs_g) == ("V02", "T02", 2022, C_FORM, None)


def test_run_on_a_case_without_a_snapshot_passes_the_coordinate_and_abstains_on_the_c_change():
    case, intake = build(*variant_ops(variant("V01"), c_variant("V02"), variant("V03", gene="GENEB", hgvs_g=None, hgvs_c=None)))
    report = Handoff().run(case, intake)
    assert [(o.variant_id, o.status, o.code) for o in report.outcomes] == [
        ("V01", "PASSED_THROUGH", None), ("V02", "ABSTAINED", "HANDOFF_NO_TRANSCRIPT_SNAPSHOT"), ("V03", "ABSTAINED", "HANDOFF_NO_HGVS"),
    ]
    assert report.counts == {"ABSTAINED": 2, "PASSED_THROUGH": 1} and report.snapshot_id is None and report.version == "1"


def test_the_report_names_the_snapshot_and_counts_every_status():
    case, intake = build(*variant_ops(variant("V01"), c_variant("V02"), c_variant("V03")))
    report = Handoff(SNAP38, Double(lambda r: "chr1:g.7A>G" if r.variant_id == "V02" else None)).run(case, intake)
    assert report.snapshot_id == "SYNTH-SNAPSHOT-38"
    assert report.counts == {"ABSTAINED": 1, "MAPPED": 1, "PASSED_THROUGH": 1}


def test_a_case_with_no_reported_variants_gives_an_empty_report():
    case, intake = build()
    assert Handoff().run(case, intake) == HandoffReport(outcomes=[], counts={})


def test_the_report_is_the_same_bytes_every_time():
    case, intake = build(*variant_ops(variant("V01"), c_variant("V02")))
    assert blob(Handoff(SNAP38, Double("chr1:g.7A>G")).run(case, intake)) == blob(Handoff(SNAP38, Double("chr1:g.7A>G")).run(case, intake))


def test_is_c_form_is_true_only_for_a_versioned_nm_coding_change():
    case, intake = build(*variant_ops(variant("V01"), c_variant("V02"), c_variant("V03", hgvs_c="NR_999000001.1:n.5A>G")))
    assert [is_c_form(v) for v in intake.prior_variants] == [False, True, False]


def test_the_module_imports_nothing_that_reaches_the_network_the_environment_or_the_disk():
    assert not imported_top_level(handoff) & {"socket", "urllib", "requests", "http", "httpx", "os", "subprocess", "pathlib", "ssl", "asyncio"}


def test_a_case_without_an_intake_has_no_requests_and_an_empty_report():
    case, _ = build()
    assert build_requests(case, None) == []
    assert Handoff().run(case, None) == HandoffReport(outcomes=[], counts={})
