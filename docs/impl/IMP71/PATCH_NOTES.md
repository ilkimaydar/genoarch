# IMP71 patch notes: shared files this task did not edit

No shared file was changed. The Makefile and the CI workflow already run one pytest session and `ruff check` for every directory under `packages/`, so
`packages/genoarch_dossier_core_ext` is picked up without an edit. The integration step may want these changes.

1. `docs/ARCHITECTURE.md`, package table (after the row for `genoarch_translation_ext`, or `genoarch_translation` if that row is absent): add

   | `packages/genoarch_dossier_core_ext/` | Leftover tasks of Step 15 built under the specification's defaults and labelled DEFAULT_ASSUMED: stage adapters, UNVERIFIED flag grammar and register, ClinicalTrials.gov client behind an injected transport (replay only), orphan-register fixture reader, expert-centre options, matchmaking panel, review state of the 14 question templates, redaction profiles (IMP71) |

2. Root `README.md` package list, if it names each package: add the same one-line description.

## Where this package depends on a defect or a limit of a reviewed package (second-agent review VER14; nothing was fixed here)

| Finding | Package | What it means here |
| --- | --- | --- |
| F12 | `genoarch_translation` lint stand-in | `review.check_templates` and the example run the stand-in lint; it misses imperative phrases outside the S15 list (held-out recall 18 of 20). The scope test of this package is a second net over this package's own strings only. |
| F06, F20 | `genoarch_translation` | The 90-day staleness rule and two numeric limits have no boundary test in the core; the example's regulatory rows and the page-size choice (10, 25, 50, 100, far under the core limit) rely on them. |
| F19 | `genoarch_translation` README | Its command needs `PYTHONPATH`; this package's README gives the full path list. |
| F23, F28 | `genoarch_translation` input model | `case_id` is free text and an unknown top-level key is echoed in a refusal; the redaction here does not touch either. |
| (probe, 2026-12-25) | `genoarch_translation.egress` | `VARIANT_RE` and `HGVS_RE` miss `p.(Arg123*)`, `p.R123X` and `chr7:100000100 C>T`. `redaction.EXTRA_VARIANT_RE` covers these three shapes for the partner profile; the core's consent check still does not see them. Shapes such as a bare one-letter change or an exon-level change are caught by neither. |

## Proposed wording change (for the reviewer of decision D-S15-3; not applied)

Four of the 14 texts in `genoarch_translation/questions_data.py` hold a word that the scope scan of this package lists, used in its ordinary sense: Q-CLN-01 and
Q-CLN-04 hold the adjective for the care setting (in a phrase about the picture of the case and a phrase about an accessible tissue); Q-TRI-02 and Q-RGA-01 hold
the verb that means "regard as". They are pinned in `tests/test_scope_guard.py` (`KNOWN_TEMPLATE_HITS`), so that a fifth hit fails the test. Neutral alternatives:
"recorded phenotype" for the first phrase, "accessible tissue" for the second, "regard" or "regarding" for the verb. Applying them changes the gold dossier of
Step 15, so the goldens of that package and its question-count check must be regenerated together, and a reviewer must read the new wording first.

## Notes for the integration step

* Imports: `genoarch_translation`, `genoarch_connectors` (adapter base, transport types), `genoarch_routing` (`consent.attestation_is_live`). `genoarch_routing` itself
  notes that `genoarch_gov` accepts two attestation scopes only; the scope `repository_deposit` is level 0 here and never lifts the variant redaction.
* The flag grammar (task 4, D-S15-1) needs the amendment of A10 and an edit of each stage specification; `flags.spec_adoption` counts well-formed flags and
  other mentions over spec text so that the edits can be tracked.
* `ctgov.PARAM_NAMES` is the one table to change after a person reads the official documentation; `api_docs_verified` stays `False` until then.
* Golden file: `examples/golden/core_ext_case.summary.golden.json`; regenerate it with the command in the README when an example input changes.
