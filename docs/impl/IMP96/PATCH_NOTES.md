# IMP96 proposed diffs (to other packages and shared files; nothing here is applied)

Research use only. Every diff below touches a package or file that IMP96 may not edit. An integration agent applies it, or the owner decides. Each diff was produced against the
base branch of this wave and applies with `git apply`.

## 1. VER19-008, the part in packages/genoarch_interop_ext (IMP57)

The source of `genoarch_interop_ext` imports `genoarch_schema`, `genoarch_interop`, `genoarch_prov`, `genoarch_resources` and `genoarch_routing`, and `pyproject.toml` declares
`pydantic` only. IMP96 declared the siblings for `genoarch_phenotyping_ext` and `genoarch_privacy_ext` and added `requires-python` to `genoarch_governance_ext`; this is the same change
for the fourth package of the finding, which lies outside the paths of this wave.

```diff
--- a/packages/genoarch_interop_ext/pyproject.toml
+++ b/packages/genoarch_interop_ext/pyproject.toml
@@ -7,8 +7,15 @@
 version = "0.1.0"
 description = "Genoarch interoperability leftovers (SF4 R2 slice): CaseSpec upgrade, crosswalk, RO-Crate, MME and tabular serialisers, notebook export, webhooks, OpenAPI document and diff gate (research use only)"
 requires-python = ">=3.10"
-# sibling packages in this repository (genoarch-schema, genoarch-interop, genoarch-prov, genoarch-resources, genoarch-routing) are found through conftest.py in the tests
-dependencies = ["pydantic>=2.5"]
+# sibling packages of this repository (packages/), found through conftest.py in the tests; the source imports each of them (VER19-008)
+dependencies = [
+    "pydantic>=2.5",
+    "genoarch-schema>=0.1.0",
+    "genoarch-interop>=0.1.0",
+    "genoarch-prov>=0.1.0",
+    "genoarch-resources>=0.1.0",
+    "genoarch-routing>=0.1.0",
+]
 
 [project.optional-dependencies]
 # tests and tooling only
```

A matching test is the file `tests/test_pyproject_deps.py` of `genoarch_privacy_ext` with `OWN = "genoarch_interop_ext"` and the expected set
`{"genoarch_interop", "genoarch_prov", "genoarch_resources", "genoarch_routing", "genoarch_schema"}`; it fails on the present pyproject and passes after the diff.

## 2. F3-08, the S08 side of the generaliser interface (packages/genoarch_routing)

What exists: the scorer (`genoarch_privacy.scoring.score_view`), the class contradiction check (`PRIV_CLASS_CONTRADICTION` in `genoarch_privacy.assess`), the abstention texts and
their `resolves_with` lists (`genoarch_privacy.messages`) and the interface itself, `genoarch_privacy_ext.propose_generalisation` (IMP56, ladder g0 to g4). What is left lies in S08:
`packages/genoarch_routing/genoarch_routing` imports neither `genoarch_privacy` nor `genoarch_privacy_ext` (checked by search in this session), so the export diff does not say which
ladder level clears the person's limit. IMP56 wrote a sketch (its note, section 2); this is the diff.

The diff adds one optional argument, `advice`, to `run_export`. It is called once, with a copy of the payload that would leave, after the S08 knobs have been applied and before the
gate; what it returns is stored in the "what leaves" diff under `ladder`. It changes neither the payload, the files, the sealed output nor the gate, an error it raises is not caught,
and without it every output is as before. `genoarch_routing` gets no new dependency: the caller composes the two packages.

