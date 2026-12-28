"""Property tests (hypothesis): round trips, invariances and the gate on generated changes. Skipped at collection time when hypothesis is not installed."""

import copy
import json
import string
from datetime import date

from genoarch_interop_ext import IdempotencyStore, build_document, build_notebook, check_notebook, diff_documents, upgrade_v1
from genoarch_interop_ext.api_diff import _schema_side
from genoarch_interop_ext.tabular import cell
from genoarch_interop_ext.webhooks import signature_headers, verify
from hypothesis import given
from hypothesis import strategies as st

from .helpers import load_example

SECRET = bytes(range(32))
ID_ALPHABET = string.ascii_letters + string.digits + "_-"
ID_TEXT = st.text(alphabet=ID_ALPHABET, min_size=1, max_size=40)
DOC = build_document()
SIDES = _schema_side(DOC)
REACHABLE = sorted((name, prop) for name, schema in DOC["components"]["schemas"].items() if SIDES.get(name) for prop in schema.get("properties", {}))
TODAY = date(2026, 12, 25)


@given(msg_id=ID_TEXT, stamp=st.integers(min_value=0, max_value=2**32), body=st.binary(max_size=300))
def test_a_signed_message_always_verifies_and_a_changed_body_never_does(msg_id, stamp, body):
    headers = signature_headers(SECRET, msg_id, stamp, body)
    assert verify(SECRET, headers, body, now=stamp).ok
    assert verify(SECRET, headers, body + b"x", now=stamp).code == "E_SIGNATURE"


@given(st.sampled_from(REACHABLE))
def test_removing_any_reachable_property_is_a_breaking_change(target):
    name, prop = target
    changed = copy.deepcopy(DOC)
    del changed["components"]["schemas"][name]["properties"][prop]
    report = diff_documents(DOC, changed, today=TODAY)
    assert not report.ok and "S06_PROPERTY_REMOVED" in {f.rule for f in report.findings}


def test_the_generated_cases_cover_the_document():
    assert len(REACHABLE) >= 20


@given(st.booleans())
def test_key_order_never_changes_the_diff(reverse):
    text = json.dumps(DOC, sort_keys=True)
    other = json.loads(text) if not reverse else json.loads(json.dumps(DOC, sort_keys=False))
    assert diff_documents(DOC, other, today=TODAY).findings == ()


@given(
    key=ID_TEXT,
    first=st.dictionaries(st.sampled_from(list("abcde")), st.integers(), max_size=5),
    second=st.dictionaries(st.sampled_from(list("abcde")), st.integers(), max_size=5),
)
def test_the_same_key_replays_the_same_payload_and_refuses_a_changed_one(key, first, second):
    store = IdempotencyStore()
    assert store.begin(key, first, now=0).kind == "proceed"
    store.finish(key, {"done": True})
    shuffled = dict(reversed(list(first.items())))
    assert store.begin(key, shuffled, now=1).kind == "replay"
    again = store.begin(key, second, now=2)
    assert again.kind == ("replay" if second == first else "changed")


@given(phenotypes=st.permutations(["HP:0001250", "HP:0001263", "HP:0001252", "HP:0000252"]), variants=st.permutations(["chr7:g.100000100C>T", "M:g.100A>G"]))
def test_the_upgraded_case_hash_ignores_the_order_of_v1_lists(phenotypes, variants):
    base = load_example("v1_casespec.input.synthetic.json")["v1_spec"]
    spec = {**base, "present_phenotypes": list(phenotypes[:3]), "absent_phenotypes": list(phenotypes[3:]), "variants": list(variants)}
    reference = {**base, "present_phenotypes": sorted(phenotypes[:3]), "absent_phenotypes": sorted(phenotypes[3:]), "variants": sorted(variants)}
    result, expected = (upgrade_v1(s, case_id="case_synth00001", created_year=2026) for s in (spec, reference))
    assert result.abstention is None and result.case.spec_hash() == expected.case.spec_hash()


@given(st.text(max_size=60))
def test_a_table_cell_never_holds_a_tab_a_line_break_or_a_formula_start(text):
    out = cell(text)
    assert "\t" not in out and "\n" not in out and "\r" not in out
    assert not out.startswith(("=", "+", "-", "@"))


@given(run_id=st.text(alphabet=string.ascii_letters + string.digits + "_.:-", min_size=1, max_size=64))
def test_a_notebook_for_any_valid_run_id_passes_its_own_checker(run_id):
    export = build_notebook(run_id, {})
    assert check_notebook(export.artefact) == [] and export.artefact["metadata"]["udp"]["includes_genotypes"] is False
