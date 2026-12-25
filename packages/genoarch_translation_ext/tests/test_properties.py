"""Property tests (hypothesis): totality, round trips and determinism. The profile (derandomised, no deadline, no example database) is set in conftest.py."""

import datetime as dt
import importlib

import genoarch_translation_ext as T
from hypothesis import given
from hypothesis import strategies as st

from .helpers import dumps, example

X = importlib.import_module("genoarch_translation_ext.export")
SHARED = importlib.import_module("genoarch_translation_ext.shared")
TEXT = st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=60)  # no lone surrogates: those cannot be written as UTF-8 at all
APOSTROPHE_AND_FORMULA = st.text(alphabet="'=+-@ab 1", max_size=8)
HEADER = {"ruo_notice": T.RUO_NOTICE, "as_of": "2026-12-23", "dossier_sha256": "sha256:" + "0" * 64, "dictionary_version": T.DICT_VERSION, "level": 1}
COLUMNS = [{"name": f"c{i}", "dtype": "string"} for i in range(3)]


@given(st.one_of(TEXT, APOSTROPHE_AND_FORMULA))
def test_the_formula_guard_is_reversible_for_any_text(text):
    guarded, changed = X.guard_cell(text)
    assert X.unguard_cell(guarded) == text and changed in (0, 1) and (changed == 1) == (guarded != text)
    assert guarded[:1] not in X.FORMULA_START


@given(st.lists(st.tuples(TEXT, TEXT, st.one_of(TEXT, APOSTROPHE_AND_FORMULA)), max_size=6))
def test_a_tsv_written_by_the_exporter_reads_back_to_the_same_cells_whatever_they_hold(rows):
    data, guarded = X.write_tsv(COLUMNS, [{"c0": a, "c1": b, "c2": c} for a, b, c in rows], HEADER)
    names, back = T.read_tsv(data)
    assert names == ["c0", "c1", "c2"] and [(r["c0"], r["c1"], r["c2"]) for r in back] == rows
    assert guarded == sum(X.guard_cell(cell)[1] for row in rows for cell in row) and data.decode("utf-8").startswith("# udp_header_lines: 7\n")


@given(TEXT)
def test_the_text_helpers_are_total_idempotent_and_stable(text):
    once = SHARED.norm_text(text)
    assert SHARED.norm_text(once) == once
    assert SHARED.prose_findings(text) == SHARED.prose_findings(text) and isinstance(SHARED.mentions_variant(text), bool)


@given(st.lists(st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789:_.", max_size=12), min_size=5, max_size=5))
def test_item_keys_are_stable_prefixed_and_change_with_any_component(parts):
    key = SHARED.item_key(*parts)
    assert key == SHARED.item_key(*parts) and key.startswith("sha256:") and len(key) == 71
    for i in range(5):
        changed = list(parts)
        changed[i] += "x"
        assert SHARED.item_key(*changed) != key


@given(st.one_of(st.none(), TEXT))
def test_classify_reason_is_total_and_stays_inside_the_closed_classes(reason):
    classes, rules, by = T.classify_reason(reason)
    assert set(classes) <= set(T.vocab.STOP_CLASSES) and classes == sorted(classes) and len(rules) == len(set(rules))
    if not reason:
        assert classes == ["unknown"] and by == "none"


@given(st.dictionaries(st.text(alphabet="abcdefghijklmnopqrstuvwxyz_", min_size=1, max_size=14), TEXT, max_size=4))
def test_the_outbound_guard_is_total_and_refuses_every_key_outside_its_closed_list(payload):
    findings = T.outbound_guard(payload)
    outside = {
        k
        for k in payload
        if k not in {"gene_symbol", "disease_id", "disease_term", "drug_id", "nct_id", "opportunity_number", "keyword", "status_filter", "page_token"}
    }
    assert {key for key, _ in findings} >= outside


@given(st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=300))
def test_the_extract_intake_is_total_deterministic_and_never_keeps_rows_after_a_refusal(text):
    ex = example()
    first = T.intake_extract(text, ex.schema, pin_id=131, run_date=dt.date(2026, 12, 23), case=ex.case)
    assert first == T.intake_extract(text, ex.schema, pin_id=131, run_date=dt.date(2026, 12, 23), case=ex.case)
    assert first["status"] in ("SUCCEEDED", "ABSTAINED") and (first["status"] == "SUCCEEDED") == (first["refusal"] is None)
    if first["status"] == "ABSTAINED":
        assert first["rows"] == []


@given(st.lists(st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=8, max_size=12), min_size=1, max_size=4))
def test_a_refusal_never_repeats_a_cell_value_from_the_file(values):
    values = ["zq" + v for v in values]
    lines = ["# registry_name: SYNTHETIC REGISTRY X", "# extract_date: 2026-12-01", "# schema_version: rdcdm-subset-SYNTHETIC-0", "element,category,n"]
    lines += [f"element_a,{v},1" for v in values]  # every count is below the minimum (and some values look like identifiers), so the file is refused
    ex = example()
    block = T.intake_extract("\n".join(lines) + "\n", ex.schema, pin_id=131, run_date=dt.date(2026, 12, 23), case=ex.case)
    assert block["status"] == "ABSTAINED" and block["refusal"]["reasons"] != [] and set(block["refusal"]["reasons"]) <= {"ROW_LEVEL", "SMALL_CELL"}
    text = dumps(block)
    assert not any(v in text for v in values)


@given(st.integers(min_value=-(10**9), max_value=10**9))
def test_whole_numbers_are_formatted_as_they_are(value):
    assert T.format_number(value) == str(value)