```diff
diff --git a/packages/genoarch_routing/README.md b/packages/genoarch_routing/README.md
index 2d44876..3e22f73 100644
--- a/packages/genoarch_routing/README.md
+++ b/packages/genoarch_routing/README.md
@@ -104,7 +104,7 @@ copied SB7 fixtures in `tests/fixtures/sb7`.
 | Name | Kind | Purpose |
 |---|---|---|
 | `route_case(RoutingState)` | function | Routing plan, sealed with `output_hash` |
-| `run_export(S08Input, on=, hpo_version=, created=, contact=, submitter=)` | function | Files plus the S08 envelope, or DENIED |
+| `run_export(S08Input, on=, hpo_version=, created=, contact=, submitter=, advice=None)` | function | Files plus the S08 envelope, or DENIED; an optional `advice` callable gets a copy of the payload and its answer is shown in the diff under `ladder` (SF3 F3-08) |
 | `build_payload`, `export_gate`, `what_leaves`, `generalise_terms` | functions | Payload, gate, what-leaves diff, HPO generalisation by an injected parent map |
 | `build_mme_patient`, `build_genematcher_submission` | functions | The two matchmaking bodies (contact typed by a person) |
 | `attestation_is_live`, `gov_export_decision`, `gate_allows` | functions | Attestation liveness; the `genoarch_gov` export decision |
diff --git a/packages/genoarch_routing/genoarch_routing/exports.py b/packages/genoarch_routing/genoarch_routing/exports.py
index 5fa7411..c549198 100644
--- a/packages/genoarch_routing/genoarch_routing/exports.py
+++ b/packages/genoarch_routing/genoarch_routing/exports.py
@@ -15,10 +15,11 @@ What is built from the specification text and what is not checked (UNVERIFIED):
 
 from __future__ import annotations
 
+import copy
 import hashlib
 import re
 from datetime import date
-from typing import Any, Dict, List, Mapping, Optional, Sequence
+from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence
 
 from genoarch_interop import ExportRefused, export_id, export_level1
 from genoarch_schema import CaseSpec, identifier_shape, sha256_hex
@@ -218,9 +219,13 @@ def run_export(
     parents: Optional[Mapping[str, Sequence[str]]] = None,
     pins: Sequence[Mapping[str, Any]] = (),
     cascade_status: str = "ABSTAINED",
+    advice: Optional[Callable[[Mapping[str, Any]], Mapping[str, Any]]] = None,
 ) -> Dict[str, Any]:
     """Build every file the share settings ask for, or a DENIED output with the exact S08 message. Returns the sealed output and the artefacts.
 
+    `advice` is optional (SF3 task F3-08). When given it is called once with a copy of the payload that would leave, and what it returns is shown in the
+    "what leaves" diff under `ladder`; it changes neither the payload nor the gate, and an error it raises is not caught.
+
     The result is `{"output": <S08 envelope with exports and output_hash>, "artefacts": {target: artefact}, "diff": <what leaves>}`; `artefacts` is empty
     for a denial. Nothing is sent: the files are for a person to review and submit in the node's own page.
     """
@@ -230,6 +235,8 @@ def run_export(
     payload = build_payload(inp, parents=parents)
     denial = export_gate(inp, payload, on=on)
     diff = what_leaves(inp, payload)
+    if advice is not None:
+        diff["ladder"] = dict(advice(copy.deepcopy(payload)))
     if denial is not None:
         out = seal(envelope("DENIED", cascade_status=cascade_status, abstention=denial, exports={}, pins=pins, knowledge_asof=_asof(inp)))
         return {"output": out, "artefacts": {}, "diff": diff}
diff --git a/packages/genoarch_routing/tests/test_export_advice.py b/packages/genoarch_routing/tests/test_export_advice.py
new file mode 100644
index 0000000..e59ddc2
--- /dev/null
+++ b/packages/genoarch_routing/tests/test_export_advice.py
@@ -0,0 +1,87 @@
+"""The optional `advice` hook of `run_export` (SF3 task F3-08, the S08 side of the generaliser interface).
+
+The hook is called once with a copy of the payload that would leave; what it returns is shown in the "what leaves" diff under `ladder`. It changes neither
+the payload nor the gate, and without it every output is as before.
+"""
+
+from __future__ import annotations
+
+import copy
+from datetime import date
+
+import pytest
+from genoarch_routing import S08Input, run_export
+
+from ._helpers import S08, load_clean
+
+DAY = date(2026, 12, 25)
+CONTACT = {"name": "CONTACT_NAME_TYPED_AT_EXPORT", "href": "CONTACT_HREF_TYPED_AT_EXPORT"}
+SUBMITTER = {"submitterEmail": "TYPED_AT_EXPORT", "submitterFirstName": "TYPED", "submitterLastName": "AT_EXPORT", "submitterInstitution": "TYPED_INSTITUTION"}
+ADVICE = {"status": "proposed", "level": "g3", "k_before": 1, "k_after": 7, "need": 20}
+
+
+def export(raw, **kwargs):
+    args = dict(on=DAY, hpo_version="2026-09-01", created="2026-12-25T00:00:00Z", contact=CONTACT, submitter=SUBMITTER)
+    args.update(kwargs)
+    return run_export(S08Input.model_validate(raw), **args)
+
+
+def example():
+    return load_clean(S08, "example_r0.input.json")
+
+
+def test_without_advice_the_diff_has_no_ladder_entry():
+    assert "ladder" not in export(example())["diff"]
+
+
+def test_the_advice_is_called_once_with_the_payload_and_shown_in_the_diff():
+    seen = []
+
+    def advice(payload):
+        seen.append(copy.deepcopy(payload))
+        return ADVICE
+
+    result = export(example(), advice=advice)
+    assert len(seen) == 1 and seen[0]["hpo_terms"] == result["diff"]["leaves"]["hpo_terms"] and seen[0]["genes"] == result["diff"]["leaves"]["genes"]
+    assert result["diff"]["ladder"] == ADVICE and result["diff"]["ladder"] is not ADVICE
+
+
+def test_the_advice_changes_neither_the_files_nor_the_sealed_output():
+    plain = export(example())
+    advised = export(example(), advice=lambda payload: ADVICE)
+    assert advised["output"] == plain["output"] and advised["artefacts"] == plain["artefacts"]
+    assert {k: v for k, v in advised["diff"].items() if k != "ladder"} == plain["diff"]
+
+
+def test_a_callable_that_edits_its_copy_cannot_change_what_is_exported():
+    def advice(payload):
+        payload["hpo_terms"].append("HP:0000000")
+        payload["genes"].clear()
+        return ADVICE
+
+    plain = export(example())
+    advised = export(example(), advice=advice)
+    assert advised["artefacts"] == plain["artefacts"] and advised["diff"]["leaves"] == plain["diff"]["leaves"]
+
+
+def test_the_advice_is_shown_beside_a_denial_and_does_not_lift_it():
+    raw = example()
+    raw["hpo_present"], raw["candidates"] = [], []
+    result = export(raw, advice=lambda payload: ADVICE)
+    assert result["output"]["status"] == "DENIED" and result["artefacts"] == {} and result["diff"]["ladder"] == ADVICE
+
+
+def test_a_share_mode_of_none_never_calls_the_advice():
+    raw = example()
+    raw["share"] = {"mode": "none"}
+    calls = []
+    result = export(raw, advice=lambda payload: calls.append(payload) or ADVICE)
+    assert result["output"]["status"] == "SKIPPED" and result["diff"] is None and calls == []
+
+
+def test_an_error_raised_by_the_advice_is_not_caught():
+    def advice(payload):
+        raise RuntimeError("advice failed")
+
+    with pytest.raises(RuntimeError):
+        export(example(), advice=advice)
```

