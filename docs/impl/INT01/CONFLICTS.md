# INT01 conflicts and hand resolutions (release R1 integration branch)

Branch `integration-r1-2026-12-23`, made from `scope-readme-2026-12-23` (tip e4cbb0c) on 2026-12-23. Everything is local; nothing was pushed.
Research use only. Every fixture named here is SYNTHETIC or a recorded public response.

How to read the tables: "both versions" gives each side in one line, "decision" says which one stands and why. Module logic was not rewritten
to make a merge pass; where a test had to change, the change is in the last section and says whether the merge or the module caused the failure.

## 1. How each patch was applied

| Order | Module | Method | Result |
| --- | --- | --- | --- |
| 1 | IMP01 schema | plain diff, `git apply --3way`, then commits by path group | clean (new folders only); 2 commits |
| 2 | IMP05 phenotyping | `git am --3way` (format-patch, stacked on IMP01) | clean; the 6 commits kept as written |
| 3 | IMP02 dag and prov | plain diff | clean; 3 commits |
| 4 | IMP03 resources | plain diff | clean; 3 commits |
| 5 | IMP04 connectors | plain diff, with the identifier edit of section 2 before the commit | clean; 2 commits |
| 6 | IMP06 intake page | plain diff | clean; 3 commits |
| 7 | IMP08 findings | `git am --3way` (format-patch, 8 commits, one per finding) | clean; 8 commits kept |
| 8 | IMP07 dossier | plain diff | clean; 2 commits |
| 9 | IMP09 policy, locks, guards | plain diff after REPO02 | two add/add conflicts (section 2); 5 commits |
| 10 | ARC01 evaluation pointer | plain diff | clean; 1 commit |
| 11 | FIX03 hygiene | `git am --3way` (format-patch, 3 commits) | one hand-resolved hunk (section 2); 3 commits |

IMP10, IMP12 to IMP19, MODEL01 and SIM01 were not applied here: their integration belongs to INT02 (see INTEGRATION_REPORT.md). LIC01 was not applied
(owner decision, see INTEGRATION_REPORT.md).

Notes on the tool output: `git apply --check --3way` prints many "Falling back to direct application" lines and some whitespace warnings (space before
tab in Makefile lines quoted inside patch notes). Neither is an error and nothing was changed to silence them.

## 2. Hand resolutions

| File | Hunk | Both versions | Decision and why |
| --- | --- | --- | --- |
| `CONTRIBUTING.md` | whole file, add/add (REPO02 and IMP09) | REPO02: 35 lines, three sections (before you start, set up and check, rules for a change); IMP09: 107 lines, the same plus lock files, branches and review, and guard tests | IMP09's version taken (the integration brief says so). Checked byte for byte against the file in the IMP09 clone (read-only compare): identical. |
| `SECURITY.md` | whole file, add/add (REPO02 and IMP09) | REPO02: 32 lines (supported versions, reporting, scope); IMP09: 53 lines, the same plus what to do if a secret reached the repository and what the repository does to protect itself | IMP09's version taken, same reason and same byte check. |
| `CITATION.cff` | whole file, added by both | the two files are byte-identical | Applied without a conflict; nothing to decide. |
| `CONTRIBUTING.md` | last section, during the FIX03 `git am` | HEAD ends with "Releases follow docs/RELEASING.md" and the security sentence; FIX03 adds a "Commit messages" section that ends with the security sentence | Kept HEAD's releases line, then FIX03's new section, which carries the security sentence once. No wording of either side is lost. |
| `packages/genoarch_connectors/tests/test_conn_fixtures_io.py` | two ORCID-shaped literals in the redaction tests (hygiene finding AUD06-F082) | both were already the all-zero identifier (four groups of four zeros) | Replaced by one value built from fragments (`ORCID_ALL_ZERO`), used by both tests, so that no identifier-shaped literal stays in any file; the dependent assertions use the same value. `ruff format` reformatted that one file. A search of the package for the identifier shape finds 0 matches; the file's 48 tests pass. The IMP04 clone was not edited. |

## 3. Integration breakage found by the first root run and how it was fixed

The first root run (`python -m pytest -q` at c90992c, before the shared-file commits) printed `3 failed, 852 passed, 1 skipped, 1 warning in 176.55s`.
All three failures came from the merge of modules with shared files, not from a module alone.

