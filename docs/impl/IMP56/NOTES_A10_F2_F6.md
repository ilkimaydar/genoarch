# IMP56 notes for A10, F2 and F6 on stored tokens (task F3-11, decision D-SF3-6)

Created 2026-12-25. Research use only. The task file names A10, F2 and F6 as the neighbours that store or log values derived from a case; their specifications were not re-read for this note,
so the mapping of each rule to a stage is UNVERIFIED and the rules below are written for any component that stores such a value.

Decision D-SF3-6 is not answered. The code builds under the specification's recommended option (c), a keyed HMAC per account, and labels its output DEFAULT_ASSUMED with the id.

1. Call `genoarch_privacy_ext.case_tokens(spec_view, params, deployment_key=, account_id=)` (a thin wrapper over `genoarch_privacy.keys`). Store `spec_hash` and `params_hash` from its result and
   nothing else derived from the profile. Never store a plain hash of a profile or of the parameters: a plain hash can be matched against a dictionary of profiles.
2. The deployment key is injected by the deployment and held outside the data store. It is never written to a row, a log, a trace, a cache, a report or an export. The account key is derived
   (`derive_account_key`) and not stored.
3. Under scope `account` the same profile in two accounts gives different tokens, so no component can deduplicate across accounts by token. Under scope `deployment` it can, and an account id
   no longer matters; changing the scope changes every stored token, so a component that stores tokens also stores the scope that made them.
4. Logs and traces take `genoarch_privacy.log_view(report, key)`: span classes with counts, the verdict and a keyed token of the report; no text and no offsets. The label that is device-only
   (`reduced` or `identifiable`) is not a log field.
5. A `reduced` label expires with its reference corpus. A component that keeps the label also keeps the corpus id and calls `genoarch_privacy_ext.label_status(...)` at an export, at an S08 reanalysis
   and when the governance record changes (`corpus_pin.RECOMPUTE_EVENTS`).
6. Case ids are random (`genoarch_privacy.new_case_id`), never derived from a name, a date or a record number.
7. Field names that hold a hash end in `_hash`, `_digest` or `_fingerprint`; none ends in `_key`, `_secret` or `_token` (the repository's secret scan reads those names).