A caller (an entry layer, or `genoarch_routing_ext`, which already imports `genoarch_privacy`) composes it like this. `tau` and `corpus` are required arguments here, never defaulted:

```python
from functools import partial
from genoarch_privacy.fields import FieldView
from genoarch_privacy_ext import propose_generalisation

def f3_advice(payload, *, corpus, tau, max_level="g3"):
    view = FieldView(terms=tuple(payload["hpo_terms"]), genes=tuple(payload["genes"]))
    return propose_generalisation(corpus, view, tau, max_level=max_level).to_dict()

result = run_export(inp, on=day, hpo_version=v, created=t, advice=partial(f3_advice, corpus=corpus, tau=tau))
```

Checked in a scratch copy of the branch tip (Python 3.12, offline): the seven new tests, six fail on the present `exports.py` (the seventh, "no `ladder` key without advice", passes) and all
pass with the diff; the whole `genoarch_routing` suite passes (323 tests) and ruff 0.17.8 and 0.4.0 are clean on the two Python files. The composed call above, on the SYNTHETIC fixture corpus
(`genoarch_privacy.load_fixture_corpus`) and the S08 example input, returned `proposed`, level g1 (drop the gene), k_hat 0 before and 412 after, for tau 0.02, 0.05 and 0.10 (needing 50,
20 and 10), and left the sealed output and the files equal to those of the call without advice. Those numbers describe a toy corpus; they say nothing about real cases.

Not decided here (each is an owner or S08 maintainer choice; UNVERIFIED which way it goes):

