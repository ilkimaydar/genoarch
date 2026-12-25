"""Review VER21 probes made permanent: each test failed, or could not fail, on the builder's branch (see the commit messages). SYNTHETIC data only."""

import genoarch_mito_validity_ext as ext

ROW = ext.CombiningRow


def _table(rows):
    return ext.CombiningTable(ruleset="toy", source="SYNTHETIC", status="SYNTHETIC", rows=tuple(rows))


def _request(counted):
    return ext.VariantRequest(id="MT-1-A-C", locus=None, predictor_listed=None, counted=tuple(counted), uncounted=(), entry_forms=())


def _item(code, direction, strength):
    return ext.CountedItem(code=code, direction=direction, strength=strength, status="person_entered")


def test_a_variant_with_no_counted_criterion_abstains_with_no_evidence_whatever_the_table_says():
    table = _table([ROW(tier="up", side="pathogenic", all_of=(ext.Clause(direction="pathogenic", strength="supporting", minimum=1),))])
    result = ext.classify_chrm(_request([]), table)
    assert result.status == "abstained" and result.tier is None and result.counts == {} and result.points is None
    assert result.abstention.code == "NO_EVIDENCE" and "not a VUS result" in result.abstention.message and result.abstention.subject == "MT-1-A-C"
    # a table with a row that needs nothing must not turn an empty set into a tier either
    free = _table([ROW(tier="up", side="pathogenic", all_of=())])
    assert ext.classify_chrm(_request([]), free).tier is None


def test_one_counted_criterion_that_no_row_holds_for_still_gives_the_uncertain_tier():
    table = _table([ROW(tier="up", side="pathogenic", all_of=(ext.Clause(direction="pathogenic", strength="strong", minimum=1),))])
    result = ext.classify_chrm(_request([_item("PP3", "pathogenic", "supporting")]), table)
    assert result.status == "classified" and result.tier == table.uncertain_tier and result.matched == ()
