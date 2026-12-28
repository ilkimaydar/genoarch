# genoarch_mechanism_ext

Version 0.1.0. Research use only. Nothing in this package is a diagnosis, a treatment suggestion or advice for a person; it supports research triage and nothing else.
Every example is SYNTHETIC: the first line of each text example is `SYNTHETIC, not a real person`, and each JSON example carries the field `synthetic_notice` with that text.

This package finishes the leftovers of two stages that R12 left open: the mechanism and functional evidence stage (S06) and the multi-omics corroboration stage (S07).
It builds on `genoarch_mechanism` (IMP28) and `genoarch_omics` (IMP37) by import. It copies none of their code, and it opens no network connection.

## The decisions it assumes (DEFAULT_ASSUMED)

Twelve owner decisions are open in the register. This package builds each task under the register's recommended default and says so: every output that depends on
one carries a label `{decision_id, option, label, register_status}` where `label` is `DEFAULT_ASSUMED` (the option is the register default) or `OWNER_CHOSEN`.
All choices live in one object, `ASSUMED` (a frozen `AssumedDefaults`); `ASSUMED.with_option("OD-017", "C")` returns a copy with another option, and each decision has a test that shows the other option changes the output.

| Decision | Default built here | Another option does |
|---|---|---|
| OD-001 | A: non-commercial vehicle, no credits charged, one shared flag | `effective_profile` says commercial, so class D predictors are blocked |
| OD-002 | A: a value derived from class D content is never stored | B or C let `GtexRequestScope.storable` keep a derived LLR |
| OD-003 | A: process, discard, a 30-day purge | B (hosted watch) is refused: it needs an IRB protocol first |
| OD-004 | A: ids and hashes only; counsel says whether HPO terms plus variant ids count | label changes to OWNER_CHOSEN |
| OD-005 | A: PHI intake default | label changes |
| OD-006 | A: one consolidated data-flow review before R1 | label changes |
| OD-011 | A: send the counsel package now, run owner-only until answered | `privacy_report` stops saying owner-only |
| OD-017 | A: opt-in share-alike evidence, off for any charged tier, shown in a separate panel with a `licence_taint` watermark | B includes it always, C never |
| OD-028 | A: academic non-commercial mode and the user-run container (results mode) | B is not built, C drops the protein lane |
| OD-031 | A: an unread source is class D, request-scoped, never persisted | B blocks it, C excludes it |
| OD-054 | A: open-source container run locally, results mode only | B (hosted) is refused, C drops the RNA lanes |
| OD-055 | A with C as the interim label: wording is `UNREVIEWED_DRAFT` until a reviewer's record exists | B wants a record per stage, C never reviews |

Interface defaults of IFC04 that touch these tasks are labelled the same way (`theme_label`): TH01, TH08, TH10, TH12, TH13, TH14, TH20.
No owner has answered any of these decisions in the register exports that were read; nothing here records an answer.

## Task status

Pool of R13-16 (`PLAN13_task_map.tsv`). "R12" says what IMP28 or IMP37 already held.

| Task | What | Status | R12 | Built here | Left |
|---|---|---|---|---|---|
| S06/2 | Module registry, licence reads, pins | PARTIAL | PARTIAL_IN_R12 | per-module spec status, human `LicenceRead` and `GtexDateRecord` records (role and date, never a name), OD-031/OD-017/OD-001 gates, taint panel, attribution that is never invented | the human reads of each source's terms, GTEx dates, owner decision D1 |
| S06/3 | Phenotype-to-tissue mapper | PARTIAL | PARTIAL_IN_R12 | definition, organ row, nearest ancestor; coverage map; `UNREVIEWED_DRAFT` state | review of a real organ table by a clinical geneticist; the real HPO edges (S01) |
| S06/4 | CellGuide and GTEx expression | PARTIAL | PARTIAL_IN_R12 | CellGuide adapter on SYNTHETIC fixtures, marker membership, tau, versioned ids, request-scoped GTEx rows | live host review, the real response shape, the terms |
| S06/7 | Splicing evidence | PARTIAL | PARTIAL_IN_R12 | eligibility, MANE Select check, gate, score to LLR through injected tables, SpliceVault lookup | running SpliceAI or Pangolin, real calibration tables, licence reads |
| S06/11 | Abstention envelope | BUILT | BUILT_IN_R12 (delta kept) | token action, Detail up to 300, A10 reason, licence denial, wording status | the clinical geneticist's review of the wording |
| S07/2 | Local prep step | PARTIAL | NOT_BUILT_IN_R12 | strip to schema, fingerprint, refuse raw data, pre-register, results mode only | the container image (OD-054 distribution, a network build) |
| S07/3 | Reference registry | BUILT | PARTIAL_IN_R12 | rows of S07 section 3, gate with seven rule codes, declaration decorator | human reads of the UNVERIFIED rows |
| S07/7 | Protein lane | PARTIAL | PARTIAL_IN_R12 | lane builder from results, missing-value rule, managed-mode denial | a protein power model, a managed refit (PROTRIDER licence UNVERIFIED) |
| S07/8 | Metabolite lane | PARTIAL | PARTIAL_IN_R12 | z scores, Stouffer combination, pathway readings, source gating | real expectation tables, complexome readouts |
| S07/16 | Privacy and retention | PARTIAL | NOT_BUILT_IN_R12 | retention plan, purge check, bundle scan, counsel questions | counsel and research-office review (UNVERIFIED: none has happened) |

