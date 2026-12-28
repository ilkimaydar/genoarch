"""DEFAULT_ASSUMED: one named settings object; one test per decision shows that another value changes the output. SYNTHETIC data only."""

import genoarch_mito_validity_ext as ext
import pytest
from genoarch_connectors.errors import EgressRefusedError, InvalidArgumentError
from genoarch_mito_validity import GenCCRow, PinInfo, S4dInput, SourceQuery
from pydantic import ValidationError

from ._helpers import builder, example_case, example_files


def test_decisions_are_the_nine_of_sb3():
    assert sorted(ext.DECISIONS) == [f"SB3-D{n}" for n in range(1, 10)]


def test_default_rows_are_labelled_default_assumed():
    rows = ext.assumption_rows(ext.DEFAULT_SETTINGS, sorted(ext.DECISIONS))
    assert {r.label for r in rows} == {ext.LABEL}
    assert ext.LABEL == "DEFAULT_ASSUMED"


def test_other_value_is_labelled_not_default():
    rows = ext.assumption_rows(ext.Settings(open_only=False), ["SB3-D3"])
    assert rows[0].label == ext.NOT_DEFAULT


def test_unknown_decision_id_is_refused():
    with pytest.raises(KeyError):
        ext.assumption_rows(ext.DEFAULT_SETTINGS, ["SB3-D99"])


def test_language_model_has_only_one_value():
    with pytest.raises(ValidationError):
        ext.Settings(language_model="some_model")


def test_settings_are_frozen():
    with pytest.raises(ValidationError):
        ext.DEFAULT_SETTINGS.open_only = False


def test_d2_frequency_source_changes_the_output():
    case, files = example_case(), example_files()
    freq, _ = ext.read_frequency_tsv(files["frequency_synthetic.tsv"], n=case["frequency_n"], release="synthetic-1", released_at="2025-01-01")
    a = ext.run_4a_default(case["s4a"], ext.DEFAULT_SETTINGS, frequency=freq)
    b = ext.run_4a_default(case["s4a"], ext.Settings(freq_source="gnomad_v3.1"), frequency=freq)
    assert a.output_digest != b.output_digest
    deviations = lambda r: {d for v in r.base.variants for d in v.deviations}  # noqa: E731
    assert "FREQUENCY_PERSON_ENTERED_UNTIL_O3" in deviations(a) and "FREQ_SOURCE_DEVIATION" not in deviations(a)
    assert "FREQ_SOURCE_DEVIATION" in deviations(b)
    assert {r.decision_id: r.label for r in a.assumptions}["SB3-D2"] == "DEFAULT_ASSUMED"
    assert {r.decision_id: r.label for r in b.assumptions}["SB3-D2"] == "NOT_DEFAULT"


def _rows_and_pin():
    case = example_case()
    return [GenCCRow(**r) for r in case["s4c"]["rows"]], PinInfo(**case["s4c"]["pin"]), case["s4c"]["genes"]


def test_d3_open_only_changes_the_output():
    rows, pin, genes = _rows_and_pin()
    on = ext.resolve_validity(genes, rows, pin)
    off = ext.resolve_validity(genes, rows, pin, settings=ext.Settings(open_only=False))
    assert on.output_digest != off.output_digest
    state = lambda r: {g.hgnc: g.s04_flag.state for g in r.base.genes}["GENE_E"]  # noqa: E731
    assert (state(on), state(off)) == ("UNKNOWN", "OK")


def test_d3_markers_are_a_setting():
    rows, pin, genes = _rows_and_pin()
    none = ext.resolve_validity(genes, rows, pin, settings=ext.Settings(restricted_submitter_markers=()))
    assert none.open_only.rows_kept == len(rows)


def test_d4_gate_mapping_changes_the_hint_for_unknown():
    assert ext.hint_for_state("UNKNOWN")[0] == "PASS_WITH_NOTICE"
    assert ext.hint_for_state("UNKNOWN", ext.Settings(gate_mapping="hold_on_unknown"))[0] == "HOLD"
    assert ext.hint_for_state("CONFLICT")[0] == "HOLD" and ext.hint_for_state("OK")[0] == "PASS"


def _output_4d():
    mod = builder()
    case = example_case()
    return mod, case


def test_d5_s05_receives_changes_the_view():
    from genoarch_mito_validity import FunctionSource, LiteratureRecord, run_4d

    rec = LiteratureRecord(
        id="PMID:1",
        first_index="2020-01-01",
        first_pub="2020-01-01",
        design="case_report",
        match_basis="abstract",
        text="Three unrelated probands carried m.3243A>G.",
    )
    inp = S4dInput(case_id="syn", targets=[{"gene": "SYN_G", "variant": {"id": "MT-3243-A-G"}}], params={"egress": "E1"}, cgr_ceiling="E1")
    out = run_4d(inp, FunctionSource("synthetic", lambda q: [rec]))
    default = ext.for_s05(out)
    wide = ext.for_s05(out, ext.Settings(s05_receives="reading_list_and_counts"))
    assert default.counts == () and not default.counts_included
    assert wide.counts_included and wide.case_digest != default.case_digest
    assert all(c.status == "unconfirmed" for c in wide.counts)


def test_d6_variant_egress_e1_only_refuses_an_e2_query():
    mod = builder()
    transport = mod.ext.synthetic_replay([])
    source = ext.EuropePmcSource(transport, lambda: mod.NOW, settings=ext.Settings(variant_egress="E1_only"))
    with pytest.raises(EgressRefusedError):
        source.search(SourceQuery(gene="SYN_G", variant="MT-3243-A-G", text="x", egress="E2"))


def test_d6_default_refuses_an_e2_query_without_consent():
    mod = builder()
    source = ext.EuropePmcSource(mod.ext.synthetic_replay([]), lambda: mod.NOW)
    with pytest.raises(EgressRefusedError):
        source.search(SourceQuery(gene="SYN_G", variant="MT-3243-A-G", text="x", egress="E2"))


def test_d7_text_mining_terms_read_changes_the_output():
    search = ext.PubTatorSearch()
    with pytest.raises(InvalidArgumentError):
        search.build_request(gene="SYN_G")
    request = search.build_request(gene="SYN_G", terms_read=True)
    assert request.host == "www.ncbi.nlm.nih.gov"
    mention = ext.NormalisedMention(pmid="9000001", kind="variant", text="m.3243A>G", identifier="MT-3243-A-G", section="fulltext")
    from genoarch_mito_validity import LiteratureRecord

    rec = LiteratureRecord(id="PMID:9000001", first_index="2020-01-01", first_pub="2020-01-01", match_basis="gene_only")
    same = ext.apply_mentions([rec], [mention], variant_ids=["MT-3243-A-G"])
    raised = ext.apply_mentions([rec], [mention], variant_ids=["MT-3243-A-G"], settings=ext.Settings(text_mining_terms_read=True))
    assert same[0].match_basis == "gene_only" and raised[0].match_basis == "fulltext_results"


def test_d8_no_model_attestation():
    attest = ext.no_model_attestation()
    assert attest["language_model"] == "none" and attest["points"] == "none" and attest["weights"] == "none"


def test_d1_edits_stay_proposals():
    assert {e.status for e in ext.EDITS} == {"proposed_only"}
    assert ext.DEFAULT_SETTINGS.edits_applied == "proposed_only"
