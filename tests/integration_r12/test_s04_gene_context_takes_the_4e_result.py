"""SB4-01 (IMP84 notes): the entry that sub-step 4e hands to S04 `gene_context` is accepted by `genoarch_evidence`.

The 4e combiner (`genoarch_curation`) and the S04 models (`genoarch_evidence`) do not import each other, so only a root test can keep the key names and the
mechanism word list in step. The adapter that would pass the 4e result on is not built (register row OWN05-287); this test only builds the entry by hand from
the keys, as the proposal describes. All data is SYNTHETIC; nothing here touches the network. Research use only.
"""
from __future__ import annotations

import sys
import typing
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
for _name in (
    "genoarch_curation", "genoarch_evidence", "genoarch_schema", "genoarch_interop", "genoarch_prov", "genoarch_dag", "genoarch_resources", "genoarch_routing",
):
    _path = str(PACKAGES / _name)
    if _path not in sys.path:
        sys.path.append(_path)

CASES = {
    "one_mechanism": [("mono", "lof")],
    "two_mechanisms": [("mono", "lof"), ("mono", "gof")],
    "no_mechanism": [("mono", None)],
}


def four_e_result(terms):
    from genoarch_curation import SYNTHETIC_TABLES, SourceRecord, combine_gene

    records = [SourceRecord(source="src1", release="R1", producer="curator", moi_term=m, consequence_term=c) for m, c in terms]
    return combine_gene("GENE_A", records, SYNTHETIC_TABLES)


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_entry_built_from_the_4e_keys_is_accepted(name):
    from genoarch_evidence.models import GeneContext

    result = four_e_result(CASES[name])
    entry = {"moi": result["primary_moi"], "mechanism": result["mechanism"], "mechanism_set": result["mechanism_set"],
             "pvs1_allowed": result["pvs1_allowed"], "pp3_cap": result["pp3_cap"]}
    ctx = GeneContext(**entry)
    assert list(ctx.mechanism_set) == result["mechanism_set"]


def test_the_word_list_of_the_set_is_the_4e_list():
    from genoarch_curation.vocab import MECHANISMS
    from genoarch_evidence.models import GeneContext

    inner = typing.get_args(typing.get_args(GeneContext.model_fields["mechanism_set"].annotation)[0])[0]
    assert typing.get_args(inner) == tuple(MECHANISMS)