| Test | Cause | Fix | Commit |
| --- | --- | --- | --- |
| `tests/core/test_release_hygiene.py::test_make_lint_and_ci_syntax_check_every_script_of_the_website` | REPO02's test requires every `web/js` script to be syntax-checked; IMP06 added `intake.js` and `intake_rules.js`, the Makefile and the CI file had no check for them | `node --check` lines added to the Makefile `lint` target and to the CI lint step | 155a6bc, b96b1c0 |
| `tests/guards/test_guard_secrets.py::test_no_credential_shaped_string_in_any_tracked_or_new_text_file` | IMP09's entropy rule reads two recorded fixture file names in IMP04's `fixtures/manifest.json` as credentials (they are file names, not credentials) | two allowlist entries, each with a written reason, keyed by fingerprint and path | bb4c8a0 |
| `tests/guards/test_guard_workflows.py::test_ci_draft_installs_from_the_hashed_lock_and_runs_every_gate` | IMP09's draft CI file lacked the intake script check that the same guard requires of the live file | same lint, per-package and licence-register steps in the draft as in the live file (so activating the draft drops no gate) | 7d6a95d |

A fourth failure appeared as a result of the allowlist: IMP09's CLI test scans a temporary folder, and the stale-entry check then reported the new
allowlist entries as stale (they name paths of this repository). Both versions in one line each: before, a scan of any root judged the allowlist stale;
after, only a scan of the repository itself does (`check_stale = args.tree and root == ROOT`). Decision: fix in `tests/guards/secret_scan.py`; the
allowlist still fails a dead entry in the repository scan, which is the point of the rule. Cause: the interaction of INT01's new allowlist with IMP09's CLI
test (merge). Commit 3b707eb.

## 4. A module test that depends on the Python version

| File | Both versions | Decision and why |
| --- | --- | --- |
| `packages/genoarch_schema/tests/test_no_network.py`, the test that blocks the `socket` module in a child process | before: the child blocks `socket` first, then imports the package. On Python 3.11 and 3.12 pydantic loads `importlib.metadata` at the first model class, and that standard-library module imports `socket` itself, so the import fails. On 3.13 it passes. After: the child imports `importlib.metadata` first, then blocks `socket`; any later import of `socket` still raises. | Test-only fix (cbd8e92). The failure is the module's test being Python-version dependent (IMP01 ran 3.13; IMP05's notes predicted it for 3.11 and 3.12), not the merge. The CI file and the IMP09 locks use Python 3.12, so without it the new per-package CI step for this package would fail. The test still forbids the package from importing `socket` (the source scan test in the same file is unchanged). |

## 5. Shared-file proposals: applied and rejected

Applied, one commit per file:

| File | Proposed by | Commit | What was applied |
| --- | --- | --- | --- |
| `requirements-dev.txt` and `requirements-dev.lock` | IMP01 to IMP07 | 5d52002 | `hypothesis` and `jsonschema` added; the Python 3.12 lock regenerated with pip-tools 7.7.0 (hashes, no index url). The pin diff against the old lock shows additions only: attrs, hypothesis, jsonschema, jsonschema-specifications, referencing, rpds-py, sortedcontainers. No existing pin changed; `requirements.lock` is unchanged. |
| `pyproject.toml` | IMP01 to IMP07 | eb7b840 | `hypothesis` and `jsonschema` in the `dev` extra. `testpaths` left as it was. |
| `Makefile` | IMP01 to IMP07, IMP09 diff A | 155a6bc | `install-locked`, per-package test loop, lint of `packages` and the two intake scripts, `licence-register` and `licence-check`, and `licence-check` in `check`. |
| `.github/workflows/ci.yml` (live, not run) | IMP01 to IMP07 | b96b1c0 | same lint change, one pytest step per package, licence register check. No workflow was run. |
| `infra/drafts/ci.yml` (inert) | needed by IMP09's own guard | 7d6a95d | the same three changes, so the draft and the live file stay equal in what they check. |
| `docs/ARCHITECTURE.md` | IMP01 to IMP07, IMP09 | d53c603 | rows for the intake page, the seven packages, the guards, the drafts and the lock files, each saying what it does not yet connect to. |
| `docs/ARCHITECTURE.md` (sentence) | INT01 | fe9e69a | the null-model seed sentence now matches the code after IMP08 finding F03 (it still said canonical query string). |
| `docs/ADOPTION.md` | IMP06 1.6 | ca43d39 | the sentence "No browser storage calls exist in `web/js`" would be false with `intake.js` in the tree; it now says what `intake.js` stores (session storage only) and that `app.js` makes no storage call. Checked by search: only `intake.js` touches storage. |
| `docs/DESIGN.md` | IMP06 1.6 | 3e53382 | one sentence naming the intake page. |
| `README.md` | INT01 (IMP02 and IMP07 left the text to the integrator) | 6b2bc16 | a paragraph and a table naming the seven packages and the intake page as tested code that the website and the API do not use, plus one changed sentence in the opening. The generated status block, `web/data/roadmap.json` and the Built status of Step 1 are untouched. |

