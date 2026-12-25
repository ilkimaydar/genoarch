"""VER18-027: one malformed-shape test for each refusal that wraps a model error, and one for each of the codes HO_GENE_UNMAPPED and HO_DISEASE_OUT_OF_DOMAIN.

Before this file 27 refusal statements of the adapters never ran. Each case feeds the adapter one malformed input and checks the closed code, that the detail
starts with the sentence of the wrapper that must have fired (so one wrapper cannot stand in for another), that the IFC03 rows are named, that the detail
stays within the schema limit, and that the refusal converts to a schema abstention. Every input is synthetic. The refusal text never repeats the input.
"""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_handoff_target import HandoffRefused
from genoarch_handoff_target.gate import as_dict, normalise_abstention, s11_target, s14_subject, s21_decision, to_stage_result
from genoarch_handoff_target.ids import GeneTables, resolve_gene
from genoarch_handoff_target.s05_s09 import hypothesis_to_target
from genoarch_handoff_target.s09_s18 import bind_s09, s18_request, s18_target
from genoarch_handoff_target.s11_s14 import compound_subject
from genoarch_handoff_target.s15_s17 import envelope_to_s17, pin_to_pinref, pin_to_s15, pin_to_s17
from genoarch_handoff_target.to_s15 import PinTable, envelope_from_s14, s15_retrieval_rows, s15_sub_block_from_s18, s15_target, stage_envelope
from genoarch_reconcile.models_s05 import Hypothesis
from genoarch_safety.models import S14Output

from .helpers import s09_mondo, s09_outputs, s11_output, s14_outputs

DAY = date(2026, 12, 25)
RUN = "RUN-SYNTH-1"
TABLES = GeneTables(ensembl_by_symbol={"GENE_C": "SYNTH:GENE_C"}, hgnc_by_symbol={"GENE_C": "HGNC:0"})
ANNOTATIONS = {"1-100-A-T": {"consequence": "stop_gained"}}


def hypothesis(**changes):
    base = {
        "rank": 1, "disease_id": "MONDO:0000000", "gene_symbol": "GENE_C", "variants": ["1-100-A-T"], "posterior": 0.6, "log_lr_phenotype": 0.0,
        "log_lr_genotype": 0.0, "evidence_ids": ["e1"],
    }
    base.update(changes)
    return Hypothesis(**base)


def to_target(hyp, **changes):
    kwargs = {"case_date": DAY, "tables": TABLES, "gene_moi": {}, "variant_annotations": ANNOTATIONS, **changes}
    return hypothesis_to_target(hyp, **kwargs)


def s09(**changes):
    out = s09_outputs()[0]
    out.update(changes)
    return out


def s09_with(path, value):
    out = s09_outputs()[0]
    node = out
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return out


def pins_with_resources() -> PinTable:
    pins = PinTable()
    for out in (s09_outputs()[0], s11_output(), s14_outputs()[0]):
        pins.add_all(out["resources"])
    return pins


def s15_pin():
    pins = PinTable()
    pins.add_all(s09_outputs()[0]["resources"])
    return pins.pins()[0]


def broken(model, **changes):
    """A copy of a pydantic object with a value that its own validation would refuse (model_construct skips validation)."""
    return type(model).model_construct(**{**model.__dict__, **changes})


def s11_row_without_parent():
    out = s11_output()
    out["compounds"][0]["compound"].pop("parent_chembl")
    return out


def s11_row_with_name(value):
    row = s11_output()["compounds"][0]
    row["compound"]["name"] = value
    return row


def s14_with_status(status):
    return broken(S14Output.model_validate(s14_outputs()[0]), status=status)


def binding():
    return bind_s09(s09_outputs()[0], run_id=RUN)


