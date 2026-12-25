# IMP29 patch notes: packages/genoarch_routing

Created 2026-12-25. Draft for the integration agent. Research use only; nothing here submits, deposits or sends anything.

## What the patch adds

One new package, `packages/genoarch_routing/` (importable `genoarch_routing`, version 0.1.0), with its tests, SYNTHETIC fixtures, a worked example under
`examples/` and a README. No other file of the repository is changed except this note.

## Proposed wiring, not applied

1. **CI step (SB7-21).** Run `python -m pytest -q -p no:cacheprovider packages/genoarch_routing` as its own step, as the sibling packages do. No network, browser, GPU
   or environment variable is needed; the suite refuses outgoing connections itself.
2. **Attestation scope.** SB7 proposes the scope `repository_deposit`. `genoarch_gov` and `genoarch_schema` list the level 1 and level 2 scopes only, so this package
   carries the scope in its own `ConsentAttestation` model. The owner should decide whether the shared model gains the value (SB7 owner decision D2).
3. **SF3 hook for 8d.** SB7 says an SF3 verdict of generalise or abstain stops the build. `genoarch_privacy.assess` needs a reference corpus, so it is not called here;
   `build_deposit_package` accepts a governance decision from `genoarch_gov` and stops on anything but allow. A corpus-backed call can pass its verdict the same way.
4. **Shims to replace** when the stage packages exist: `RoutingState` (S05, S06), evidence items (S03 to S06), `rule_passed` (S05), the match percentile (S01), sign-offs
   (S17), cohort family records (S16, S03), trigger event sources (S16, S19, SF6). They are listed in the package README.
5. **Abstention converter.** `genoarch_interop.convert_to_abstention` refuses the S08 and SB7 reason words unless it is given a `code_reasons` mapping. No mapping is
   proposed here (it would be a guess); the S08 and SB7 abstention shape is kept as written.

## Checks run

Package tests and lint results are in the report that goes with this patch. The repository root suite was run once at the end; its result is in the same report.