Also here, outside the pool: `s07_candidates` is an integration shim for the S06 to S07 mechanism hand-off (VER13-022, theme TH20).

## Public API

| Module | Names |
|---|---|
| `defaults` | `ASSUMED`, `AssumedDefaults`, `Decision`, `DECISIONS`, `DEFAULT_ASSUMED`, `OWNER_CHOSEN`, `SYNTHETIC_NOTICE`, `theme_label` |
| `review` | `ReviewRecord`, `wording_status`, `REVIEWED`, `UNREVIEWED_DRAFT` |
| `s06_registry` | `LicenceRead`, `GtexDateRecord`, `effective_licence`, `effective_profile`, `gate_module`, `taint_decision`, `attribution_for`, `resolve_pin_ext`, `resource_rows` |
| `s06_affected` | `MappingTables`, `OrganRow`, `ExtAffected`, `resolve_term`, `coverage_map`, `map_phenotype` |
| `s06_expression` | `CellGuideMarkers`, `cellguide_pin`, `marker_membership`, `tissue_specificity_tau`, `VersionedIdMap`, `GtexRequestScope` |
| `s06_splicing` | `ManeTranscript`, `PrecomputedSplice`, `SpliceVaultTable`, `junction_distance`, `mane_check`, `run_splicing` |
| `s06_abstain` | `Envelope`, `UnmappedResolver`, `envelopes`, `fit_detail`, `resolver_token`, `to_envelope` |
| `s07_registry` | `REGISTRY`, `ResourceRefused`, `check_reference`, `reference_resource`, `registry_class` |
| `s07_prep` | `PrepRefused`, `PrepResult`, `prepare`, `verify_preregistration` |
| `s07_protein` | `ProteinCall`, `ProteinInput`, `build_protein_lane` |
| `s07_metabolite` | `ExpectationTable`, `Feature`, `build_metabolite_lane`, `non_rna_reference` |
| `s07_privacy` | `counsel_questions`, `privacy_report`, `purge_due`, `retention_plan`, `scan_bundle` |
| `handoff` | `Handoff`, `MECHANISMS`, `s07_candidates` |
| `example` | `run_example`, `render` (not in `__all__`) |

## Worked example (SYNTHETIC)

Input: `examples/case_ext.synthetic.json` (an S06 part and an S07 part), the reference bundle and score tables under `examples/reference/`, and three replay fixtures under
`examples/fixtures/synthetic/`. Every id, number and response is invented; the response shapes were written for this package's parsers and were not read from any service.
`examples/make_example_data.py` regenerates all of it; `examples/golden_ext.synthetic.json` is the byte-stable output.

What the walk-through shows, in the order of the output file:

1. **Registry.** Each module's spec status and effective class under the defaults. On the commercial profile SpliceAI, Pangolin, SpliceVault and AlphaGenome are blocked; on the
   non-commercial vehicle they run, and the unread ones (GTEx, Pangolin, SpliceVault) are class D with the label `DEFAULT_ASSUMED:OD-031`. GTEx is pinned only because a reviewer
   recorded a date. HPA enters through the share-alike panel with its `licence_taint`, and its attribution is reported missing because no text was supplied.
2. **Mapper.** Three invented terms map to two tissues; the rows are an `UNREVIEWED_DRAFT` because no review record exists.
3. **CellGuide and GTEx.** Two cell types come from replay fixtures; the gene is a marker in one of two. GTEx rows exist only inside the request scope and are gone after it.
4. **Splicing.** One intron variant: SpliceAI counts (bin V3, LLR 1.5), Pangolin is unusable because its row was made against another transcript than MANE Select, the SpliceVault lookup is shown and not counted.
   A coding variant far from a junction is not eligible.
5. **Abstentions.** `TISSUE_NOT_COVERED` becomes an abstention with the A10 reason `input_out_of_domain`; `LICENCE_GATE` becomes the denial `licence_forbids`.
6. **S07.** The local record is stripped to the schema (three paths dropped), the protein and metabolite lanes are built by this package, the bundle is pre-registered (K = 4), and `genoarch_omics.run_s07` runs on it.
   The output is invented data run through IMP37's engine; it is not a finding about any person.

<!-- readme-test:run -->
```python
from pathlib import Path

from genoarch_mechanism_ext.example import run_example

root = Path("packages/genoarch_mechanism_ext/examples")
out = run_example(root / "case_ext.synthetic.json", root)
s6, s7 = out["s06"], out["s07"]
print(out["synthetic_notice"])
print([a["code"] + ":" + a["kind"] + ":" + a["reason"] for a in s6["abstentions"]])
print(s6["affected"]["review_status"], s6["affected"]["tissues"], s6["gtex"]["rows_closed_after_scope"])
print([(i["module"], i["status"], i["llr"]) for i in s6["splicing"][0]["items"]])
print(s7["prep"]["manifest"]["k_tests"], s7["prep"]["manifest"]["stripped_paths"])
print([(c["id"], c["lr"], c["label"]) for c in s7["engine"]["candidates"]])
print(s7["engine"]["output_hash"])
```