CASES = [
    # id, call, code, start of the detail
    ("gate-not-a-mapping", lambda: as_dict(5), "HO_BAD_SHAPE", "the stage output is neither"),
    ("gate-stopped-without-record", lambda: to_stage_result("S09", {"decision": "abstain"}, version="v1", stage_input={"case": "synthetic"}), "HO_BAD_SHAPE",
     "the stage stopped but carries no abstention record"),
    ("gate-no-echo", lambda: s14_subject({"decision": "proceed_with_flags"}), "HO_BAD_SHAPE", "the S09 object has no target echo"),
    ("gate-no-symbol", lambda: s14_subject(s09_with(["target", "gene", "symbol"], None)), "HO_GENE_UNMAPPED", "S14 needs a gene symbol"),
    ("gate-s11-rejects-mode", lambda: s11_target(s09_with(["handoff", "s11", "mode"], "not_a_mode") | {"target": s09_mondo()["target"]}), "HO_BAD_SHAPE",
     "S11 rejected the projected S09 object"),
    ("gate-s14-rejects-symbol", lambda: s14_subject(s09_with(["target", "gene", "symbol"], "bad symbol with spaces and ()")), "HO_BAD_SHAPE",
     "S14 rejected the subject"),
    ("gate-s21-no-decision", lambda: s21_decision({}), "HO_BAD_SHAPE", "S21 rejected the flat S09 view"),
    ("gate-abstention-code", lambda: normalise_abstention({"reason": "below_threshold", "message": "x", "code": "bad code with spaces!"}), "HO_BAD_SHAPE",
     "genoarch_schema rejected the abstention"),
    ("ids-table-id-form", lambda: resolve_gene(symbol="G1", tables=GeneTables(ensembl_by_symbol={"G1": "not-an-ensembl-id"})), "HO_GENE_UNMAPPED",
     "the table holds an Ensembl id of the wrong form"),
    ("s05-s09-prefix", lambda: to_target(hypothesis(disease_id="OMIM:123456")), "HO_DISEASE_OUT_OF_DOMAIN", "disease id prefix OMIM"),
    ("s05-s09-prefix-ok-number-bad", lambda: to_target(hypothesis(disease_id="MONDO:12")), "HO_DISEASE_OUT_OF_DOMAIN", "disease id prefix MONDO"),
    ("s05-s09-annotation-keys", lambda: to_target(hypothesis(), variant_annotations={"1-100-A-T": {"bogus": 1}}), "HO_BAD_SHAPE",
     "variant annotation rejected"),
    ("s05-s09-annotation-type", lambda: to_target(hypothesis(), variant_annotations={"1-100-A-T": 5}), "HO_BAD_SHAPE", "variant annotation rejected"),
    ("s05-s09-target", lambda: to_target(hypothesis(), cds_length_nt=-5), "HO_BAD_SHAPE", "S09 rejected the target"),
    ("s09-s18-bind", lambda: bind_s09({**s09_outputs()[0], "decision": 5, "mechanism": 5}, run_id=RUN), "HO_BAD_SHAPE", "S18 rejected the S09 object"),
    ("s09-s18-target", lambda: s18_target(binding(), symbol="", tissues=["UBERON:9999991"]), "HO_BAD_SHAPE", "S18 rejected the target"),
    ("s09-s18-request", lambda: s18_request("SYN-001", "2026-12-25", [binding()], [], run_id=RUN, usage_today=0, egress_ceiling="not_a_ceiling"),
     "HO_BAD_SHAPE", "S18 rejected the request"),
    ("s11-s14-compound", lambda: compound_subject(s11_row_with_name(5)), "HO_BAD_SHAPE", "S14 rejected the compound subject"),
    ("s15-s17-pin-to-s17", lambda: pin_to_s17(broken(s15_pin(), licence_class="Z")), "HO_BAD_SHAPE", "S17 rejected the pin"),
    ("s15-s17-pin-to-s15", lambda: pin_to_s15(broken(pin_to_s17(s15_pin()), published_at="not a date", date_quality="exact"), digest="sha256:" + "a" * 64,
                                              version_kind="reported_by_stage"), "HO_BAD_SHAPE", "S15 rejected the pin"),
    ("s15-s17-pinref", lambda: pin_to_pinref(broken(pin_to_s17(s15_pin()), resource="!!!")), "HO_BAD_SHAPE", "PinRef rejected the pin"),
    ("s15-s17-envelope", lambda: envelope_to_s17(broken(stage_envelope("S09", status="SUCCEEDED", version="v1", case_date=DAY), status="NOT_A_STATUS")),
     "HO_BAD_SHAPE", "S17 rejected the envelope"),
    ("to-s15-retrieval-time", lambda: PinTable().add({"name": "X", "version": "1", "retrieved_utc": "not a time", "licence_class": "A"}), "HO_BAD_SHAPE",
     "a resource row has a retrieval time that is not ISO 8601"),
    ("to-s15-resource-row", lambda: PinTable().add({"name": "X"}), "HO_BAD_SHAPE", "a resource row cannot become an S15 pin"),
    ("to-s15-target-row", lambda: s15_target({k: v for k, v in s09_outputs()[0].items() if k != "decision"}, pins_with_resources()), "HO_BAD_SHAPE",
     "S15 rejected the target row"),
    ("to-s15-retrieval-row", lambda: s15_retrieval_rows(s11_row_without_parent(), pins_with_resources(), symbol="GENE_C", s09_direction="increase"),
     "HO_BAD_SHAPE", "S15 rejected a retrieval row"),
    ("to-s15-sub-block-state", lambda: s15_sub_block_from_s18({"screen_state": "REFUSED", "status": "SUCCEEDED"}), "HO_BAD_SHAPE",
     "an S18 note in state REFUSED"),
    ("to-s15-sub-block-status", lambda: s15_sub_block_from_s18({"screen_state": "OK", "status": "NOT_A_STATUS"}), "HO_BAD_SHAPE",
     "the S18 note cannot be a sub-block"),
    ("to-s15-s14-status", lambda: envelope_from_s14([s14_with_status("NOT_A_STATUS")], pins_with_resources(), version="v1", case_date=DAY), "HO_BAD_SHAPE",
     "an S14 output has a status that S15 has no word for"),
]


