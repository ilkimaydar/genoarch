"""Property tests for the bridge (hypothesis). Every generated case starts from a SYNTHETIC example."""
import json
import re
import string
from typing import get_args

from genoarch_intake.bridge import REFUSAL_MESSAGES, RefusalCode, convert, convert_text, derive_case_id, hgvs_g_to_key, triage_file
from genoarch_schema import CaseSpec, canonical_json, completeness_triage
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ._fixtures import envelope, pair
from .test_bridge import set_path

SETTINGS = settings(max_examples=120, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
PATH_TOKEN = re.compile(r"^(?:<model>|[A-Za-z0-9_\[\]-]+|<invalid_key>)(?:\.(?:[A-Za-z0-9_\[\]-]+|<invalid_key>))*$")
MARK = "ZQX"

# paths of the complete example that a generated edit may replace
PATHS = [
    "case_spec.present_phenotypes", "case_spec.absent_phenotypes", "case_spec.variants", "case_spec.assembly", "case_spec.inheritance", "case_spec.sex",
    "case_spec.onset_hpo", "case_spec.schema_version", "case_intake.f1_case_ref", "case_intake.f1_gate", "case_intake.intake_year",
    "case_intake.phenotyping", "case_intake.phenotyping.source", "case_intake.phenotyping.last_review_year", "case_intake.prior_tests_status",
    "case_intake.prior_tests", "case_intake.prior_tests.0.method", "case_intake.prior_tests.0.report_year", "case_intake.prior_tests.1.data_available",
    "case_intake.prior_variants_status", "case_intake.prior_variants", "case_intake.family", "case_intake.family.pedigree", "case_intake.samples.proband_dna",
    "case_intake.ancestry_status", "case_spec", "case_intake",
]
MARKER = st.text(alphabet=string.ascii_letters + string.digits + " ", min_size=8, max_size=24).map(lambda t: MARK + " " + t)
LEAVES = st.one_of(st.none(), st.booleans(), st.integers(-5, 3000), st.floats(allow_nan=False, allow_infinity=False, width=32), st.text(max_size=12), MARKER)
JSON_VALUES = st.recursive(LEAVES, lambda inner: st.one_of(st.lists(inner, max_size=3), st.dictionaries(st.text(max_size=8), inner, max_size=3)), max_leaves=6)
EDITS = st.lists(st.tuples(st.sampled_from(PATHS), JSON_VALUES), max_size=4)


def edited(edits):
    doc = pair("complete")
    for path, value in edits:
        try:
            set_path(doc, path, value)
        except (KeyError, IndexError, TypeError, ValueError):
            continue  # an earlier edit removed the parent; skip this one
    return doc


def invariants(result):
    assert result.ok == (result.refusal is None)
    if result.ok:
        assert result.case is not None and result.intake is not None and result.notes
        return
    refusal = result.refusal
    assert refusal.code in get_args(RefusalCode)
    assert refusal.message == REFUSAL_MESSAGES[refusal.code]
    assert 1 <= len(refusal.paths) <= 20 and refusal.paths == sorted(set(refusal.paths))
    assert all(PATH_TOKEN.match(p) for p in refusal.paths), refusal.paths
    assert MARK not in result.model_dump_json()


@SETTINGS
@given(EDITS)
def test_convert_is_total_and_never_echoes_a_value(edits):
    invariants(convert(edited(edits)))


@SETTINGS
@given(EDITS)
def test_text_and_object_forms_agree(edits):
    doc = edited(edits)
    assert canonical_json(convert_text(json.dumps(doc))) == canonical_json(convert(doc))


@SETTINGS
@given(EDITS)
def test_conversion_is_deterministic(edits):
    doc = edited(edits)
    assert canonical_json(convert(doc)) == canonical_json(convert(json.loads(json.dumps(doc))))


@SETTINGS
@given(EDITS)
def test_triage_file_is_the_shipped_triage_after_conversion(edits):
    doc = edited(edits)
    result = convert(doc)
    out = triage_file(doc)
    if result.ok:
        assert canonical_json(out) == canonical_json(completeness_triage(result.case, result.intake))
    else:
        assert out.verdict == "HOLD" and out.abstention.code == "HOLD_SCHEMA" and out.abstention.fields == result.refusal.paths
        assert out.checklist == [] and out.spec_hash is None


@SETTINGS
@given(JSON_VALUES)
def test_any_json_value_is_handled(value):
    invariants(convert(value))
    invariants(convert_text(json.dumps(value)))


ENVELOPE_KEYS = st.sampled_from(["case_spec", "case_intake", "file_type", "file_version", "_label", "provenance", "research_use_only", "x"])


@SETTINGS
@given(st.dictionaries(ENVELOPE_KEYS, JSON_VALUES))
def test_any_envelope_shaped_object_is_handled(doc):
    invariants(convert(doc))


ENUM_EDITS = st.fixed_dictionaries(
    {
        "case_intake.f1_gate": st.sampled_from(["OPEN", "CLOSED", "UNKNOWN"]),
        "case_spec.sex": st.sampled_from(["F", "M", "unknown"]),
        "case_spec.inheritance": st.sampled_from(["AD", "AR", "XLD", "XLR", "MT", "unknown"]),
        "case_spec.assembly": st.sampled_from(["GRCh37", "GRCh38", None]),
        "case_spec.onset_hpo": st.sampled_from([None, "HP:0003593", "HP:0003577"]),
        "case_intake.phenotyping.last_review_year": st.sampled_from([None, 2020, 2025, 2026]),
        "case_intake.prior_tests.0.report_year": st.sampled_from([None, 2012, 2020, 2026]),
        "case_intake.prior_tests.0.genome_build": st.sampled_from(["GRCh37", "GRCh38", "UNKNOWN", "T2T_CHM13"]),
        "case_intake.prior_tests.1.coverage": st.sampled_from(["NONE", "UNKNOWN", "REGION_FILE", "PER_GENE_TABLE"]),
        "case_intake.family.pedigree": st.sampled_from(["NONE", "DRAWN_ONLY", "STRUCTURED_AVAILABLE", "UNKNOWN"]),
        "case_intake.ancestry_status": st.sampled_from(["DECLARED_SELF", "DECLARED_FROM_LAB", "NOT_DECLARED", "DECLINED"]),
        "case_intake.intake_year": st.integers(2020, 2030),
    }
)


@SETTINGS
@given(ENUM_EDITS, st.lists(st.sampled_from(["chr1:g.100000001A>G", "chrX:g.5000A>T", "chrM:g.100A>G", "2:g.77C>T"]), max_size=4, unique=True))
def test_valid_edits_always_convert_and_triage_like_the_shipped_engine(edits, variants):
    doc = pair("complete")
    for path, value in edits.items():
        set_path(doc, path, value)
    doc["case_spec"]["variants"] = variants
    result = convert(doc)
    assert result.ok, result.refusal
    assert len(result.case.variants) == len(variants)
    assert canonical_json(triage_file(doc)) == canonical_json(completeness_triage(result.case, result.intake))


@SETTINGS
@given(st.from_regex(r"[A-Za-z0-9_-]{8,64}", fullmatch=True))
def test_derived_case_id_is_always_accepted_by_the_case_spec(ref):
    case_id = derive_case_id(ref)
    assert case_id == derive_case_id(ref)
    CaseSpec.model_validate({"case_id": case_id, "created_year": 2026, "requested_stages": ["case_intake"]})


CONTIGS = st.sampled_from(["1", "9", "22", "X", "Y", "M", "0", "23", "01", "XY", "MT", "5X"])
ALLELES = st.text(alphabet="ACGT", min_size=1, max_size=55)


@SETTINGS
@given(st.sampled_from(["", "chr"]), CONTIGS, st.integers(0, 10**11), ALLELES, ALLELES)
def test_hgvs_to_key_matches_an_independent_oracle(prefix, contig, position, ref, alt):
    text = f"{prefix}{contig}:g.{position}{ref}>{alt}"
    expected = None
    if contig in {"M", "X", "Y"} or (contig.isdigit() and 1 <= int(contig) <= 22 and not contig.startswith("0")):
        if 1 <= position < 10**10 and len(ref) <= 50 and len(alt) <= 50:
            expected = f"{'MT' if contig == 'M' else contig}-{position}-{ref}-{alt}"
    assert hgvs_g_to_key(text) == expected


@SETTINGS
@given(st.text(max_size=60))
def test_hgvs_to_key_never_raises(text):
    key = hgvs_g_to_key(text)
    assert key is None or re.fullmatch(r"(?:[1-9]|1[0-9]|2[0-2]|X|Y|MT)-[1-9][0-9]{0,9}-[ACGT]{1,50}-[ACGT]{1,50}", key)


@SETTINGS
@given(st.lists(st.sampled_from(["HP:0001250", "HP:0001263", "HP:0001252", "HP:0000252", "HP:0001249", "HP:0000316", "HP:0000028"]), max_size=7, unique=True))
def test_term_lists_keep_their_counts(present):
    doc = envelope("complete")
    doc["case_spec"]["present_phenotypes"] = present
    doc["case_spec"]["absent_phenotypes"] = ["HP:0001627"]
    result = convert(doc)
    assert result.ok
    assert len(result.case.present_phenotypes) == len(present) and result.case.absent_phenotypes == ["HP:0001627"]
