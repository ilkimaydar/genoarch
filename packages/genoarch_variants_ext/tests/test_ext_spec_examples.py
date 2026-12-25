"""The SYNTHETIC expected examples of SB1 (copied verbatim into tests/fixtures/spec_copies) against what this package computes from the SYNTHETIC inputs."""

import json

import pytest
from ext_helpers import register_for, sb1_json, sb1_text
from genoarch_variants import ExonTable, make_abstention
from genoarch_variants_ext import (
    amend_report,
    attach_recommendations,
    gene_level_lenses,
    ingest,
    lens_from_named_counts,
    load_registry,
    next_evidence_from_lenses,
    pin_exon_table,
    recommend,
    validate_thin_ledger,
)
from genoarch_variants_ext.ingest import parse_gvcf_blocks
from genoarch_variants_ext.lens import limitation_for, transcripts_from_table

GENES = ["SYN_GENE_A", "SYN_GENE_B", "SYN_GENE_C", "SYN_GENE_D"]
STATEMENTS_T03 = {
    "synthetic_notice": "SYNTHETIC, not a real person",
    "rows": [{"gene": "SYN_GENE_C", "status": "adequate", "stated_min_depth": 30}, {"gene": "SYN_GENE_A", "status": "gaps", "stated_min_depth": None}],
}
EXPECTED_2B = sb1_json("expected/example_2b_ingest.json")
EXPECTED_2C = sb1_json("expected/example_2c_report.json")


@pytest.fixture(scope="module")
def sources():
    run, _ = parse_gvcf_blocks(sb1_text("data/synthetic_sample.g.vcf"), test_id="RUN", build="GRCh38")
    t01_design, _ = ingest("TARGET_DESIGN_BED", sb1_text("data/synthetic_target_design.bed"), test_id="T01", build="GRCh38")
    t01_genes, _ = ingest("PER_GENE_TABLE", sb1_text("data/synthetic_per_gene_table.tsv"), test_id="T01")
    t02, _ = ingest("REGION_THRESHOLDS", sb1_text("data/synthetic_thresholds.bed"), test_id="T02", build="GRCh38")
    t03, _ = ingest("REPORT_STATEMENT", STATEMENTS_T03, test_id="T03")
    return {"RUN": run, "T01d": t01_design, "T01g": t01_genes, "T02": t02, "T03": t03}


@pytest.fixture(scope="module")
def pinned(tmp_path_factory):
    folder = tmp_path_factory.mktemp("pin")
    return pin_exon_table(register_for(folder, sb1_text("data/synthetic_exons.tsv")), "SYN-E01", folder, "exons.tsv")


def test_the_five_source_summaries_equal_the_spec(sources):
    got = [sources[k].summary() for k in ("RUN", "T01d", "T01g", "T02", "T03")]
    assert got == EXPECTED_2B["sources"]


def test_the_thin_ledger_of_the_spec_validates():
    assert validate_thin_ledger(EXPECTED_2B["thin_ledger"]) == EXPECTED_2B["thin_ledger_errors"] == []


def test_the_pinned_exon_table_has_the_spec_digest(pinned):
    assert pinned.pinned is not None and pinned.pinned.pin() == EXPECTED_2C["exon_table_pin"] | {"resource": "SYN-E01"}


def test_t02_lenses_equal_the_spec(sources, pinned):
    got = lens_from_named_counts(pinned.pinned, sources["T02"], GENES)
    assert got == [x for x in EXPECTED_2C["lenses"] if x["test_id"] == "T02"]


def test_t03_lenses_limitations_and_abstention_equal_the_spec(sources, pinned):
    table = ExonTable.from_text(sb1_text("data/synthetic_exons.tsv"))
    result = gene_level_lenses("T03", [sources["T03"]], GENES, transcripts_from_table(table, GENES))
    assert result["lenses"] == [x for x in EXPECTED_2C["lenses"] if x["test_id"] == "T03"]
    assert result["limitations"] == [x for x in EXPECTED_2C["limitations"] if x["test_id"] == "T03"]
    expected = next(a for a in EXPECTED_2C["abstentions"] if a["code"] == "COVERAGE_UNKNOWN" and "T03" in a["message"])
    assert result["abstentions"] == [expected]


