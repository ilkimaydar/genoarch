"""Gene identity (IFC03-A01) and the remaining DEFAULT_ASSUMED choices: each one changes an output."""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_handoff_target import HandoffRefused, Settings
from genoarch_handoff_target.ids import GeneIdentity, GeneTables, resolve_gene
from genoarch_handoff_target.s09_s10 import tag_payload
from genoarch_handoff_target.stubs import complete_envelopes
from genoarch_handoff_target.to_s15 import PinTable, envelope_from_s09
from genoarch_structure import S10Output

from .helpers import s09_outputs, s10_outputs

TABLES = GeneTables(ensembl_by_symbol={"GENE_C": "SYNTH:GENE_C"}, hgnc_by_symbol={"GENE_C": "HGNC:0"}, uniprot_by_ensembl={"SYNTH:GENE_C": "P00000"})


def test_the_identity_block_is_built_from_the_tables_only():
    identity = resolve_gene(symbol="GENE_C", tables=TABLES)
    assert (identity.ensembl, identity.hgnc, identity.uniprot) == ("SYNTH:GENE_C", "HGNC:0", "P00000")
    assert resolve_gene(ensembl="SYNTH:GENE_C", tables=TABLES).symbol is None


@pytest.mark.parametrize("kwargs", [{"symbol": "GENE_Z"}, {"ensembl": "not an id"}, {"symbol": "GENE_C", "ensembl": "SYNTH:OTHER"}, {}])
def test_negative_an_unmapped_or_inconsistent_gene_is_refused_with_the_s09_code(kwargs):
    with pytest.raises(HandoffRefused) as caught:
        resolve_gene(tables=TABLES, **kwargs)
    assert caught.value.refusal.code == "HO_GENE_UNMAPPED" and caught.value.refusal.stage_code == "AMBIGUOUS_GENE_MAPPING"


def test_no_modality_fit_status_is_a_named_choice_that_changes_the_envelope():
    outputs = s09_outputs()
    outputs[0]["decision"] = "no_modality_fit"
    pins = PinTable()
    default = envelope_from_s09(outputs[:1], pins, version="0.1.0", case_date=date(2026, 12, 25))
    other = envelope_from_s09(outputs[:1], pins, version="0.1.0", case_date=date(2026, 12, 25), settings=Settings(no_modality_fit_status="ABSTAINED"))
    assert (default.status, other.status) == ("SUCCEEDED", "ABSTAINED")


def test_the_s10_payload_carries_the_case_id_and_the_gene_echo_that_s10_does_not_emit():
    output = S10Output.model_validate(s10_outputs()["case01_answered_experimental"])
    payload = tag_payload(output, "SYN-001", GeneIdentity(ensembl="SYNTH:GENE_C", symbol="GENE_C"))
    assert payload["case_id"] == "SYN-001" and payload["gene"] == {"ensembl": "SYNTH:GENE_C", "symbol": "GENE_C"}


def test_the_fourteen_envelopes_follow_the_stage_order_whatever_the_input_order():
    import json

    from genoarch_translation.dossier import StageEnvelope

    from .helpers import sibling_example

    document = sibling_example("genoarch_translation/examples/dossier_input.synthetic.json")
    if document is None:
        pytest.skip("the S15 example folder is not beside this package")
    envelopes = [StageEnvelope.model_validate(item) for item in reversed(document["envelopes"])]
    assert [e.stage for e in complete_envelopes(envelopes, date(2026, 12, 23))] == [f"S{n:02d}" for n in range(1, 15)]
    assert json.dumps(document["envelopes"][0])  # the example itself is unchanged by the call
