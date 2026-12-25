"""S19 to S02 and sub-step 2b: declared values, the thin ledger, coverage lists, and the S02 code that names the test."""
from genoarch_intake_ext import to_s02
from genoarch_intake_ext.s02 import S02_BUILD_OF, declared_build_of, declared_for_s02
from genoarch_variants import Declared
from genoarch_variants.abstain import TEMPLATES

from ._helpers import example_models, held, triaged


def test_the_coverage_lists_come_from_the_feeds():
    case, _intake, result = example_models()
    feed = to_s02(case, result)
    assert feed.coverage_ingest_test_ids == result.feeds.s02["coverage_ingest_test_ids"] == ["T01"]
    assert feed.coverage_unknown_test_ids == result.feeds.s02["coverage_unknown_test_ids"] == ["T02"]
    assert feed.pedigree_declared is False


def test_every_unknown_coverage_id_becomes_the_s02_code_naming_the_test():
    case, _intake, result = example_models()
    feed = to_s02(case, result)
    assert [(c.test_id, c.code) for c in feed.coverage_unknown] == [("T02", "COVERAGE_UNKNOWN")]
    assert "{test}" in TEMPLATES["COVERAGE_UNKNOWN"]  # a code of the real S02 package, whose message names the test (SB1 test AT-2b-3)


def test_the_thin_ledger_holds_one_row_per_prior_test_with_s19_names():
    case, _intake, result = example_models()
    rows = to_s02(case, result).thin_tests
    assert [(r.test_id, r.method, r.report_year, r.analysis_scope, r.genome_build, r.coverage) for r in rows] == [
        (t.test_id, t.method, t.report_year, t.analysis_scope, t.genome_build, t.coverage) for t in case.prior_tests
    ]


def test_the_s19_coverage_words_are_passed_through_unmapped():
    case, _intake, result = example_models()
    assert {r.coverage for r in to_s02(case, result).thin_tests} == {"REPORT_STATEMENT", "UNKNOWN"}


def test_declared_build_and_sex_make_a_real_declared_record():
    case, _intake, result = example_models()
    declared = declared_for_s02(to_s02(case, result))
    assert isinstance(declared, Declared) and (declared.build, declared.sex) == ("GRCh38", "M") and declared.pedigree == []


def test_the_t2t_spelling_is_mapped_once_here():
    assert S02_BUILD_OF == {"GRCh37": "GRCh37", "GRCh38": "GRCh38", "T2T_CHM13": "CHM13"}
    assert [declared_build_of(a) for a in ("GRCh37", "GRCh38", "T2T_CHM13", None, "UNKNOWN")] == ["GRCh37", "GRCh38", "CHM13", None, None]


def test_an_unknown_sex_and_a_missing_assembly_stay_undeclared():
    case, _intake, result = triaged(["set", "case.sex", "unknown"], ["set", "case.variants", []], ["set", "case.assembly", None])
    feed = to_s02(case, result)
    assert feed.declared_sex is None and feed.declared_build is None


def test_a_held_intake_passes_nothing_on():
    case, _intake, result = held()
    feed = to_s02(case, result)
    assert feed.abstention is not None and feed.abstention.code == "ADAPT_INTAKE_HELD" and feed.thin_tests == [] and feed.coverage_unknown == []
