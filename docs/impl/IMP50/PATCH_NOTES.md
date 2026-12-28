# IMP50 patch notes (packages/genoarch_handoff_chain)

Proposed edits that this package could not make: each needs a change in a specification or in another package, and the brief for IMP50 keeps those out of code.
Nothing here has been applied. Research use only; all examples are synthetic. Spec files are named by file name only. Every pick below is UNVERIFIED until the owner or
the stage owner confirms it. The reviewer fixes of VER11, VER12 and VER13 were not in the base clone and were not applied; the findings that the adapters depend on
are listed in section 3.

## 1. Edits to other packages (proposed diffs)

### 1.1 S05 variant id pattern: mitochondrial keys and structural event ids (IFC01-VARKEY_MT, IFC01-SVID; IFC04 amendment AM01)

`packages/genoarch_reconcile/genoarch_reconcile/_base.py` line 10. The pattern accepts a bare `M-` contig and refuses `MT-`, which is the form `genoarch_interop`
writes for the mitochondrial contig; it also refuses `sv-` event ids, which S20 section 2 says S05 must admit. Until it changes, `s05_id_gate` holds those ids with
`S05_PATTERN_REFUSES_MT` or `S05_PATTERN_REFUSES_EVENT_ID` and the S05 input is built without them; the gate asks the installed pattern, so a widened pattern opens it
without a change here.

```diff
-VariantId = Annotated[str, StringConstraints(pattern=r"^[\dXYM]+-\d+-[ACGT]+-[ACGT]+$")]
+VariantId = Annotated[str, StringConstraints(pattern=r"^(?:(?:[1-9]|1[0-9]|2[0-2]|X|Y|MT?)-\d+-[ACGT]+-[ACGT]+|sv-(?:[1-9]|1[0-9]|2[0-2]|X|Y|MT)-\d+-\d+-[A-Z]{2,12})$")]
```

The S05 specification section 2 `VariantId` line needs the same words (the S20 specification says: "`VariantId` pattern rejects event ids: admit them"). The accepted `M-` form is kept so no existing test breaks (UNVERIFIED: the S05 tests were not run
against this change).

### 1.2 S04: structural events as input (IFC01-S04EVENTS, -S04UEVID, -S04MTID)

`genoarch_evidence.models.S03Variant.id` takes canonical keys only, so an S20 event id cannot be a variant of S04, and S20's `user_evidence` has another shape from S04's.
Proposal: an optional `events` list in `S04Input` (event id, genes overlapped, S20 class) in S04 section 2, and S20 evidence entering through `screen_user_evidence`
as drafts (the pattern of `genoarch_handoff_chain.evidence`). No adapter was written for these rows.

### 1.3 S03: three frequency flags and COMMON variants (IFC01-S04FLAGS, -S04COMMON; amendment AM10)

The S03 contract block in S03 section 2 should list `pm2_eligible`, `ba1_candidate` and `bs1_candidate` in `freq`, and keep COMMON variants in `variants[]` with their
flag (section 4.2 already says Step 4 receives them). The adapter derives the flags from `freq.state` and sets exactly one of BA1 and BS1 (default BS1, decision TH18,
DEFAULT_ASSUMED). It depends on the shipped S03 writing `fate.reason_codes == ["common_in_patient_group"]` for a variant removed on frequency alone: a rename there
changes which COMMON variants are kept (the others are withheld and listed, never dropped silently).

### 1.4 S03: an optional permits input and run order (IFC01-S03PERMITS, -S16CYCLE, -S20CYCLE, -S16ORIGIN, -S20ALLELES, -X_S03S16; amendments AM07, AM08, AM09)