* Where `tau` comes from. D-SF3-2 (a `reid_tau` field on the governance record, default 0.05) is not answered, and the two governance projections differ (IMP56 note, section 5).
* Whether `none_clears` should DENY the export, and whether `proposed` should wait for the person to accept the diff. SF3 reads "generalise: pass if the user accepts the diff" and says
  `PRIV_RISK_ABOVE_TAU` fires when k_hat is under ceil(1/tau) at the highest allowed level (default g3, a pick). The hook shows the advice and gates nothing.
* The S08 `generalise_hpo_depth` knob (steps up a parent map) and the ladder levels (g2 information-content cap, g3 organ systems) are different scales. The advice is computed on what
  would leave after the knob, so both can apply; whether a ladder level should replace the knob is open.
* The g2 cap, 4.0 bits (`IC_CAP_BITS`), is an UNVERIFIED pick (register row OWN05-031).
* `to_dict()` carries terms and genes in `ops`: that is for the person's screen and tests, not for a log.

## 3. F3-12, the AT-5 canary check against the real cache writer (packages/genoarch_refdata_runtime_ext)

What exists: `genoarch_privacy_ext.canary` plants 1,000 canaries and scans six sinks, but it fills them from its own model of the writers that SF3 section 12 names (`case_record`,
`audit_entry`, `api_cache`, `prov_event`). Of these only two have code: `genoarch_prov.ProvenanceLog` (already used for real in that audit) and the SF6 response cache,
`genoarch_refdata_runtime_ext.SingleFlightCache`. The other two names appear only in lists, change requests and docstrings (for example `genoarch_governance_ext.a10_changes`, `.purge`, `.classes`),
so there is nothing to diff for them until A10 exists. Then the audit changes by passing the writers' own dumps to `scan_sinks` (its docstring says so).

The diff adds one test file to the package that owns the cache. It plants 1,000 canaries as parameter values under licence classes A, C and D and scans `table_rows()` and
`export_persistent()` (raw text in any letter case, and the hexadecimal encoding): 0 found. It checks that a refused parameter's message does not repeat the canary, and a stand-in
table that keeps the parameters shows the scanner can fail. The scanner is written apart from the one in `genoarch_privacy_ext`, so the package needs no new sibling in its `conftest.py`.
It passes on the present source (it pins behaviour; no source line changes).

