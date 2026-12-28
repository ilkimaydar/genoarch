# IMP83 patch notes: proposals for other packages and for decisions

Research use only. Every example here is synthetic. When this file was written nothing in it was applied: the first three sections are diffs for files outside the four packages of this
wave (genoarch_variants, genoarch_variants_ext, genoarch_annotate, genoarch_annotate_ext), the rest name decisions that the closure table of IMP83 leaves open. INT12A applied the
first three sections afterwards (rows U564, U565 and U566 of INT12A_applied.tsv; commits c4bd16c01ec7, 8f11265d9a8c and 606caca43c1b); sections 4 and 5 were not re-checked at this tip (UNVERIFIED).
Paths are relative to the repository root.

## 1. SB2-12: the disease-to-genes view on the same pinned 4c file (proposal, other package; applied by INT12A, row U564, commit c4bd16c01ec7)

SB2 conflict SB2-C6 says 4c gives gene to pairs and no disease-to-genes view, 3c should call 4c, and there must be no second GenCC reader. Today 3c reads a 4c record shim
(`genoarch_annotate.panels3c.panel_from_four_c`, a loop over `genes[].pairs` filtered by disease). The output shape `S4cOutput` lives, as a shim, in the target package
(which package will own the real 4c resolver is UNVERIFIED). The view belongs next to that shape:

```diff
--- a/packages/genoarch_target/genoarch_target/models.py
+++ b/packages/genoarch_target/genoarch_target/models.py
@@ class S4cOutput(_Open):
     resources: S4cResources = Field(default_factory=S4cResources)
     open_targets_rows: dict[str, S4cOpenTargetsRow] = Field(default_factory=dict)  # keyed "<gene>|<disease>"
     genes: list[S4cGene] = Field(default_factory=list)
+
+    def genes_for_disease(self, disease_mondo: str) -> list[tuple[S4cGene, S4cPair]]:
+        """SB2-12: the disease-to-genes view of the same pinned 4c output (no second reader of the GenCC file), sorted by gene symbol."""
+        return sorted(
+            ((gene, pair) for gene in self.genes for pair in gene.pairs if pair.disease_mondo == disease_mondo),
+            key=lambda item: item[0].hgnc,
+        )
```

Test to add beside it: for the synthetic 4c output of the target package, the view returns the same (gene, pair) set that the loop in `panel_from_four_c` walks, and an unknown
disease gives an empty list. After that, `panel_from_four_c` can take the pairs from the view instead of its own loop (a change inside genoarch_annotate, to be made when the
4c package exists; it needs no new test beyond the existing 3c panel tests and the equality test above).

## 2. VER11-014: the third socket test, in genoarch_svcnv (proposal, other package; applied by INT12A, row U565, commit 8f11265d9a8c)

Two of the three tests named by the finding were fixed in IMP83 (variants and annotate). The third is `test_the_test_run_itself_refuses_sockets` in the svcnv package: it
asserts `Exception`, which a timeout also satisfies. The same change as in the two fixed packages:

```diff
--- a/packages/genoarch_svcnv/conftest.py
+++ b/packages/genoarch_svcnv/conftest.py
@@
+class NetworkRefused(OSError):
+    """The guard's own exception. Tests that prove the guard works assert this class, not a bare OSError or Exception."""
+
+
 def network_allowed() -> bool:
@@ def _refuse_network(monkeypatch):
     def refuse(*args, **kwargs):
-        raise OSError("the genoarch_svcnv tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")
+        raise NetworkRefused("the genoarch_svcnv tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)")
+
+
+# fixture `network_refused_type` (a pytest fixture, as in the two fixed packages): returns NetworkRefused
+def network_refused_type():
+    return NetworkRefused
--- a/packages/genoarch_svcnv/tests/test_no_network.py
+++ b/packages/genoarch_svcnv/tests/test_no_network.py
-def test_the_test_run_itself_refuses_sockets():
-    with pytest.raises(Exception):
+def test_the_test_run_itself_refuses_sockets(network_refused_type):
+    with pytest.raises(network_refused_type):
         socket.create_connection(("127.0.0.1", 9), timeout=0.1)
```

Check to run after the change: flip the guard to raise `OSError("timed out")` in a scratch copy; the old test passes, the new one fails. No host is contacted by that flip.

## 3. VER20-21: a public name for the gene-state rule (optional, inside genoarch_variants; applied by INT12A, row U566, commit 606caca43c1b)