* S03 section 2 gains an optional `permits` input (`singleton`, `recessive`, `denovo`, `segregation`, `mito`: true, false or "n/a"). `permit_gate` does the drop outside S03 meanwhile.
* The run order of S16, S03 and S20 is a cycle as written (S16 needs S03 genotypes, S03 takes S16's pedigree and origin, S03 and S20 read each other). Recording the order of
  option (a) of TH16 in both specs is a specification edit; no adapter can break a cycle and none was written.

### 1.5 Reason column in each stage's code table (IFC01-CODEUNMAPPED; amendments AM06, AM06b, AM06c)

Each stage owner adds an A10 reason column to its table. Until then `genoarch_handoff_chain.reasons.reason_register` composes the stage tables by import and holds the
S03 picks (DEFAULT_ASSUMED, TH13). Option (b) of TH13, once the owner confirms the picks: add these rows to `genoarch_interop.abstention.CODE_REASONS`, keyed by stage:

| Code (S03) | Pick |
|---|---|
| ANCESTRY_UNDERREPRESENTED | below_threshold |
| NO_PEDIGREE | no_evidence_found |
| PEDIGREE_INCONSISTENT | input_out_of_domain (the S16 package gives the same) |
| BUILD_UNSUPPORTED | input_out_of_domain |
| VEP_UNAVAILABLE | no_evidence_found |
| NO_CALIBRATION_STRATUM | below_threshold |
| ASOF_UNAVAILABLE | input_out_of_domain |

The interop table is keyed by code alone, so it cannot hold both sides of two conflicts the register shows: `BUILD_UNDETERMINED` is `no_evidence_found` in
`genoarch_variants` and `input_out_of_domain` in `genoarch_svcnv`; `PEDIGREE_INCONSISTENT` is in S03 and S16. Key the interop table by (stage, code) or settle one reason per code.
The seven S03 sub-step codes of the HGVS and panel gates (`HGVS_UNVERSIONED`, `HGVS_NOT_PINNED`, `HGVS_NO_COORDS_FOR_BUILD`, `HGVS_PROTEIN_ONLY`, `PANEL_NOT_CHOSEN`,
`PANEL_TERMS_REFUSED`, `PANEL_ASOF_REFUSED`) have no reason anywhere; `normalise_abstention` refuses them (`ABSTENTION_CODE_UNMAPPED`) until the owner picks one
(`PANEL_TERMS_REFUSED` may be a licence denial instead, which is a different stage state).

### 1.6 Token actions and the A10 record (IFC01-RESOLVE_S03, -RESOLVE_S16, -RESOLVE_S20; amendments AM18, AM19)

S03's `S03_RESOLVES` and S02's templates hold sentence actions; `genoarch_schema.ResolveWith.action` is a token. `action_token` slugs a sentence the way the S02 package does and
keeps the sentence beside it. S16 rows carry `id`, `needs` and `value` that the A10 record has no slot for (the adapter keeps the gain as the quantity, as the S16 package
does, and notes the rest). The 300-character detail limit cuts the S16 message `TOO_FEW_INFORMATIVE_MEIOSES` (302 characters; VER12-011): raise the limit to 400 in
`genoarch_schema` or shorten the message by two characters.

### 1.7 Step 1 for S05 (IFC01-S05STEP1PKG, -S05CALRUN, -S05GENELIST; TH19 option (c) as a backlog item)

`genoarch_phenotyping.Step1Result` returns `s1a`, `s1b` and `s1d` only: no ranking (`s1c`), provenance or calibration run id. `phenotype_input` therefore returns
genotype-led for every real Step 1 result and lists what is missing. A package change in `genoarch_phenotyping` to emit `s1c` and provenance would let it run with a phenotype.

### 1.8 Evidence from 4g (IMP40): rows that S04 can take (VER12-013)

`genoarch_curation.workspace` `output()["to_s04"]` rows could carry `as_of` and `asserted_by_ref`, and a `citation` in the `doi:`, `pmid:` or `pmcid:` form (S04's rule),
instead of the internal reference. Until then `drafts_from_curation` takes the date from `replay.as_of`, the reviewer from the single actor of `graph_edges`, and a citation only
from the row or from a caller-supplied map; otherwise it holds the row with the reason.

## 2. Owner decisions the defaults stand in for (label DEFAULT_ASSUMED)

| Decision | Where | Default taken | Open question |
|---|---|---|---|
| TH18 | `FrequencyFlagPolicy` | COMMON gives the BS1 flag, never BA1 | S03 section 4.2 says "ba1_candidate or bs1_candidate" without saying which; no stand-alone floor is stated in any file read, so none is used |
| TH13 | `ReasonPicks` | the table in 1.5 | owner confirmation of each pick |
| TH17 | `PermitPolicy` | a permit that is not true drops its families (false and "n/a") | the IFC04 default reads "false"; S02's example gives "n/a" to the permits of a case without parents; VER12-008 reports that SB4 section 7 blocks anything not true (SB4 was not read for this package) |
| D-S16-4 | `SegregationPolicy` | Tavtigian label, autosomal dominant only, no points | the label, the ruleset name (`clingen-2024` against `tavtigian2020_points`) and whether fractional points are ever sent |
| TH06 | `moi_to_schema`, `chain_build` | refusals only (bare `XL`, T2T-CHM13, unknown word) | tier words against the intake classification words (IFC01-CLASSVOCAB) were not built |
| TH17 | `ancestry_for_s03` | `DECLARED_FROM_LAB` refused | which S03 source word a lab-declared ancestry takes; the table from S02 proximity labels to gnomAD groups |

## 3. Open findings of the second-agent reviews that the adapters depend on

VER12 (IMP23, IMP25, IMP38, IMP40) and VER16 (step 9) were read after the build started. None of their branches is in the base, so none is applied.

* VER12-001, -002, -004, -005, -006 are fixed on review branches (IMP25 and IMP23); the integration agent applies them. The adapters do not depend on them.
* VER12-003 (IMP25 `assess` raises a pydantic error that repeats the value; empty `variants` gives no abstention) is open. `build_s04_input` converts the model's error to
  `S04_INPUT_INVALID` with the kind only, and refuses an empty list itself; a direct call to `assess` is still the caller's to guard.
* VER12-007 (S16 prints points for AR and X-linked runs from a grid labelled UNVERIFIED) is open: `SegregationPolicy.allowed_modes` defaults to AD only.
* VER12-008 (S16 blocks only a `false` segregation permit; IMP40 and SB4 block anything not true): `permit_allows` follows `PermitPolicy.drop_when`; the S16 package
  (`run.py` line 196 in the review) needs one reading. Owner decision.
* VER12-009 (S16 fractional points and ruleset name against S04): handled by passing the strength label only, with the notes `POINTS_NOT_FORWARDED` and
  `RULESET_NOT_FORWARDED`; D-S16-4 is the owner decision.
* VER12-010 (S05 `NextEvidence.source` has no S16 value): spec change; IFC01-X_S16S05 not built.
* VER12-011: see 1.6. VER12-012 (4a evidence cannot enter S04): `drafts_from_mito` forwards only person-entered items with an enterable code and holds the automated
  ones (S04 computes PM2 and BA1 itself and refuses them as user evidence); the ruleset `acmg2015_combining` is never forwarded. The owner decision on one ruleset name and one
  entry path for mitochondrial items is open, and it decides whether a mitochondrial frequency source can feed the S04 flags. VER12-013: see 1.8.
* VER16 (IMP39, IMP43 to IMP47): its hand-off findings (VER16-08, -09, -20, -21, -22) concern S09 to S10, S11, S18 and S21, outside the chain of this package; nothing was
  built for them. VER16-01 and -02 (validation errors that repeat the failing value) are the rule the adapters follow: every refusal here is a code, and a model error is
  reduced to its kind.
* The review folders VER11 to VER13 held patches only when the build started; no list of open defects for IMP22, IMP24, IMP26 or IMP27 could be read.

## 4. Rows with no adapter, and why

IFC01-S04HGNC (needs a pinned gene symbol table; none was read), -S02COV (the coverage table is an owner input), -S04EVENTS and -S04UEVID (1.2), -S01SRC, -S01THRESH and
-S01CONSENT (P3, S01 inputs not reached), -X_S19S04 (S04 has no `prior_reports` slot), -CLASSVOCAB (owner decision, TH06), all S06 rows and -X_SB5 (outside the stage list of
this task), -LIC_S06 and -LIC_SB2 (licence rows), and the cross-cutting -LEDGER, -EDGES and -WORDING.

## 5. Shared files

None changed. If the continuous-integration package list is explicit, add `packages/genoarch_handoff_chain` to it (UNVERIFIED: that file is outside this task and was not read).
