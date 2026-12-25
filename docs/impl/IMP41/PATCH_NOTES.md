# IMP41 patch notes: shared files this task did not edit

No shared file was changed. The Makefile and the CI workflow already run one pytest session and `ruff check` for every directory under `packages/`, so
`packages/genoarch_translation` is picked up without an edit. The integration step may want these two changes.

1. `docs/ARCHITECTURE.md`, package table (after the row for `genoarch_prov`): add

   | `packages/genoarch_translation/` | Step 15 dossier assembler and the six data blocks of sub-steps 15b to 15g, the information-level regulatory map, registry landscape, deterministic JSON and Markdown rendering, twelve assembly checks, outbound guard and wording-lint stand-in (IMP41) |

2. Root `README.md` package list, if it names each package: add the same one-line description.

Notes for the integration step:

* The package imports `genoarch_schema` and `genoarch_prov` at run time (declared in its `pyproject.toml`) and `genoarch_resources` in one test only.
* It does not import `genoarch_gov`, `genoarch_connectors` or `genoarch_privacy`. The outbound guard takes an injected callable; wiring it to the
  connectors transport and to the `gov.check` export gate is an integration task.
* `audit.log_refusal` maps a refused dossier to the provenance kind `stage_denied`; the provenance vocabulary has no kind for a refusal, so confirm this.
