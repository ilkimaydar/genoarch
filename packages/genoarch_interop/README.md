# genoarch_interop

The interchange layer of SF4's R1 slice (work package IMP16). It builds on IMP01's `genoarch_schema` **by composition**: it imports `from_phenopacket`,
`to_phenopacket`, `CaseSpec`, `Abstention` and the hash helpers, and edits or copies none of them. Pure Python 3.10 syntax, `pydantic>=2` only, no network, no clock,
no file reads (callers pass text). Research use only: nothing here interprets a variant or a diagnosis.

## What IMP01 already met, and what this package adds

IMP01 already meets these SF4 requirements, so they are used as they are: the Step 1 Phenopacket v2 import and export subset (present and excluded HPO terms,
sex), the drop report with its identifier and answer-bearing lists, the refusals for a Cohort, a v1 packet and a contradiction (E_COHORT, E_VERSION,
E_CONTRADICTION), loose version handling, year-precision export, the canonical hash and the CS-09 caps. IMP01 refuses a Family (E_FAMILY).

This package adds: variant keys; the HGVS policy as a gate; the converter between the five abstention shapes with the cascade check; a Phenopacket importer with
strict and report modes (Family, pedigree, variants, consanguinity); a level-1 exporter with sidecar, loss manifest and research-use notice; and VCF 4.x, gVCF and
PED intake on text with a header allow-list, renamed samples, a build check and no genotypes by default.

## Example

```python
from genoarch_interop import export_level1, gate_hgvs, import_phenopacket, normalise_variant

doc = {
    "id": "syn-1",
    "subject": {"id": "SYN-P", "sex": "FEMALE"},
    "phenotypicFeatures": [{"type": {"id": "HP:0001250"}}, {"type": {"id": "HP:0001263"}}, {"type": {"id": "HP:0001252"}, "excluded": True}],
    "metaData": {"created": "2026-12-23T00:00:00Z", "createdBy": "SYN-CURATOR", "phenopacketSchemaVersion": "2.0", "resources": [{"id": "hp", "version": "2026-12-09"}]},
}
result = import_phenopacket(doc, case_id="case_synth00001", created_year=2026)
print([(t.hpo_id, t.status) for t in result.case.phenotype_terms])
print(result.report["identifier_class_dropped"])
exported = export_level1(result.case, hpo_version="2026-12-09", created="2026-12-23T00:00:00Z")
print(exported.artefact["interpretations"][0]["progressStatus"], exported.sidecar["level"], exported.loss_manifest)
print(normalise_variant("chr7", 100000100, "C", "T", build="GRCh38").key)
print(gate_hgvs("NM_000492.4:c.1521_1523del", build="GRCh38").code)
print(gate_hgvs("NC_000007.14:g.117559590A>G").key)
```

Printed:

```text
[('HP:0001250', 'present'), ('HP:0001252', 'excluded'), ('HP:0001263', 'present')]
['id', 'metaData.createdBy', 'subject.id']
UNSOLVED 1 []
7-100000100-C-T
HGVS_NEEDS_TRANSCRIPT_SNAPSHOT
7-117559590-A-G
```

## Public API

| Module | Names |
|---|---|
| `variant_key`, `contigs` | `normalise_variant`, `normalise_key_text`, `split_multiallelic`, `unique_keys`, `parse_key`, `format_key`, `is_canonical_key`, `to_zero_based`, `to_one_based`, `mme_coordinates`, `KeyResult`, `MmeCoordinates`, `KEY_CODES`, `KEY_PATTERN`, `normalise_contig`, `normalise_build`, `build_status`, `build_from_lengths`, `contig_length`, `contig_accession` |
| `hgvs_gate` | `gate_hgvs`, `HgvsGate`, `HGVS_CODES`, `UNRESOLVED_CODES`, `A10_HGVS_G_PATTERN` |
| `abstention` | `convert_to_abstention`, `convert_from_abstention`, `detect_shape`, `normalise_status`, `positivity`, `export_stage_entries`, `check_cascade`, `entries_hash`, `ConversionError`, `SHAPES`, `STAGE_SHAPE`, `NO_ABSTENTION_STAGES`, `CODE_REASONS`, `FINDING` |
| `phenopacket_in`, `pedigree` | `import_phenopacket`, `InteropImport`, `IMPORT_CODES`, `PROFILE_IN`, `build_pedigree`, `Person`, `PedigreeError`, `MAX_PEDIGREE` |
| `phenopacket_out` | `export_level1`, `ExportResult`, `ExportRefused`, `export_id`, `lost_fields`, `PROFILE_OUT`, `RUO_NOTICE` |
| `vcf`, `ped`, `assemble` | `read_vcf`, `VcfRead`, `VCF_CODES`, `read_ped`, `PedRead`, `PED_CODES`, `attach_genotypes`, `AttachResult`, `link_members`, `ASSEMBLE_CODES` |

