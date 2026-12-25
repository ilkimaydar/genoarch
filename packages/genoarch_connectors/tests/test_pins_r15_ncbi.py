"""R15 pins for the two database lists and the id cap of the NCBI adapters (rows PIN15-connectors-030, -031 and -024).

`DATABASES` is the set of NCBI databases that esearch and esummary accept (PubMed and ClinVar; the name of the old test says the same). `EFETCH_DATABASES` is
the set that efetch accepts (PubMed only: the package README lists ClinVar efetch among the things it does not cover, and the adapter flags it UNVERIFIED).
The refusal text lists the allowed names, and `require_choice` says in its docstring that it never repeats the rejected value. The old suite matches only the
start of that text, so an extra allowed name went unseen. These tests compare the whole text and refuse names outside the lists. No request is sent; the
adapters only build requests here.
"""

from __future__ import annotations

import pytest
from genoarch_connectors import NcbiEFetch, NcbiESearch, NcbiESummary
from genoarch_connectors.adapters import ncbi
from genoarch_connectors.errors import EgressRefusedError, InvalidArgumentError

OTHER_DATABASES = ["gene", "protein", "snp", "ClinVar"]


@pytest.mark.parametrize("db", ["pubmed", "clinvar"])
def test_esearch_and_esummary_build_a_request_for_each_of_the_two_databases(db: str) -> None:
    """Both adapters carry the database name into the request unchanged."""
    assert dict(NcbiESearch().build_request(db=db, term="FBN1").params)["db"] == db
    assert dict(NcbiESummary().build_request(db=db, ids=["1"]).params)["db"] == db


@pytest.mark.parametrize("db", OTHER_DATABASES)
def test_esearch_and_esummary_refuse_every_other_database_and_say_which_two_are_allowed(db: str) -> None:
    """The refusal lists exactly the two allowed names, in this order; the value that was refused is not repeated."""
    for build in (lambda: NcbiESearch().build_request(db=db, term="FBN1"), lambda: NcbiESummary().build_request(db=db, ids=["1"])):
        with pytest.raises(InvalidArgumentError) as raised:
            build()
        assert str(raised.value) == "database must be one of: pubmed, clinvar" and db not in str(raised.value)
    assert ncbi.DATABASES == ("pubmed", "clinvar")


def test_efetch_builds_a_request_for_pubmed_only() -> None:
    """The one allowed name goes into the request; ClinVar has its own refusal text (not built) and every other name gets the list of allowed names."""
    assert dict(NcbiEFetch().build_request(db="pubmed", ids=["1"]).params)["db"] == "pubmed"
    with pytest.raises(InvalidArgumentError, match="not built"):
        NcbiEFetch().build_request(db="clinvar", ids=["1"])
    for db in OTHER_DATABASES:
        with pytest.raises(InvalidArgumentError) as raised:
            NcbiEFetch().build_request(db=db, ids=["1"])
        assert str(raised.value) == "database must be one of: pubmed" and db not in str(raised.value)
    assert ncbi.EFETCH_DATABASES == ("pubmed",)


@pytest.mark.parametrize("adapter", [NcbiESummary(), NcbiEFetch()], ids=["esummary", "efetch"])
def test_esummary_and_efetch_carry_200_ids_and_refuse_201(adapter) -> None:
    """`MAX_IDS` (ncbi.py) is how many ids one esummary or efetch request may carry: 200 are joined with commas, the 201st is refused.

    The old suite refuses 201 ids but never builds a request with 200, so a cap of 199 went unseen. No source states the number except the name of that old test
    (one to 200), so this test pins the current value.
    """
    assert ncbi.MAX_IDS == 200
    ids = [str(number) for number in range(1, 201)]
    assert dict(adapter.build_request(db="pubmed", ids=ids).params)["id"] == ",".join(ids)
    with pytest.raises(EgressRefusedError):
        adapter.build_request(db="pubmed", ids=[*ids, "201"])
