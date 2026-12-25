# IMP97 patch notes: what the integration agent should know, and changes proposed to other agents' files

IMP97 (R14-16 targeted wave) edits only `packages/genoarch_interop_ext/`, `packages/genoarch_refdata_runtime_ext/`, `packages/genoarch_release_gate/` and
`docs/impl/IMP97/`. Every status below is "edited, unverified": the author ran the tests; no second agent has checked them. Nothing in section 2 is applied.
No page text changed, so there is no `PAGE_TEXT_CHANGES.md`. No test was added to, or changed in, any package outside the three.

## 1. Behaviour changes inside the three packages

1. Golden changed, one line: `packages/genoarch_refdata_runtime_ext/examples/worked_example.golden.json`. The lift-failure abstention detail now prints the
   unrounded share to six places: `failure rate 0.400000 is above 0.02` (was `0.4`), so a share in the 2.00 to 2.005 percent band no longer reads "0.02 is above
   0.02" (VER20-09). Regenerated with the package's own command, `python -m genoarch_refdata_runtime_ext.worked_example`; the example tests pass on 3.12 and 3.13.
   No file outside the package quotes the old text.
2. `genoarch_release_gate.phase_b`: `EventRecord` has an optional `target_id`; the three PB-S12 minimums (300 compounds, 50 actives, 50 inactives) now hold for
   every target group, not only for the corpus totals (VER20-15). A corpus whose totals pass but in which even one event records no target now reads
   `STRATA_UNSET` (was `MEETS_MINIMUM`), and one with a group under a minimum reads `STRATA_BELOW_MINIMUM`; both words already existed. Any producer of
   `EventRecord` must set `target_id` on every event for PB-S12 to read `MEETS_MINIMUM`.
   A scan of `packages/`, `core/`, `api/`, `scripts/` and the root `tests/` finds no producer outside the package.
3. `genoarch_interop_ext.api_rules.authorize`: an operation with no `security` list, or one that is not a mapping, returns 403 with code `security-undeclared`
   (was 200 with no problem, or an AttributeError). `security: []` is still the explicit public marker. Every generated operation declares a security list, so the
   OpenAPI document and its goldens are unchanged (VER19-014).
4. `genoarch_interop_ext.ro_crate.export_ro_crate`: `engine.name`, `engine.version` and `hash_scheme` of the run record must be plain tokens, else
   `E_RC_RECORD_FIELD` without echo (VER19-016, three of four fields). The shipped example record and every legitimate value pass.
5. `genoarch_refdata_runtime_ext.licence`: a class letter outside A to D is class U and the route stays closed (VER20-08). `genoarch_release_gate.constants`:
   `GateSettings(min_approvers=True)`, a float or text is refused (VER20-17).
6. README, comments and tests only: VER20-05 (the README, the `decisions.py` docstring and two field comments say `row_date_gate` and `credits_are_quota_units`
   are recorded, not yet consumed; `lift_failure_max` is now pinned by a test), VER20-06 (which rate-limit rule the limiter follows), VER20-14 (15 ECE bins and
   12 listed not-run rows pinned by value, no source change).

## 2. Proposals for other agents' files or for the owner (not applied)

1. `packages/genoarch_prov/genoarch_prov/crate.py`, lines 239 and 249 (VER19-016, the free-text `label`): the crate description joins `label`, `NOTICE` and
   the summary. The shipped example record (`examples/run_record.synthetic.json` of the interchange package) carries a sentence as label, with spaces and
   punctuation, so no shape rule in `export_ro_crate` can accept it and refuse a caller-typed sentence. Options for the owner or the `genoarch_prov`
   steward: (a) leave the label out of the description (changes the crate golden of `genoarch_prov`), (b) accept only labels from a closed list the platform
   sets, (c) keep it as is. Not chosen here.
2. `packages/genoarch_refdata_runtime_ext/genoarch_refdata_runtime_ext/limiter.py` (VER20-06): SF5 section 7 says to back off 2, 4, 8 and 16 seconds; SF6
   section 4.3 says a 429 halves the rate, recovery is additive and `Retry-After` overrides. Both wordings stand in the package README, "Spec conflicts" item 6.
   The limiter follows SF6 section 4.3. If SF5 governs the oracle path, the schedule would be a `Retry-After` fallback; a 16 second step would never run while
   `BLOCK_AFTER_429` is 3 (the kill switch engages at the third consecutive 429). A spec choice; UNVERIFIED which is meant.
3. Owner register rows OWN05-013 (D-SF5-4, `row_date_gate`) and OWN05-016 (D-SF6-2, `credits_are_quota_units`) in `OWN06_register.tsv`: where the two settings
   act is the owner's. `tests/test_settings_consumption.py` fails when either gains a reader, which tells the next author to add a test and update the README.
4. VER20-15, second half: PB-S09 and PB-S10 still read their strata from `knowledge_maturity` alone (an earlier wave's choice, noted in `phase_b.py` as
   VER20-59-3). A mechanism-class field on `EventRecord` would be a wider change than a steward fix; not made.
5. FIX06-T07 (a backlog row from FIX06, not in this wave's pool): the date field of a refusal for a malformed `registered_on` in the release gate's model
   registry still holds its first 10 characters as written. Not touched here.
6. VER20-30 (no coordinator mechanical check for IMP58 to IMP61) is outside every path of this wave. A coordinator `verify.md` now exists for IMP57 to IMP61, in
   quick mode with the pytest suites skipped; the coordinator closes or keeps the row.

## 3. Proposed changes to shared files

None. No edit to a root file, a workflow, `pyproject.toml`, a tracker, or a page is needed.