```diff
diff --git a/packages/genoarch_refdata_runtime_ext/tests/test_canary_cache_rows.py b/packages/genoarch_refdata_runtime_ext/tests/test_canary_cache_rows.py
new file mode 100644
index 0000000..c17df8f
--- /dev/null
+++ b/packages/genoarch_refdata_runtime_ext/tests/test_canary_cache_rows.py
@@ -0,0 +1,76 @@
+"""AT-5 canary check against the real response cache (SF3 task F3-12): a canary placed in a cache parameter reaches neither the table rows nor the export list.
+
+`genoarch_privacy_ext.canary` fills its `caches` sink from a model of A10's `api_cache`, because no A10 writer existed. This cache is a real writer of a table
+(`table_rows`) and of an export list (`export_persistent`), so the same check can read it directly. The scanner here is written apart from that module (it
+looks for a canary in any letter case and for its hexadecimal encoding), and a stand-in table that keeps the parameters shows that it can fail.
+"""
+
+from __future__ import annotations
+
+import json
+import random
+import re
+
+import pytest
+from genoarch_dag import FakeClock
+from genoarch_refdata_runtime_ext import KeyRuleViolation, SingleFlightCache
+
+COUNT = 1000
+_RAW = re.compile(r"zqc[0-9a-z]{10}", re.IGNORECASE)
+_HEX = re.compile(r"7a7163(?:[0-9a-f]{2}){10}", re.IGNORECASE)
+_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"
+
+
+def canaries(n: int) -> list[str]:
+    rng = random.Random(20261225)
+    seen: list[str] = []
+    while len(seen) < n:
+        token = "zqc" + "".join(rng.choice(_ALPHABET) for _ in range(10))
+        if token not in seen:
+            seen.append(token)
+    return seen
+
+
+def found(text: str, planted: list[str]) -> set[str]:
+    index = {c.lower() for c in planted}
+    hits = {m.group(0).lower() for m in _RAW.finditer(text)} & index
+    for match in _HEX.finditer(text):
+        hits |= {bytes.fromhex(match.group(0)).decode("ascii").lower()} & index
+    return hits
+
+
+def fill(licence_class: str, planted: list[str]) -> SingleFlightCache:
+    cache = SingleFlightCache(FakeClock())
+    for token in planted:
+        cache.get_or_fetch("ensembl.rest.lookup", "r1", {"gene": token}, licence_class, lambda: {"v": 1})
+    return cache
+
+
+by_licence_class = pytest.mark.parametrize(("licence_class", "rows"), [("A", COUNT), ("C", COUNT), ("D", 0)])
+
+
+@by_licence_class
+def test_a_canary_in_a_parameter_never_reaches_the_table_rows_or_the_export_list(licence_class, rows):
+    planted = canaries(COUNT)
+    cache = fill(licence_class, planted)
+    assert cache.upstream_calls == COUNT and len(cache.table_rows()) == rows
+    text = json.dumps(cache.table_rows(), sort_keys=True) + "\n" + "\n".join(cache.export_persistent())
+    assert found(text, planted) == set()
+
+
+def test_a_refused_parameter_does_not_repeat_the_canary_in_its_message():
+    cache = SingleFlightCache(FakeClock())
+    for token in canaries(20):
+        with pytest.raises(KeyRuleViolation) as raised:
+            cache.get_or_fetch("ensembl.rest.lookup", "r1", {"case_text": token}, "A", lambda: {"v": 1})
+        assert token not in str(raised.value).lower() and token not in repr(raised.value).lower()
+    assert cache.upstream_calls == 0 and cache.table_rows() == []
+
+
+def test_the_scanner_finds_a_leak_in_any_letter_case_and_in_hexadecimal():
+    planted = canaries(10)
+    leaky = json.dumps([{"entry_id": "e", "params": {"gene": token}} for token in planted])
+    assert found(leaky, planted) == set(planted)
+    assert found(json.dumps(planted).upper(), planted) == set(planted)
+    assert found(" ".join(token.encode("ascii").hex() for token in planted), planted) == set(planted)
+    assert found(json.dumps(["zqc0000000000"]), planted) == set()
```

Checked in the same scratch copy: the five tests pass, the whole package suite passes (340 tests), ruff 0.17.8 and 0.4.0 are clean on the file, and a mutant that makes `entry_id` carry
the parameters turns the class A and class C cases red (the class D case has no rows to leak into).

One observation, not a finding: `entry_id` is a plain SHA-256 of the resource, the version and the parameters. The cache holds reference parameters (gene symbols, release names), and its key
rules refuse variants and case fields, but IMP56's note for A10, F2 and F6 (item 1) says a plain hash of case-derived values can be matched against a dictionary. Whether a gene symbol
queried for a case counts as case-derived is a question for the F6 and A10 owners (UNVERIFIED); nothing here changes it.

## 4. VER19-005, the pin of the g2 information-content cap (held back: register row OWN05-031)

The pool lists VER19-005 as open to fix: `IC_CAP_BITS = 4.0` in `genoarch_privacy_ext.ladder` is pinned by no test, so a change of the value or of the inclusive comparison leaves the suite
green. Register row OWN05-031 names this finding in its default column and puts the cap (an UNVERIFIED pick of IMP56) on the owner's list, with the option to replace it by an owner value.
Under the brief's rule for register rows the finding is therefore the owner's, and this wave did not add the pin to the package. The pin was written and checked before that reading was
applied; it is kept here as a new file for `packages/genoarch_privacy_ext/tests/`, to apply once the owner has answered.

What was observed while it was a commit of this branch (since taken out): with `IC_CAP_BITS = 3.0` the old privacy suite stayed green (148 passed, 1 skipped) and four of the five new
tests failed; with `<` in place of `<=` in the comparison against the cap two failed; with the source restored all five passed.

If the owner keeps 4.0 the file applies as it is. If the owner picks another value, the tests that name the default (the first, the third and the fifth) change with it; the second and
the fourth pass the cap explicitly and stay valid for any default.