def test_next_evidence_from_the_spec_lenses_equals_the_spec():
    assert next_evidence_from_lenses(EXPECTED_2C["lenses"]) == EXPECTED_2C["next_evidence"]


def test_limitation_texts_equal_the_spec_for_the_lenses_this_package_builds_alone():
    """T01 is left out on purpose: its spec lenses combine a design BED with a gene table (SB1-13, positional combination, not in this package)."""
    spec = {(x["test_id"], x["gene"]): x for x in EXPECTED_2C["limitations"]}
    checked = 0
    for lens in EXPECTED_2C["lenses"]:
        key = (lens["test_id"], lens["gene"])
        if key in spec and lens["test_id"] in ("T02", "T03"):
            assert limitation_for(lens) == spec[key]
            checked += 1
    assert checked >= 4


def test_registry_recommendations_equal_the_spec_2a(tmp_path):
    from ext_helpers import PACKAGE

    registry = load_registry((PACKAGE / "examples" / "inputs" / "pipeline_registry.tsv").read_text(encoding="ascii"))
    expected = sb1_json("expected/example_2a_fingerprints.json")
    assert recommend(registry, platform="short_read", build="GRCh38") == expected["A"]["recommendations"]
    assert recommend(registry, platform="short_read") == expected["D"]["recommendations"]
    assert recommend(registry, platform="unknown") == expected["B"]["recommendations"] == []


def test_the_ingest_summaries_validate_against_the_spec_schema(sources):
    jsonschema = pytest.importorskip("jsonschema")
    schema = sb1_json("schemas/sb1_coverage_ingest.schema.json")
    summaries = [sources[k].summary() for k in ("RUN", "T01d", "T01g", "T02", "T03")]
    for summary in summaries:
        jsonschema.validate(summary, schema)
    with pytest.raises(jsonschema.ValidationError):  # a field the schema does not allow (AT-2c-4: no coordinates in shareable fields)
        jsonschema.validate(dict(summaries[0], coordinates=[1, 2]), schema)


def test_the_abstention_text_of_make_abstention_is_what_the_spec_example_holds():
    spec = next(a for a in EXPECTED_2C["abstentions"] if a["code"] == "GENE_NOT_RESOLVED")
    assert make_abstention("GENE_NOT_RESOLVED", quantity=1.0, k=1).model_dump(mode="json") == spec


def test_amend_and_attach_work_on_a_real_synthetic_run():
    from ext_helpers import IMP22_EXAMPLES
    from genoarch_resources import Register
    from genoarch_variants import Declared, load_bundle, run_s02

    register = Register.from_files([IMP22_EXAMPLES / "synthetic_register.tsv"])
    bundle = load_bundle(
        register,
        IMP22_EXAMPLES,
        reference=("SYN-V01", "synthetic_reference.tsv"),
        panel=("SYN-V02", "synthetic_panel.tsv"),
        qc_reference=("SYN-V03", "synthetic_qc_reference.json"),
    )
    run = run_s02(
        (IMP22_EXAMPLES / "synthetic_single_grch38.vcf").read_text(encoding="utf-8"),
        at="2026-12-25T00:00:00.000Z",
        run_id="run_ext",
        declared=Declared(assay="WES"),
        bundle=bundle,
    )
    amended = amend_report(run.report)
    assert "pipeline" not in amended and amended["upstream"] == run.report.model_dump(mode="json")["pipeline"]
    assert amended["amendments"]["label"] == "DEFAULT_ASSUMED:D167"
    registry = load_registry((__import__("ext_helpers").PACKAGE / "examples" / "inputs" / "pipeline_registry.tsv").read_text(encoding="ascii"))
    with_recs = attach_recommendations(run.fingerprint, registry, build="GRCh38")
    assert [r["registry_id"] for r in with_recs.recommendations] == [
        r["registry_id"] for r in recommend(registry, platform=run.fingerprint.platform["value"], build="GRCh38")
    ]
    assert json.dumps(amended)  # the amended report is plain JSON