`genoarch_variants_ext.exon_pin` now imports the rule from `genoarch_variants.coverage` instead of keeping a copy, but the name there is private (`_gene_state`). A public name would
remove the underscore import:

```diff
--- a/packages/genoarch_variants/genoarch_variants/coverage.py
+++ b/packages/genoarch_variants/genoarch_variants/coverage.py
-def _gene_state(states: list[str], callable_total: int, unknown_total: int) -> str:
+def gene_state(states: list[str], callable_total: int, unknown_total: int) -> str:
@@
+_gene_state = gene_state  # the old private name, kept for one release
```

then `from genoarch_variants.coverage import assessed_region, gene_state` in `exon_pin.py`. It adds a name to the public surface of genoarch_variants, so it is left to the owner of that API.

## 4. Decisions behind the gaps that IMP83 recorded and did not close

- VER11-011 (S03): an empty variant list returns `complete` with no abstention; a proband with no genotype is removed under the quality-gate reason. Closing the first needs a new
  abstention code in S03 section 5 (the finding suggests the reason `no_evidence_found`); closing the second needs a new exclusion reason and a new `counts` key. The strict
  expected failures in `packages/genoarch_annotate/tests/test_empty_input_gaps.py` flip when either is done.
- VER11-031 (SB1 2c): an empty gene list gives the verdict `abstained` with no record. SB1 section 5 and its schema enum list seven codes and none fits, so the choice is a new code
  (spec and schema edit) or an input error. The strict expected failure in `packages/genoarch_variants/tests/test_var_coverage_empty_genes.py` flips when a reason exists.
- VER20-27: a cap on the number of keys per gnomAD lookup. The 25-variant figure of S03 is a user report (UNVERIFIED). If the owner accepts 25 as a default, the change is one named
  constant in the gnomAD client, an abstention above it, and one test showing that another value changes the output.
- VER20-26, two asks left: declared weights are not checked to sum to 1 (S03 gives no sum rule) and a required group with no coverage entry passes the gate unchanged (documented
  rule; lowering it changes every run with declared weights). Both need a decision before code.

## 5. Larger than a steward fix

- IMP83-N01 (E2 door), narrowed after review (VER28C-001): the position part of an HGVS string took any digits and hyphens, so a date (`NM_000001.1:c.1980-01-01`), a date without
  hyphens, a national-number shape, a phone shape, a zero-padded record number and a date with a change all passed. The door now refuses a number with a leading zero, a second offset
  after the first, and a run of more than 7 digits in a c, n, r or p string or of more than 9 in a g or m string (the caps are picks, UNVERIFIED). The strict expected failure is gone;
  `test_a_date_shape_in_the_position_part_of_an_hgvs_string_is_refused`, `test_a_digit_shape_that_is_no_position_is_refused` and `test_the_digit_cap_follows_the_type_letter_at_both_edges`
  in `packages/genoarch_annotate_ext/tests/test_egress.py` pin it. Still open: a number that is also a valid position (up to 7 digits in a c, n, r or p string, up to 9 in a g or m
  string, a year with one offset) passes, because a pattern cannot tell it from a record number; a position grammar (a position and a change) would close that.
- VER20-19, second half: the local companion's argument list is a deny-list of a few docker flags. An allow-list (a fixed set of options and values, anything else refused) is a
  design of its own; only the image-name part was done.
- VER11-015 and VER11-020 (IFC04 TH05 and TH16): the build vocabulary at the S02 boundary and the S03 relabel input need an adapter or a spec edit in other packages
  (genoarch_svcnv among them); the finding proposes the adapter map CHM13 to T2T_CHM13 (IFC01) and an optional S03 relabel input (spec edits AM07 and AM08).
- S3-03 (done in part): `genoarch_annotate.idmap` converts keys to SPDI and gnomAD ids and SPDI substitutions back. An SPDI insertion or deletion needs the reference base before
  the change, so it waits for an injected reference fetch. When this note was written, the `$` anchor of `genoarch_interop.variant_key.KEY_PATTERN` accepted a key followed by a line break (see the
  IMP61 notes); `idmap` uses `fullmatch` and an end anchor, and the one-line fix in genoarch_interop, `KEY_PATTERN.fullmatch` in `is_canonical_key`, was made in round 17 (FIX09A, commit 995c0050cc71) and confirmed by a second agent (VER31A).
- VER20-29 needs no change: importing the connectors package loads `http.client` and friends, and the finding says to keep the plugin run in CI.