<!-- readme-test:expect -->
```text
SYNTHETIC, not a real person
['TISSUE_NOT_COVERED:abstention:input_out_of_domain', 'LICENCE_GATE:denial:licence_forbids']
UNREVIEWED_DRAFT ['SYNTH:ORGAN_A', 'SYNTH:ORGAN_B'] True
[('spliceai', 'counted', 1.5), ('pangolin', 'unusable', None), ('splicevault', 'shown_not_counted', None)]
4 ['$.lab_note', '$.lanes[0].rows[0].sample_label', '$.synthetic_notice']
[('c1', 18.7, 'corroborated'), ('c2', 1.0, 'uninformative'), ('c3', 1.0, 'uninformative')]
c685b2125a60c2d3b7fd6128fab1147e43fcf584d43c0b6ce42e0842dce55895
```

The same run from the command line (from the repository root):

```sh
P=packages
PYTHONPATH=$P/genoarch_mechanism_ext:$P/genoarch_mechanism:$P/genoarch_omics:$P/genoarch_schema:$P/genoarch_prov:$P/genoarch_resources:$P/genoarch_connectors:$P/genoarch_interop \
  python3 -m genoarch_mechanism_ext example --case $P/genoarch_mechanism_ext/examples/case_ext.synthetic.json --base $P/genoarch_mechanism_ext/examples
```

A refused input is reported by its place and rule only, with exit status 2; no input value is printed (VER13-002, -004 and -006 describe the defect this avoids in sibling packages).

## What this does not do

* It reads no terms of service and accepts none; a source's class comes from the specification's section 3, from a human `LicenceRead` (role and date), or from the OD-031 default.
* It runs no prediction model (SpliceAI, Pangolin, PROTRIDER) and has no calibration of its own: score-to-LLR tables are injected, and the example's are hand-set.
* It builds no container image and makes no network call; the CellGuide host is not on the live allow-list of `genoarch_connectors`.
* It gives no legal conclusion. `privacy_report` lists open questions for counsel and marks the legal status UNVERIFIED.
* It never reports the absence of evidence as safety, and no string it emits advises on care for a person.
* It reviews no wording: `UNREVIEWED_DRAFT` stays until a review record covers the stage.

## Integration shims

* `s07_candidates` (`handoff`): S06 has no mechanism per gene, so the mechanism comes from the caller's map and is `unknown` otherwise (VER13-022).
* `MappingTables` and `OrganRow` (`s06_affected`): a small local table type for organ rows and a parent extract, because the real HPO edges belong to S01.
* `ManeTranscript` (`s06_splicing`): a local MANE Select exon table, because S03 gives none.
* `non_rna_reference` (`s07_metabolite`): S07 section 2 gives every `Reference` the RNA fields build, annotation, strand, paired and library; protein and metabolite lanes fill them with `not_applicable`, `False` and `polyA`.

No other package is imported that does not exist on the base branch.

## UNVERIFIED

* The CellGuide response shape, the way a cell-type id is written in its path, and the host's terms.
* The SpliceVault response shape and terms; the Pangolin weights licence; the GTEx date and licence; PROTRIDER's licence.
* The tau formula and the Stouffer combination are standard definitions that were not re-checked against a source here.
* The protein missing-value cut-off (0.5) and the metabolite effect definition: S07 gives neither.
* The junction-distance convention (S03's `splice_dist` is UNVERIFIED).
* Every PHI or privacy conclusion: no counsel review has been done.
* The refusal code `HUMAN_CLASS_INVALID` (a class recorded by a person that is not A, B, C or D; VER21-023) is this package's own pick, UNVERIFIED: no specification names it; a note of register row OWN05-345 (column v4_note) lists it.

## Spec conflicts

* Register OD-002, default A (never keep a value derived from class D) against IMP28's `persist_class_d_derived`, which defaults to true. This package follows the register.
* IMP28 blocks Pangolin and SpliceVault for every profile; the OD-031 default allows them request-scoped on the non-commercial vehicle only.
* S07 section 2 `Reference` requires RNA fields for every lane (see the shim above).
* The S06 message template is 302 characters; the shipped `Detail` limit is 300, so `fit_detail` cuts at a word and adds three dots.
* `LICENCE_GATE` has no A10 reason, so it becomes a denial (TH14, AM06).
* VER13-012, -013 and -016: the mitochondrial id form `MT-3243-A-G` is accepted by the `VariantKey` of `genoarch_schema` and refused by the omics `VariantLabel`; `prepare` refuses it by place.
* VER13-014 and -015: the five S06 codes and the S07 codes are not in `CODE_REASONS`; the A10 reasons used here are local picks (TH13) that wait for the owner.
* VER13-017: the licence letters A to D of S06 and S07 against the shipped class names (TH08); this package keeps the letters, with U failing closed.

Review dependencies are listed in `docs/impl/IMP65/PATCH_NOTES.md`.
