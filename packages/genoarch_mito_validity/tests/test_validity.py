"""Sub-step 4c: the GenCC reader, the as-of views, the resolver, the reconstruction test and acceptance tests A3 and A4 (backlog SB3-08 to SB3-10)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from genoarch_mito_validity import (
    DEFAULT_COLUMNS,
    KNOWN_FIRST_COLUMNS,
    ArchivedTable,
    DosageEntry,
    DosageSnapshot,
    GenCCHeaderError,
    GenCCRow,
    PinInfo,
    S4cParams,
    ValidityStore,
    admit_row_filter,
    read_gencc_tsv,
    reconstruction_test,
    run_4c,
    s05_headlines,
    scope_findings,
    select_view,
)
from genoarch_mito_validity.reconstruction import MIN_ARCHIVES, THRESHOLD, stable_key
from genoarch_mito_validity.validity import UNMAPPED, Context, S4cInput, normalise_term
from pydantic import ValidationError

from ._helpers import DIGEST_A, DIGEST_B, gene_refs, make_archive, make_store, sb3_rows

HEADER = "\t".join(
    [
        "sgc_id",
        "version_number",
        "gene_curie",
        "gene_symbol",
        "disease_curie",
        "moi",
        "submitter",
        "classification",
        "evaluated_date",
        "submitted_date",
        "pmids",
    ]
)


def tsv(*records: str) -> str:
    return HEADER + "\n" + "\n".join(records) + "\n"


def good(gene="HGNC:1100", disease="MONDO:0000001", term="Strong", evaluated="2022-01-02", pmids="111;222", submitter="S1"):
    return "\t".join(["sgc_1", "1", gene, "SYN", disease, "AD", submitter, term, evaluated, "2022-01-03", pmids])


def resolve(gene="GENE_A", **kwargs):
    store = kwargs.pop("store", None) or make_store()
    return run_4c(S4cInput(genes=gene_refs((gene,)), **kwargs), store)


# ----------------------------------------------------------------------------- reader (A3)
def test_reader_reads_good_rows_and_sorts_pmids():
    table = read_gencc_tsv(tsv(good()))
    assert table.skipped == 0 and table.issues == ()
    row = table.rows[0]
    assert (row.gene, row.disease, row.term, row.evaluated, row.pmids) == ("HGNC:1100", "MONDO:0000001", "Strong", "2022-01-02", ("111", "222"))


def test_reader_refuses_a_legacy_or_unknown_header():
    with pytest.raises(GenCCHeaderError) as caught:
        read_gencc_tsv("uuid\tgene_symbol\tclassification\n1\tA\tStrong\n")
    assert caught.value.code == "GENCC_HEADER_UNKNOWN"
    assert KNOWN_FIRST_COLUMNS == ("sgc_id", "version_number", "gene_curie")


def test_reader_refuses_an_empty_table_and_a_missing_mapped_column():
    with pytest.raises(GenCCHeaderError):
        read_gencc_tsv("")
    with pytest.raises(GenCCHeaderError):
        read_gencc_tsv("sgc_id\tversion_number\tgene_curie\tother\n")


def test_reader_skips_bad_rows_and_lists_them_without_cell_text():
    table = read_gencc_tsv(tsv(good(gene="GENE_A"), good(disease="not mondo"), good(evaluated="2022-99-99"), "a\tb", good()))
    assert len(table.rows) == 1 and table.skipped == 4
    assert table.issues == ("row 2: GENE_NOT_HGNC", "row 3: DISEASE_NOT_MONDO", "row 4: ROW_INVALID", "row 5: ROW_WIDTH")
    assert all("not mondo" not in issue for issue in table.issues)


def test_reader_maps_other_disease_ids_only_through_a_given_map():
    assert read_gencc_tsv(tsv(good(disease="OMIM:100000"))).rows == ()
    mapped = read_gencc_tsv(tsv(good(disease="OMIM:100000")), disease_map={"OMIM:100000": "MONDO:0000002"})
    assert mapped.rows[0].disease == "MONDO:0000002"


def test_reader_excludes_submitters_and_counts_them():
    table = read_gencc_tsv(tsv(good(submitter="S1"), good(submitter="S2")), exclude_submitters=["S2"])
    assert [r.submitter for r in table.rows] == ["S1"] and table.skipped == 1


def test_reader_column_map_replaces_placeholder_names():
    header = "sgc_id\tversion_number\tgene_curie\tdis\tmoi_x\tsub\tclass_x\tevd\tsbd\tpm\n"
    text = header + "1\t1\tHGNC:5\tMONDO:0000003\tAD\tS1\tModerate\t2022-02-02\t\t\n"
    cmap = {"disease": "dis", "moi": "moi_x", "submitter": "sub", "term": "class_x", "evaluated": "evd", "submitted": "sbd", "pmids": "pm"}
    assert read_gencc_tsv(text, column_map=cmap).rows[0].term == "Moderate"
    assert set(DEFAULT_COLUMNS) == set(cmap)


def test_unmapped_terms_are_listed_and_block_the_resolver():
    rows = sb3_rows() + [GenCCRow(gene="GENE_A", disease="DIS_9", moi="AD", submitter="S9", term="Confirmed", evaluated="2024-01-01")]
    store = make_store(rows)
    assert store.unmapped_terms() == ["Confirmed"] and normalise_term("Confirmed") == UNMAPPED
    out = resolve(store=store)
    assert out.verdict == "abstained" and out.abstentions[0].code == "GENCC_TERM_UNMAPPED"


# ----------------------------------------------------------------------------- resolver
def test_every_assertion_is_listed_with_submitter_and_dates():
    pair = resolve().genes[0].pairs[0]
    assert [(a.submitter, a.term, a.evaluated) for a in pair.assertions] == [("S1", "Strong", "2023-03-01"), ("S2", "Limited", "2024-05-20")]


def test_headline_is_the_lowest_graded_tier_and_conflict_holds():
    gene = resolve().genes[0]
    pair = gene.pairs[0]
    assert (pair.state, pair.headline, pair.levels, gene.gate_hint) == ("CONFLICT", "Limited", (True, True, True), "HOLD")


def test_unknown_gene_is_an_answer_and_never_holds():
    gene = resolve("GENE_C").genes[0]
    assert gene.s04_flag.state == "UNKNOWN" and gene.gate_hint == "PASS_WITH_NOTICE"
    assert "not a refutation" in gene.s04_flag.message


def test_unknown_mt_gene_message_says_coverage_is_unverified():
    gene = resolve("MT-SYN1").genes[0]
    assert gene.s04_flag.state == "UNKNOWN" and "UNVERIFIED" in gene.s04_flag.message


def test_ungraded_pair_has_no_headline():
    gene = resolve("GENE_D").genes[0]
    assert gene.pairs[0].state == "UNGRADED" and gene.pairs[0].headline is None


def test_conflict_levels_are_reported_per_gene_and_per_pair():
    x1, x2 = resolve("GENE_X1").genes[0], resolve("GENE_X2").genes[0]
    assert tuple(x1.gene_levels) == (True, False, False) and tuple(x2.gene_levels) == (True, True, False)
    assert all(tuple(p.levels) == (True, False, False) for p in x1.pairs)


def test_context_narrows_the_pairs():
    assert [p.disease_mondo for p in resolve(context=Context(disease="DIS_1", moi="AD")).genes[0].pairs] == ["DIS_1"]
    other = resolve(context=Context(disease="DIS_999")).genes[0]
    assert other.pairs == () and other.s04_flag.state == "UNKNOWN"


def test_excluding_a_submitter_changes_the_view_and_is_recorded():
    out = resolve(params=S4cParams(exclude_submitters=("S2",)))
    assert (out.genes[0].pairs[0].state, out.genes[0].pairs[0].headline) == ("OK", "Strong")
    assert out.resources["gencc"]["excluded_submitters"] == ["S2"]


def test_resources_name_the_pin_and_the_mode():
    resources = resolve().resources["gencc"]
    assert (resources["pin"], resources["mode"], resources["sha256"]) == ("synthetic_pin", "current", DIGEST_A)


def test_dosage_is_read_from_its_own_snapshot():
    snapshot = DosageSnapshot(
        pin="synthetic_dosage_pin", sha256=DIGEST_A, snapshot_date="2025-01-10", genes={"GENE_B": DosageEntry(hi="3", ts="0", date_last_evaluated="2024-02-02")}
    )
    store = ValidityStore(rows=tuple(sb3_rows()), pin=PinInfo(pin="p", last_modified="2025-01-15", sha256=DIGEST_A), dosage=snapshot)
    out = run_4c(S4cInput(genes=gene_refs(("GENE_B", "GENE_A"))), store)
    by_gene = {g.hgnc: g for g in out.genes}
    assert (by_gene["GENE_B"].dosage.hi, by_gene["GENE_B"].dosage.ts) == ("3", "0") and by_gene["GENE_A"].dosage is None


def test_graph_edges_and_s05_headlines():
    out = run_4c(S4cInput(genes=gene_refs()), make_store())
    assert {e["from"] for e in out.graph_edges} >= {"gene:GENE_A", "gene:GENE_B"}
    headlines = {(h["gene"], h["disease"]): h["headline"] for h in s05_headlines(out)}
    assert headlines[("GENE_A", "DIS_1")] == "Limited" and headlines[("GENE_D", "DIS_4")] is None


def test_notice_and_text_pass_the_scope_lint():
    out = run_4c(S4cInput(genes=gene_refs()), make_store())
    assert scope_findings(out.model_dump(mode="json")) == []
    assert out.notice.startswith("Research use only")


def test_output_is_deterministic_and_inputs_are_not_changed():
    store = make_store()
    first = run_4c(S4cInput(genes=gene_refs()), store)
    second = run_4c(S4cInput(genes=gene_refs()), store)
    assert first.output_digest == second.output_digest and first.model_dump() == second.model_dump()


def test_invalid_inputs_are_rejected():
    with pytest.raises(ValidationError):
        S4cInput(genes=gene_refs(), as_of="2023-13-45")
    with pytest.raises(ValidationError):
        S4cInput(genes=gene_refs(), surprise=1)
    with pytest.raises(ValidationError):
        GenCCRow(gene="G", disease="D", moi="AD", submitter="S", term="Strong", evaluated="not a date")


# ----------------------------------------------------------------------------- as-of views (A4)
def test_current_view_when_no_date_is_given():
    mode, rows, pin = select_view(make_store(), None)
    assert mode == "current" and len(rows) == 8 and pin.pin == "synthetic_pin"


def test_exact_view_needs_an_archive_on_or_before_the_date():
    store = make_store(archives=(make_archive("2023-06-01", sb3_rows()),))
    assert select_view(store, date(2023, 12, 31))[0] == "exact"
    assert select_view(store, date(2023, 1, 1))[0] == "refused"


def test_approximate_view_only_after_admission():
    assert select_view(make_store(admitted=False), date(2023, 12, 31))[0] == "refused"
    assert select_view(make_store(admitted=True), date(2023, 12, 31))[0] == "approximate"


def test_nothing_before_the_database_existed():
    store = make_store(archives=(make_archive("2020-06-01", sb3_rows()),), admitted=True)
    assert select_view(store, date(2020, 11, 30))[0] == "refused"


def test_a4_twenty_dates_zero_exact_without_pin_and_zero_unrefused_while_the_filter_is_not_admitted():
    store = make_store()
    for offset in range(20):
        day = date(2020, 6, 1) + timedelta(days=170 * offset)
        out = run_4c(S4cInput(genes=gene_refs(("GENE_A",)), as_of=day.isoformat()), store)
        assert out.resources["gencc"]["mode"] != "exact" if out.verdict != "abstained" else True
        assert out.verdict == "abstained" and out.abstentions[0].code == "ASOF_NO_SNAPSHOT"


def test_exact_and_approximate_views_report_their_quality():
    exact = resolve(as_of="2023-12-31", store=make_store(archives=(make_archive("2023-06-01", sb3_rows()),)))
    approx = resolve(as_of="2023-12-31", store=make_store(admitted=True))
    assert exact.genes[0].pairs[0].asof == "exact" and approx.genes[0].pairs[0].asof == "approximate"
    assert exact.genes[0].pairs[0].headline == "Strong"


def test_snapshot_age_notice_only_when_a_limit_is_set():
    store = make_store(archives=(make_archive("2023-06-01", sb3_rows()),))
    assert resolve(as_of="2023-12-31", store=store).notices == ()
    assert resolve(as_of="2023-12-31", store=store, params=S4cParams(snapshot_gap_days_limit=30)).notices[0].startswith("SNAPSHOT_OLD")
    assert resolve(as_of="2023-12-31", store=store, params=S4cParams(snapshot_gap_days_limit=300)).notices == ()


# ----------------------------------------------------------------------------- reconstruction test
def test_reconstruction_admits_two_perfect_archives():
    rows = sb3_rows()
    report = reconstruction_test(rows, [make_archive("2022-12-31", rows), make_archive("2023-12-31", rows)])
    assert report.admitted and report.threshold == THRESHOLD == 0.98
    assert all(r.recall == 1.0 and r.precision == 1.0 for r in report.results)


def test_reconstruction_needs_two_archives():
    rows = sb3_rows()
    report = reconstruction_test(rows, [make_archive("2023-12-31", rows)])
    assert not report.admitted and MIN_ARCHIVES == 2 and "fewer than 2" in report.reason
    assert not reconstruction_test(rows, []).admitted


def test_reconstruction_fails_when_an_archived_row_is_missing_from_the_current_file():
    rows = sb3_rows()
    extra = GenCCRow(gene="GENE_Z", disease="DIS_9", moi="AD", submitter="S9", term="Strong", evaluated="2022-01-01")
    lossy = ArchivedTable(
        pin_date="2023-12-31", pin=PinInfo(pin="a", last_modified="2023-12-31", sha256=DIGEST_B), rows=make_archive("2023-12-31", rows).rows + (extra,)
    )
    report = reconstruction_test(rows, [make_archive("2022-12-31", rows), lossy])
    assert not report.admitted and report.results[1].recall < 0.98 and "2023-12-31" in report.reason


def test_admission_changes_the_store_only_with_a_passing_report():
    rows = sb3_rows()
    store = make_store()
    passing = reconstruction_test(rows, [make_archive("2022-12-31", rows), make_archive("2023-12-31", rows)])
    assert admit_row_filter(store, passing).row_filter_admitted is True
    assert admit_row_filter(store, reconstruction_test(rows, [])) is store
    assert store.row_filter_admitted is False


def test_stable_key_ignores_the_term():
    a = GenCCRow(gene="G", disease="D", moi="AD", submitter="S", term="Strong", evaluated="2022-01-01")
    b = GenCCRow(gene="G", disease="D", moi="AD", submitter="S", term="Limited", evaluated="2023-01-01")
    assert stable_key(a) == stable_key(b)