Rejected or not applied:

| Proposal | Proposed by | Decision and why |
| --- | --- | --- |
| `testpaths` extended to `packages/genoarch_resources/tests` | IMP03 | Rejected. Packages that each have a `tests` package cannot share one pytest session; the rule is one session per package (Makefile and CI loop), and the extension would make the root run wait for package tests. |
| Single pytest invocation for all packages (alternative in section 4) | IMP02 | Rejected, same reason. |
| `src` setting for ruff | not proposed (IMP02 section 5 lists it as deliberately not proposed) | Not added. IMP02 measured 28 new import-order findings with it; `ruff check core api scripts tests packages` passes without it. |
| `[tool.setuptools.packages.find]` extension and root dependencies | not proposed (IMP02 section 5) | Not added. The tests put each package folder on the path themselves (a `conftest.py` in each package, and `tests/integration_r1/int01_support.py` for the cross-package tests); installing the packages as distributions is left to the owner. |
| Link "Case intake" in `web/index.html` (1.1) | IMP06 | Not applied. A link would advertise a page whose copy has not been approved and whose record the schema package does not accept as it is (see section 6). Owner decision. Note: the page lives in `web/`, so the static build already contains it, and the next deploy of the site would make it reachable by its address even without a link. |
| New privacy paragraph in the Legal view (1.2) and the copy in sections 2 and 3 of IMP06's notes | IMP06 | Not applied. New legal and user-facing copy needs owner and counsel approval. |
| Single-file build line (1.3) | IMP06 | Not applied; it does nothing without 1.1. |
| `docs/RELEASING.md`, `CHANGELOG.md` and `tests/core/test_release_hygiene.py` pinned phrase (diffs B, C, D) | IMP09 | Not applied. They describe workflows (pages waiting for CI, release, rollback) that are still inert drafts; applying them would make the documents claim behaviour that does not exist. |
| Activation of the drafts in `infra/drafts/` and the owner settings (the checklist has 23 items) | IMP09 | Not done. Owner step. |
| A `@resource` wrapper and a CI grep rule joining engine resource names to register ids | IMP04 | Not built; recorded as an interface gap in the report. |
| CI step for the commit-message check (`FIX03_proposed_ci_step.yml.txt`) | FIX03 | Not applied. FIX03 itself says a workflow change is the owner's decision; the script, the sample hook and the make target (the three FIX03 commits) are applied. |
| LIC01 identifier-only index patch | LIC01 | Not applied. It changes the shipped index bytes and every disease name the site shows, and its own options file leaves options open. Owner decision. |

## 6. Known differences left as they are (documented, pinned by tests in `tests/integration_r1/`)

| Where | Both versions | Decision |
| --- | --- | --- |
| Canonical JSON, floats | IMP01 schema, IMP02 dag and IMP02 prov use the ECMAScript number rule (1.0 becomes 1, 1e-05 becomes 0.00001); IMP07 dossier uses Python float text (1.0, 1e-05). They differ on exactly 1.0, -0.0, 1e-05, 1e-07 and 100.0 in the 16 probes tested; the 3 IMP07 example inputs hold 1e-05, so their input hashes differ from what the schema package would give. | Neither rule changed. The difference is documented and pinned. Swapping the dossier to the schema package's rule is two functions plus regenerated goldens, and it changes IMP07's own golden hashes, so it is the owner's call (module logic is not rewritten here). |
| Case record version | The intake page writes a lighter case record (version 1.0, three keys in the intake block that the schema package forbids there); the schema package holds version 2.0 with a required case id and year. | Not changed. A test-only mapping in `tests/integration_r1/` shows the page's three golden records become valid and keep the same triage verdicts; no real adapter exists. |
| Abstention reasons | the schema package has `evidence_conflict`; the dag package does not | Pinned; no change. |
| Licence letters | the connectors declare Europe PMC search, two Ensembl calls and two Monarch calls as class B; the register has class U (fail closed) for the same rows | Pinned; no change. Platform rule: unknown fails closed. |

## 7. Not edited

The IMP-numbered clones, reports and patches of other agents, the generated roadmap block in `README.md`, `web/data/roadmap.json`, and any file under `.github/workflows/` other than `ci.yml`.