```diff
diff --git a/packages/genoarch_privacy_ext/tests/test_g2_cap_pin.py b/packages/genoarch_privacy_ext/tests/test_g2_cap_pin.py
new file mode 100644
index 0000000..9a9f281
--- /dev/null
+++ b/packages/genoarch_privacy_ext/tests/test_g2_cap_pin.py
@@ -0,0 +1,65 @@
+"""VER19-005: the information-content cap of ladder level g2 is pinned by value and by boundary.
+
+`IC_CAP_BITS = 4.0` is an UNVERIFIED pick (SF3 section 5 names g2 and gives no number). It decides what g2 releases, so the pick is pinned here: a change of the
+constant, or of the inclusive comparison against it, must turn a test red. The pick itself is not changed and keeps its UNVERIFIED label (README).
+"""
+
+import math
+
+from genoarch_privacy.fields import FieldView
+from genoarch_privacy_ext.ladder import IC_CAP_BITS, information_content, ladder_views, propose_generalisation
+
+from ._helpers import toy_corpus
+
+L1, L2, L5 = "HP:1000001", "HP:1000002", "HP:1000005"
+ROOT = "HP:0000001"
+TAU = 0.05  # need = 20 records
+
+
+def corpus_ic():
+    """64 records: L1 in 6 (3.415 bits), L2 in 4 (exactly 4.0 bits), L5 in 54 (0.248 bits); every record holds the root (0 bits)."""
+    return toy_corpus([({L1}, set(), None)] * 6 + [({L2}, set(), None)] * 4 + [({L5}, set(), None)] * 54)
+
+
+def g2_terms(terms, **kwargs):
+    views = ladder_views(corpus_ic(), FieldView(terms=terms), TAU, **kwargs)
+    assert views[2].level == "g2"
+    return views[2].terms
+
+
+def test_the_constant_is_four_bits_and_the_test_corpus_has_the_information_contents_it_needs():
+    assert IC_CAP_BITS == 4.0
+    ic = information_content(corpus_ic())
+    assert 3.0 < ic[L1] < 4.0 and math.isclose(ic[L1], math.log2(64 / 6), abs_tol=1e-5)
+    assert ic[L2] == 4.0 and ic[ROOT] == 0.0 and ic[L5] < 1.0
+
+
+def test_a_term_between_three_and_four_bits_is_replaced_at_cap_three_and_kept_at_four_and_five():
+    assert g2_terms((L1,), ic_cap_bits=3.0) == (ROOT,)
+    assert g2_terms((L1,), ic_cap_bits=4.0) == (L1,)
+    assert g2_terms((L1,), ic_cap_bits=5.0) == (L1,)
+
+
+def test_the_default_cap_is_the_four_bit_cap_and_not_a_tighter_or_looser_one():
+    assert g2_terms((L1,)) == g2_terms((L1,), ic_cap_bits=4.0) == (L1,)
+    assert g2_terms((L1, L2)) == (L1, L2)  # both within four bits
+    assert g2_terms((L1, L2), ic_cap_bits=3.5) == (ROOT, L1)  # only the term above 3.5 bits is replaced
+    assert g2_terms((L1, L2), ic_cap_bits=3.0) == (ROOT,)
+
+
+def test_a_term_exactly_at_the_cap_is_kept_and_one_just_above_it_is_replaced():
+    assert information_content(corpus_ic())[L2] == 4.0
+    assert g2_terms((L2,)) == (L2,)
+    assert g2_terms((L2,), ic_cap_bits=3.999) == (ROOT,)
+    assert g2_terms((L2,), ic_cap_bits=4.0) == (L2,)
+
+
+def test_the_proposal_reaches_g3_at_the_default_cap_and_g2_at_three_bits():
+    default = propose_generalisation(corpus_ic(), FieldView(terms=(L1,)), TAU)
+    assert (default.status, default.level, default.k_before, default.k_after) == ("proposed", "g3", 6, 64)
+    assert dict(default.levels)["g2"] == 6  # at the default cap g2 still holds the term, so it does not clear the limit of 20
+    tight = propose_generalisation(corpus_ic(), FieldView(terms=(L1,)), TAU, ic_cap_bits=3.0)
+    assert (tight.status, tight.level, tight.k_after) == ("proposed", "g2", 64)
+    assert [(o.kind, o.source, o.targets) for o in tight.ops] == [("replace_term", L1, (ROOT,))]
+    loose = propose_generalisation(corpus_ic(), FieldView(terms=(L1,)), TAU, ic_cap_bits=5.0)
+    assert (loose.level, dict(loose.levels)["g2"]) == ("g3", 6)
```
