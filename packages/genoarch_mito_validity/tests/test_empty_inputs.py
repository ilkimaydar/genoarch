"""VER12-015: an empty GenCC table or an empty gene list is an abstention, never a run that calls every gene uncurated. SYNTHETIC data only.

The spec's UNKNOWN state (a gene with no row, PASS_WITH_NOTICE) belongs to a table that has rows; the tests below keep it as it was.
"""

from genoarch_mito_validity import GeneRef, S4cInput, run_4c

from ._helpers import gene_refs, make_archive, make_store, sb3_rows


def codes(out):
    return [a.code for a in out.abstentions]


def test_an_empty_table_abstains_and_resolves_with_a_table():
    out = run_4c(S4cInput(genes=gene_refs(("GENE_A", "GENE_C"))), make_store(rows=[]))
    assert out.verdict == "abstained" and out.genes == () and out.graph_edges == () and codes(out) == ["GENCC_TABLE_EMPTY"]
    assert [r.action for r in out.abstentions[0].resolves_with] == ["supply_gencc_table"] and "not a result" in out.abstentions[0].message
    assert out.resources["gencc"]["mode"] == "current" and out.notice.startswith("Research use only")


def test_an_empty_gene_list_abstains_and_resolves_with_genes():
    out = run_4c(S4cInput(genes=()), make_store())
    assert out.verdict == "abstained" and out.genes == () and codes(out) == ["GENES_MISSING"]
    assert [r.action for r in out.abstentions[0].resolves_with] == ["supply_genes"] and "not a result" in out.abstentions[0].message


def test_an_empty_gene_list_is_reported_before_an_empty_table():
    assert codes(run_4c(S4cInput(genes=()), make_store(rows=[]))) == ["GENES_MISSING"]


def test_a_table_with_rows_still_calls_a_gene_with_no_row_unknown():
    out = run_4c(S4cInput(genes=gene_refs(("GENE_C", "GENE_NO_ROW"))), make_store())
    by_gene = {g.hgnc: g for g in out.genes}
    assert out.verdict == "complete" and out.abstentions == ()
    assert by_gene["GENE_NO_ROW"].s04_flag.state == "UNKNOWN" and by_gene["GENE_NO_ROW"].gate_hint == "PASS_WITH_NOTICE"


def test_an_as_of_row_filter_that_leaves_no_row_is_not_an_empty_table():
    store = make_store(admitted=True)  # the table has rows, all evaluated after the as-of date below
    out = run_4c(S4cInput(genes=gene_refs(("GENE_A",)), as_of="2020-12-15"), store)
    assert out.verdict == "complete" and out.resources["gencc"]["mode"] == "approximate"
    assert out.genes[0].s04_flag.state == "UNKNOWN" and out.abstentions == ()


def test_an_archived_snapshot_without_a_row_abstains_like_an_empty_current_table():
    empty = make_archive("2021-01-01", [r for r in sb3_rows() if r.evaluated > "2021-01-01"])
    assert empty.rows == ()
    out = run_4c(S4cInput(genes=(GeneRef(hgnc="GENE_A"),), as_of="2021-06-01"), make_store(archives=(empty,)))
    assert out.resources["gencc"]["mode"] == "exact" and codes(out) == ["GENCC_TABLE_EMPTY"] and out.verdict == "abstained"