@pytest.mark.parametrize("call,code,detail_start", [case[1:] for case in CASES], ids=[case[0] for case in CASES])
def test_a_malformed_input_is_refused_by_the_wrapper_that_owns_it(call, code, detail_start):
    with pytest.raises(HandoffRefused) as caught:
        call()
    refusal = caught.value.refusal
    assert refusal.code == code and refusal.detail.startswith(detail_start)
    assert refusal.rows and len(refusal.detail) <= 300
    assert refusal.to_abstention().code in (code, refusal.stage_code)  # the refusal converts to a schema abstention, never to a result


def test_the_two_code_checks_each_have_a_valid_control():
    assert to_target(hypothesis()).as_of == "2026-12-25"
    assert resolve_gene(symbol="GENE_C", tables=TABLES).ensembl == "SYNTH:GENE_C"
    assert s14_subject(s09_outputs()[0]).gene.symbol == "GENE_C"


@pytest.mark.parametrize(
    "call",
    [
        lambda: s14_subject(s09_with(["target", "gene", "symbol"], "MARKERxq7 spaced ()")),
        lambda: bind_s09({**s09_outputs()[0], "decision": "MARKERxq7", "mechanism": 5}, run_id=RUN),
        lambda: s18_request("SYN-001", "2026-12-25", [binding()], [], run_id=RUN, usage_today=0, egress_ceiling="MARKERxq7"),
        lambda: to_target(hypothesis(), variant_annotations={"1-100-A-T": {"MARKERxq7": 1}}),
    ],
    ids=["s14-symbol", "s18-bind", "s18-request", "s09-annotation"],
)
def test_a_wrapper_that_reports_a_model_error_never_repeats_the_input(call):
    with pytest.raises(HandoffRefused) as caught:
        call()
    detail = caught.value.refusal.detail
    assert "rejected" in detail and "MARKER" not in detail and "xq7" not in detail
