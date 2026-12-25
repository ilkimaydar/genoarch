"""S19 to S02 and sub-step 2b (variant ingestion, prior-test coverage): declared values, the thin test ledger and the coverage lists.

`SB1ThinTest` is an integration shim: sub-step 2b has no package on the branch, so the model follows SB1 section 2b (`ThinTest`, S19's names and enums).
SB1 says S19 supersedes it at R2, and its task SB1-10 owns the migration (OWNER SB1-D1). The coverage words of S19 are passed through unchanged: no table
maps them to SB1's coverage kinds (IFC01-S02COV: neither spec writes it), so none is invented here. `declared.pedigree` is the PED itself, which S19 does
not hold, so only the flag travels (IFC01-S02FEEDS). Every id with unknown coverage becomes the S02 code `COVERAGE_UNKNOWN` naming the test (SB1 test
AT-2b-3).
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Literal, Optional

from genoarch_schema import CaseSpec, TriageResult
from pydantic import StringConstraints

from ._feeds import read_feed
from ._models import StrictModel
from .policy import AdapterAbstention

if TYPE_CHECKING:
    from genoarch_variants import Declared

TestRef = Annotated[str, StringConstraints(pattern=r"^T[0-9]{2}$")]
_KEYS = ("coverage_ingest_test_ids", "coverage_unknown_test_ids", "pedigree_declared")
S02_BUILD_OF = {"GRCh37": "GRCh37", "GRCh38": "GRCh38", "T2T_CHM13": "CHM13"}  # IFC04 TH05: one map at S02 for the T2T_CHM13 spelling


def declared_build_of(assembly: Optional[str]) -> Optional[Literal["GRCh37", "GRCh38", "CHM13"]]:
    """S02's word for a build of the case model; None for no assembly or a word S02 does not take (the case's own assembly holds two words today)."""
    return S02_BUILD_OF.get(assembly) if assembly else None  # type: ignore[return-value]


class SB1ThinTest(StrictModel):
    """Integration shim, SB1 section 2b `ThinTest`: the fields 2b keys on, with S19's names."""

    test_id: TestRef
    method: str
    report_year: Optional[int]
    analysis_scope: str
    genome_build: str
    coverage: str


class CoverageUnknown(StrictModel):
    """One S02 abstention reason: the code names the test (it is a code of `genoarch_variants.abstain`)."""

    test_id: TestRef
    code: Literal["COVERAGE_UNKNOWN"] = "COVERAGE_UNKNOWN"


class S02Feed(StrictModel):
    """What S19 hands S02 and 2b: declared build and sex, whether a pedigree was declared, and which prior tests lack a coverage statement."""

    declared_build: Optional[Literal["GRCh37", "GRCh38", "CHM13"]]
    declared_sex: Optional[Literal["M", "F"]]
    pedigree_declared: bool
    coverage_ingest_test_ids: list[TestRef]
    coverage_unknown_test_ids: list[TestRef]
    coverage_unknown: list[CoverageUnknown]
    thin_tests: list[SB1ThinTest]
    abstention: Optional[AdapterAbstention] = None


def to_s02(case: CaseSpec, result: TriageResult) -> S02Feed:
    """The S02 and 2b feed: declared build and sex from the case, the two coverage lists from `feeds.s02`, the thin ledger from the case's prior tests."""
    feed, abstention = read_feed(result, "s02", _KEYS)
    if feed is None:
        return S02Feed(
            declared_build=None, declared_sex=None, pedigree_declared=False, coverage_ingest_test_ids=[], coverage_unknown_test_ids=[], coverage_unknown=[],
            thin_tests=[], abstention=abstention,
        )
    unknown = list(feed["coverage_unknown_test_ids"])
    return S02Feed(
        declared_build=declared_build_of(case.assembly),
        declared_sex=case.sex if case.sex in ("M", "F") else None,  # type: ignore[arg-type]
        pedigree_declared=bool(feed["pedigree_declared"]),
        coverage_ingest_test_ids=list(feed["coverage_ingest_test_ids"]),
        coverage_unknown_test_ids=unknown,
        coverage_unknown=[CoverageUnknown(test_id=test_id) for test_id in unknown],
        thin_tests=[
            SB1ThinTest(
                test_id=t.test_id, method=t.method, report_year=t.report_year, analysis_scope=t.analysis_scope, genome_build=t.genome_build, coverage=t.coverage
            )
            for t in case.prior_tests
        ],
    )


def declared_for_s02(feed: S02Feed) -> "Declared":
    """The `genoarch_variants.Declared` record for the values the intake knows (build and sex); pedigree rows, assay and lab QC stay empty."""
    from genoarch_variants import Declared

    return Declared(build=feed.declared_build, sex=feed.declared_sex)
