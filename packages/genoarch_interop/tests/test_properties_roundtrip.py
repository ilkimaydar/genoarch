"""Property tests: import, export and import again keep what level 1 carries, and declare exactly what it loses."""
from genoarch_interop import export_level1, import_phenopacket, lost_fields
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from .helpers import genomic_interpretation, phenopacket, trio_family, vcf_record

SETTINGS = settings(max_examples=120, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
HPO = "2026-12-09"
TERM = st.integers(min_value=1, max_value=9999999).map(lambda n: f"HP:{n:07d}")
SEX = st.sampled_from(["FEMALE", "MALE", "UNKNOWN_SEX"])
VERSION = st.sampled_from(["2", "2.0", "2.0.2"])


def case_of(doc, case_id="case_synth00001"):
    result = import_phenopacket(doc, case_id=case_id, created_year=2026)
    assert result.case is not None
    return result.case


@st.composite
def term_sets(draw):
    present = draw(st.sets(TERM, max_size=12))
    excluded = draw(st.sets(TERM, max_size=12)) - present
    return sorted(present), sorted(excluded)


@SETTINGS
@given(term_sets(), SEX, VERSION)
def test_phenotype_only_round_trip_keeps_terms_and_the_hash(terms, sex, version):
    present, excluded = terms
    case = case_of(phenopacket(present=present, excluded=excluded, sex=sex, version=version))
    exported = export_level1(case, hpo_version=HPO)
    again = case_of(exported.artefact, case_id="case_synth00002")
    assert [(t.hpo_id, t.status) for t in again.phenotype_terms] == [(t.hpo_id, t.status) for t in case.phenotype_terms]
    assert again.spec_hash() == case.spec_hash() and exported.loss_manifest == [] and exported.sidecar["not_exported"] == []
    assert exported.artefact["metaData"]["phenopacketSchemaVersion"] == "2.0"


@SETTINGS
@given(term_sets(), st.lists(st.integers(min_value=1000, max_value=9000000), unique=True, max_size=6), st.booleans(), st.booleans())
def test_the_manifest_always_equals_the_measured_loss(terms, positions, family, consanguinity):
    present, excluded = terms
    variants = [genomic_interpretation(vcf=vcf_record(pos=p)) for p in positions]
    proband = phenopacket(present=present, excluded=excluded, variants=variants)
    doc = trio_family(proband, consanguinity=consanguinity) if family else proband
    result = import_phenopacket(doc, case_id="case_synth00001", created_year=2026)
    if result.case is None:  # consanguinity can contradict an excluded HP:0025820; nothing to export then
        assert result.refusal.code == "E_CONTRADICTION"
        return
    case = result.case
    exported = export_level1(case, hpo_version=HPO)
    again = case_of(exported.artefact, case_id="case_synth00002")
    a, b = case.question_view(), again.question_view()
    measured = sorted(k for k in a if a[k] != b[k])
    assert [m["field"] for m in exported.loss_manifest] == measured == lost_fields(case)
    assert [(t.hpo_id, t.status) for t in again.phenotype_terms] == [(t.hpo_id, t.status) for t in case.phenotype_terms]


@SETTINGS
@given(term_sets(), st.sampled_from(["case_synth00001", "case_synth00077", "case_other00099"]))
def test_the_export_does_not_depend_on_the_callers_case_id(terms, case_id):
    present, excluded = terms
    doc = phenopacket(present=present, excluded=excluded)
    a = export_level1(case_of(doc, case_id=case_id), hpo_version=HPO)
    b = export_level1(case_of(doc, case_id="case_synth00001"), hpo_version=HPO)
    assert a.to_json() == b.to_json() and case_id not in a.to_json()