## The five abstention shapes (V01 finding F15)

| Shape | Fields | Where the stage specs use it |
|---|---|---|
| `a10` | reason, detail, statistic, next_action | `A10_platform_architecture.md` section 2.3; S05, S07, S08 |
| `code_message_resolves` | code, message, resolves_with (action, quantity) | S02, S03, S04, S06, S12 |
| `code_reason_message_resolves` | code, reason, message, resolves_with | S09, S13 |
| `reason_detail_code` | reason, detail_code, message, resolves_with | S11; S10's `gate` is the same shape |
| `code_message` | code, message | S01 |

S14 never abstains (it completes with typed coverage gaps). The cascade check (SF4 section 5) means no exported field is more positive than the stage that
produced it: complete 4, partial 3, ABSTAINED 2, SKIPPED, BLOCKED, DENIED and CANCELLED 1, FAILED 0.

## Variants and HGVS

A key is `chrom-pos-ref-alt` on a stated build (GRCh38 or GRCh37). An anchored indel is proven left-aligned offline when the last bases of REF and ALT differ;
otherwise the caller passes a reference lookup or asserts it. `gate_hgvs` keys a genomic `NC_` accession (the version fixes the build) and returns a `c.` string as
`HGVS_NEEDS_TRANSCRIPT_SNAPSHOT`, never converted. The old A10 `HgvsG` pattern rejects every real `NC_` form; the gate does not.

## VCF, gVCF and PED

`read_vcf` rebuilds only an allow-listed header, renames samples `V1..Vn`, checks the build against the `##contig` lengths, never makes a variant of a gVCF
`<*>` or `<NON_REF>` block, and reads no genotypes unless `include_genotypes=True`. `read_ped` accepts at most 12 members. Fixtures in `tests/fixtures` are
SYNTHETIC; there is no real VCF in the repository.

## What this does not do

- No Beacon, FHIR, VRS, RO-Crate or OpenAPI work.
- No HGVS validation against a service, and no c. to g. conversion (a transcript snapshot is IMP17's job).
- No clinical interpretation, no diagnosis, no ACMG or pathogenicity call; exports carry no Diagnosis and `progressStatus` UNSOLVED.
- No level-2 export and no Matchmaker Exchange export (both need the S08 attestation); level 1 only.
- No browser or JavaScript port; `vectors/variant_key.vectors.json` holds the shared cases a port must pass.
- No network, no clock, no randomness and no file reads in the library.

## UNVERIFIED and owner decisions

UNVERIFIED (written from memory, not checked against the specification text): the VCF 4.5 text (allele case, `*`, symbolic and breakend forms, the version list);
the PLINK PED codes; HGVS grammar details; Matchmaker field names; the Phenopacket field-name list in `_paths.FIELD_NAMES` (checked for coverage against 66 key names
of the Phenopacket Store, not against the schema); that hg19 chrM is NC_001807.4; the policy for GRC patch suffixes; the S10 `next_evidence` shape. The optional strict
parse with the `phenopackets` package did not run (the package was not installable here) and its test skips. Python 3.10 itself was not run; syntax is checked with
`ast.parse(feature_version=(3, 10))`. Owner decisions: the action tokens and the mapping of codes to A10 reasons are this package's picks.

## Switches and tests

| Variable | Effect |
|---|---|
| `GENOARCH_PHENOPACKET_STORE_DIR` | A read-only copy of the Phenopacket Store; turns on `tests/test_conformance_store.py`, which otherwise skips with a visible reason |
| `GENOARCH_STORE_STRIDE` | Every n-th sorted file is sampled (default 100) |
| `GENOARCH_UPDATE_GOLDEN` | `1` rewrites the golden files; review the diff first |
| `GENOARCH_ALLOW_NETWORK` | `1` lifts the socket guard (no test needs it) |

Run `python -m pytest -q` from this directory (the `conftest.py` puts this package and `genoarch_schema` on the path). The hypothesis tests skip when hypothesis is
absent. The PII canary plants identifiers in every field and checks that none reaches an export, a report, a refusal or a log.
