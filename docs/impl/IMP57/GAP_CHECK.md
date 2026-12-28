# IMP57 gap check against R12

Research use only. Not medical advice. Output is triage for research and says nothing about a person.

Read before building: the package `genoarch_interop` (IMP16), `genoarch_schema`, `genoarch_prov`, `genoarch_routing`, `genoarch_resources` and the SF4 spec.
A task marked BUILT_IN_R12 is not rebuilt; `packages/genoarch_interop_ext/tests/test_gapcheck_r12.py` pins what the existing package does.

| Task | Found in R12 | Disposition here |
| --- | --- | --- |
| 2 | `genoarch_schema` already holds the v2 shape (sorted unique lists, variants with calls, pedigree, order-free hash); there is no upgrade rule | BUILT: `upgrade_v1` |
| 3 | `genoarch_interop`: `normalise_variant`, contigs, shared vectors | BUILT_IN_R12 |
| 4 | `genoarch_interop`: `gate_hgvs`; no hand-off record; no c. to g. conversion | PARTIAL: record built; conversion needs the F5 snapshot |
| 5 | nothing | BUILT under the default, fixture only |
| 6 | `genoarch_interop`: `import_phenopacket` (strict and report modes) | BUILT_IN_R12 |
| 7 | `genoarch_interop`: `export_level1`, loss manifest, sidecar, notice | BUILT_IN_R12 |
| 9 | nothing | BUILT: document, rules, diff gate; wiring is a proposal |
| 10 | `genoarch_connectors` has its own request type (only two headers allowed), so the client keeps its own wire types | PARTIAL |
| 11 | nothing | BUILT as a library |
| 12 | `genoarch_prov`: `build_run_crate`, `validate_run_crate` (crate context fixed to one URL) | BUILT: export target and checker on top; PROV terms as full IRIs |
| 13 | `genoarch_interop`: `read_vcf`, `read_ped`, assembly helpers | BUILT_IN_R12; browser parity port NOT BUILT |
| 14 | `genoarch_routing.build_mme_patient` (no variants, no `observed`) | BUILT: variants and tables added |
| 15 | `genoarch_review` has a review-notebook export with another purpose | BUILT |
| 16 | nothing | NOT BUILT: field names unread, SeqRepo data needed |
| 17 | `genoarch_interop`: `convert_to_abstention`, `convert_from_abstention`, `normalise_status` for five shapes | BUILT_IN_R12 |
