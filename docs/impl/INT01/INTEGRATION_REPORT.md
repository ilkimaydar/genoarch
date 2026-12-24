# INT01 integration report: R1 integration branch

Written 2026-12-23 by the integration agent (INT01). Research use only. Everything here is local: nothing was pushed, tagged, released,
uploaded or emailed, no workflow was run, and no version claim was added (the only changelog entries are the two that the FIX03 patch carries, under the existing unreleased heading). Every fixture is SYNTHETIC or a recorded public
response; no real patient data was used.

## 1. In short

- Branch `integration-r1-2026-12-23`, made from `scope-readme-2026-12-23` (tip e4cbb0c). It holds the commits listed in section 2 on top of that tip
  (`git rev-list --count scope-readme-2026-12-23..HEAD` gives the number), changing 528 files (93,227 lines added, 62 removed) at the time of the
  last measurement; nearly all of it is new folders under `packages/`.
- Nine modules (IMP01 to IMP09), the ARC01 pointer and the three FIX03 hygiene commits are applied. Eleven other modules and the LIC01 patch are not applied
  here (section 9).
- Tests as printed: the seven packages, each in its own session, give 5540 passed and 6 skipped on Python 3.13 and the same on Python 3.12, with and without
  a network. The root suite gives 982 passed, 1 skipped on Python 3.13 (section 3).
- `make lint` (ruff over `core api scripts tests packages`, then `node --check` on every web script) passes. The static build runs and leaves `web/data` unchanged.
- The modules do not yet fit together everywhere. The main gaps are the case record the intake page writes against the one the schema package accepts, the two
  canonical JSON float rules, and no link between the engine's resource names and the resource register (section 7).
- Three decisions belong to the owner before anything is pushed (section 10).

## 2. Modules integrated, with commit ids

All commits are by the author name "UDP implementation agent" with the noreply address on the reserved invalid domain, except that the three FIX03 commits
carry an empty author address (as the FIX03 patch has it) and the same committer. The conflict log is `docs/impl/INT01/CONFLICTS.md`.

| Module | What it adds | Commits |
| --- | --- | --- |
| IMP01 | `packages/genoarch_schema`: typed contracts (case, intake, governance record, completeness triage, stage result and abstention, run records), canonical JSON and hashing, a Phenopacket converter for the Step 1 subset, JSON Schema files | aba6eec, notes 29be250; test fix for Python 3.12 cbd8e92 |
| IMP05 | `packages/genoarch_phenotyping`: 1a lexical text-to-HPO proposer, 1b normalisation, 1d specificity gate, synthetic text corpus and its evaluation | 83a4e88, 871f605, ef3c049, 0de93c2, 0883ca0, a8fd50d |
| IMP02 | `packages/genoarch_dag` (stage registry, planner, runner, ledger, gate contract, replay) and `packages/genoarch_prov` (hash-chained provenance log, run crate) | eaf5245, cc15500, notes d77efc4 |
| IMP03 | `packages/genoarch_resources`: resource register, licence classes, version pins, verifying cache; `docs/LICENCE_REGISTER.md` | 43fee99, 4cfba3e, notes 39659d9 |
| IMP04 | `packages/genoarch_connectors`: fixture-replayed adapters for public sources behind an injected transport | f861abf (ORCID-shaped test literals replaced), notes ec0eafe |
| IMP06 | `web/intake.html`, `intake.css`, `intake.js`, `intake_rules.js` and the page's file schema; tests, S19 reference fixtures, an opt-in browser test | 6829599, ff5b9fe, notes a8cf35a |
| IMP08 | Step 1 page and engine fixes F33, F01, F02, F03, F17, F18, F23, F24 | 5f80e33, 9f7f268, 5198d3e, 618a35a, fc93574, 2874811, ea97d44, c1ea6a3 |
| IMP07 | `packages/genoarch_dossier`: research findings dossier in canonical JSON, Markdown and HTML, with personal data, wording and numbers checks | 25cde6e, notes c68e065 |
| IMP09 | policy files (taking IMP09's `CONTRIBUTING.md` and `SECURITY.md`), CODEOWNERS, dependabot file, hashed lock files for Python 3.12 on Linux, inert workflow drafts, guard tests, owner settings checklist script | fcf2b24, b3f4bb8, dfe1eb6, 6c716b8, notes e3e4143 |
| ARC01 | the "Reproducing the evaluation" pointer in `docs/EVALUATION.md` (archive not deposited; placeholders for the identifier) | c90992c |
| FIX03 | DOI parentheses, commit-message check with a sample hook and a make target, proxy detector of the release-hygiene test built from fragments. Two entries came with it into `CHANGELOG.md`, under the existing "0.1.0 - unreleased" heading; no version heading or date was added | dc268fd, f7f82c3, 2be9c7f |

Integration commits made by INT01 (shared files and checks):

| Commit | What |
| --- | --- |
| 5d52002 | `requirements-dev.txt` and `requirements-dev.lock`: hypothesis and jsonschema added; seven new hashed pins, no existing pin changed |
| eb7b840 | `pyproject.toml`: the two test libraries in the `dev` extra |
| 155a6bc | `Makefile`: one pytest session per package, lint of packages and intake scripts, licence register targets, `install-locked` |
| b96b1c0 | `.github/workflows/ci.yml`: same lint, one pytest step per package, licence register check (not run) |
| 7d6a95d | `infra/drafts/ci.yml`: the same three changes so the inert draft and the live file check the same things |
| 3b707eb | guard fix: a stale-allowlist check only when the repository itself is scanned |
| bb4c8a0 | guard allowlist: two fixture file names the entropy rule read as secrets |
| 7132952 | guard test: the proxy product name built from two fragments, so that no file spells it |
| db6a598 | `tests/integration_r1/`: 44 cross-module tests (section 7) |
| d53c603, fe9e69a | `docs/ARCHITECTURE.md`: rows for the new parts; the null-model seed sentence brought in line with IMP08 finding F03 |
| ca43d39, 3e53382 | `docs/ADOPTION.md` (the browser storage sentence) and `docs/DESIGN.md` (one sentence on the intake page) |
| 6b2bc16 | `README.md`: the packages and the intake page described as tested code not used by the website or the API |
| 9e7ac32 | `docs/impl/INT01/CONFLICTS.md` |
| e5773b1 and the report-only commits after it | this file, `docs/impl/INT01/INTEGRATION_REPORT.md` |

## 3. Test totals

Counts are as printed by pytest. "Own session" means `python -m pytest -q packages/<name>/` from the repository root, as the Makefile and the CI file run it.

| Package (own session) | Python 3.13 | Python 3.12.3 (from the hashed lock) | Python 3.13, no network |
| --- | --- | --- | --- |
| genoarch_connectors | 937 passed in 15.24s | 937 passed in 28.38s | 937 passed in 10.01s |
| genoarch_dag | 791 passed in 9.31s | 791 passed in 22.23s | 791 passed in 5.94s |
| genoarch_dossier | 677 passed in 37.30s | 677 passed in 47.49s | 677 passed in 16.02s |
| genoarch_phenotyping | 325 passed, 2 skipped in 31.34s | 325 passed, 2 skipped in 48.35s | 325 passed, 2 skipped in 12.97s |
| genoarch_prov | 698 passed in 8.55s | 698 passed in 7.95s | 698 passed in 5.97s |
| genoarch_resources | 934 passed in 24.72s | 934 passed in 22.39s | 934 passed in 14.33s |
| genoarch_schema | 1178 passed, 4 skipped in 16.50s | 1178 passed, 4 skipped in 30.56s | 1178 passed, 4 skipped in 5.10s |
| Sum of the seven | 5540 passed, 6 skipped | 5540 passed, 6 skipped | 5540 passed, 6 skipped |

The schema package's Python 3.13 run was made before the Python 3.12 test fix (cbd8e92) and the other two after it; the fix changes the text of one test and not the test count (the fixed test also passes on 3.13).
The six skipped tests need inputs that are not in the repository: five need `GENOARCH_SPEC_DIR` to point at the plan's stages folder (the comparisons with the S01 worked example and variant B, the governance record and two SF6 files), one needs a Phenopacket Store release folder. With the stages folder set, the three test files that hold the five give `281 passed` and no skip (run on Python 3.13); the sixth was not run. `make test` itself (the root suite, then the loop over the seven packages) was run on Python 3.12.3 inside a network-less namespace: root `982 passed, 1 skipped, 1 warning in 54.20s`, then the seven sessions with the counts above, exit 0.

IMP02 printed `790 passed, 1 skipped` for the dag package alone; here the one skipped cross-check against the schema package runs, giving 791 passed.

Root suite (`python -m pytest -q` at the repository root, with the DOM tests' jsdom found at `/tmp/imp08_jsdom`):

| Run | Result as printed |
| --- | --- |
| Python 3.13, normal network, after all module and shared-file commits | `982 passed, 1 skipped, 1 warning in 144.74s (0:02:24)` |
| Python 3.12.3 from the hashed lock, inside a network-less namespace | `982 passed, 1 skipped, 1 warning in 57.84s` (exit 0) |
| Python 3.13, normal network, at e5773b1 (the commit that adds the first version of this report; every file the tests read was final) | `982 passed, 1 skipped, 1 warning in 82.19s (0:01:22)` |
| Python 3.13, at the commit before the shared-file commits (the first run) | `3 failed, 852 passed, 1 skipped, 1 warning in 176.55s`; all three failures came from the merge and were fixed (CONFLICTS.md section 3) |

The root 982 tests are: tests/core 345, tests/api 5, tests/js 158, tests/guards 430, tests/integration_r1 44 (collected counts). The single skip is the opt-in browser test of the
intake page (it needs Playwright and a browser; it was not run, so the page's behaviour in a real browser is covered only by the jsdom tests and the rule-file tests). The one warning is a
deprecation notice from the web framework's test client. The DOM tests skip when jsdom is not installed; `ci.yml` installs none (searched), so in CI they would skip with a printed reason.

Not run: Python 3.10 (no 3.10 interpreter exists on this machine; the packages declare 3.10 or newer and the root ruff target is 3.10). Python 3.11 is installed but was not used.

Ruff: `ruff check core api scripts tests packages` with the locked ruff 0.17.8: `All checks passed!` (through `make lint`, which also runs `node --check` on `engine.js`, `app.js`, `literature.js`, `intake_rules.js`, `intake.js`, `roadmap.js`; all pass). The test scripts under `tests/js` and `scripts/parity_check.mjs` also pass `node --check`.

Static build, as CI runs it: `python scripts/build_static.py` exits 0, and `git diff --exit-code -- web/data` exits 0 (no committed data file changes). The built site now contains `intake.html` (section 10).

## 4. If a module's tests failed after integration

- Three root tests failed in the first root run and one more after a fix; all four were caused by the merge, not by a module alone (CONFLICTS.md section 3).
- One module test failed on Python 3.12 only (the schema package's socket test); the cause is the module's test depending on the Python version, not the merge (CONFLICTS.md section 4). The fix is test-only.
- No module test fails otherwise. No module logic was rewritten.

## 5. Conflicts

Two add/add conflicts (`CONTRIBUTING.md`, `SECURITY.md`, IMP09 taken as instructed) and one hand-resolved hunk (`CONTRIBUTING.md` during the FIX03 apply). Each is in `CONFLICTS.md` with both versions and the reason. The IMP04 ORCID-shaped literals (hygiene finding AUD06-F082) were replaced by one value built from fragments, with its dependent tests, before the commit; the IMP04 clone was not touched.

## 6. Shared-file proposals rejected or not applied

In `CONFLICTS.md` section 5, each with a reason. In short: IMP03's `testpaths` extension and IMP02's single-invocation alternative (one session per package is the rule); IMP06's navigation link, privacy paragraph and copy (owner and counsel approval); IMP09's `RELEASING.md`, `CHANGELOG.md` and pinned-phrase diffs (they describe workflows that are still inert drafts) and the activation of the drafts; IMP04's `@resource` wrapper; FIX03's CI step (a workflow change is the owner's); the LIC01 patch.

## 7. Cross-module checks and what they found

All of these are tests in `tests/integration_r1/` (44 tests) unless stated.

1. **Schema versions and vocabularies.** The five run vocabularies (StageStatus, RunStatus, DeterminismClass, FailureClass, Placement) are identical in the schema package and the dag package. AbstentionReason differs by exactly one value: `evidence_conflict` exists only in the schema package. The dossier's upstream status keys equal the eleven StageStatus values. The intake schema version (1.0) and the ruleset (S19-rules-0.1) agree between the page, the S19 reference outputs and the schema package. The governance record version is stated once. **The case record version does not agree:** the page writes 1.0, the schema package holds 2.0 (pinned as a known gap).
2. **The intake page against the schema package.** The page's three golden records (complete, incomplete, hold) are accepted by the page's own schema. The schema package refuses them as they are. For the case record the test pins these reasons as a minimum: the record version, the missing case identifier, creation year and requested stages, and the phenotype list keys that the record does not accept. For the intake block the reasons are pinned exactly: the three keys (the case reference and the two earlier-tests keys) that the schema package keeps in the case record, not in the intake block. A converter that exists only in the test (the "shim") makes the three valid, and the triage verdicts agree (READY, READY_WITH_LIMITS, HOLD) and the case reference is kept. **So the page does not yet produce records the schema accepts; no adapter exists.** The shim is a specification of the adapter, not the adapter.
3. **Resource names.** An explicit table in the test maps the 14 connector policy names (13 adapters and the AlphaFold Server preparer) to rows of the resource register; every row exists with the expected name. The engine's resource names in the dag package's worked example are synthetic names unknown to the register, so there is no join between engine names and register ids (IMP04's `@resource` wrapper is not built).
4. **Licence letters.** Connector licence classes equal the register's, except for five pairs where the connector says B and the register says U (unresolved, which fails closed): Europe PMC search, two Ensembl calls and two Monarch calls. Pinned; not changed.
5. **Canonical JSON.** The schema, dag, prov and dossier packages agree on all 7 probes without floats. The schema, dag and prov packages agree on all 9 probes with floats. The dossier differs from the other three on exactly five floats: 1.0, negative zero, 1e-05, 1e-07 and 100.0 (it prints Python float text; the others use the ECMAScript number rule). The SHA-256 of an input holding 1e-05 therefore differs between the dossier and the schema package, and so do the input hashes of the three IMP07 example inputs. Neither rule was changed here.
6. **No network in any test.** Static: IMP09's guard tests, the schema package's source scan and socket-block test, and each package's hygiene tests (all pass). Dynamic: the seven packages ran in their own sessions inside a namespace with no network interface (a connection attempt there fails): same counts, no failure. The root suite ran on Python 3.12 inside the same kind of namespace (section 3). The connectors' live transport refuses to send unless an environment variable allows it. Some connector tests do set that variable, with a scripted opener or a fake clock; the runs inside a namespace with no network passed, so none of them needed a real connection.
7. **Identifiers in files.** A whole-tree scan (609 tracked files; 604 read as text, 5 binary or unreadable) with the FIX03 detectors plus phone, record-number and birth-date shapes. Counts are matches for e-mail and ORCID shapes and lines for the other classes; matched text is not quoted.

   | Class | Count | What they are |
   | --- | --- | --- |
   | e-mail address | 0 | the broad pattern matches 3 times on 2 lines, none an address: one version-pinned stage reference in the prov README and two non-address examples in a comment of IMP09's identifier guard test |
   | proxy host or product name | 0 | 2 before INT01: IMP09's guard test spelled the proxy product name; now built from fragments (7132952) |
   | token or key | 0 | the broad pattern matches 1 line: a test function name that starts with a two-letter prefix and an underscore |
   | ORCID-shaped value | 0 | 2 in the IMP04 test file before INT01 (all-zero), now 0 |
   | phone, national-number, record-number and birth-date shapes | 9, 6, 5, 4 lines | all are negative test inputs of the PII checks (dossier, schema, intake rules, browser test). Phone values use the fictional 555 range except one health-service-number-shaped sample; the national-number shapes are all-zero or an ascending sample |

   `python tests/guards/secret_scan.py --tree` reports `0 finding(s) in the tree; 2 allowed` (the two allowed are fixture file names in the connectors manifest, each with a written reason). The identifier-shaped test inputs are built so that this report does not need to quote them.
8. **No real patient data.** No pattern scan can prove absence, so this is what was checked: 126 example, fixture and golden files carry a SYNTHETIC or RECORDED marker in their name or text; 30 do not (generated golden outputs of marked inputs, the two licence register tables of the resource package, and one schema file; I did not open each of these). The connectors hold 10 SYNTHETIC fixtures and 11 RECORDED fixtures (single recordings of public bibliographic and variant-database responses; the adapters redact researcher identifiers). The dossier and the schema package both have tests that refuse identifier-shaped values in case fields. I found no case-level data.
9. **Commits.** The commit-message check (`scripts/check_commit_message.py`, FIX03) was run by hand over every commit message of the branch (the clone's hooks path is switched off): 0 problems in every message checked: the first 54 commits in a loop, and each later commit message (the commits that add and amend this report) before it was committed. Author and committer fields: none holds a real address.

## 8. Interface gaps and follow-ups found

1. No adapter between the intake page's case record (1.0) and the schema package's case record (2.0); the converter in `tests/integration_r1/test_int01_intake_records.py` shows the mapping (case identifier derived from a hash with letters only, because the schema refuses digit runs; variants rewritten to the key form; three keys moved out of the intake block).
2. Two canonical JSON float rules (section 7, item 5). The smallest change is two functions in IMP07's canonical module plus regenerated goldens, so that the dossier calls the schema package's rule; it changes IMP07's golden hashes, so it is the owner's call.
3. Connector licence letters B against register letters U for five rows (item 4).
4. No join between engine resource names and register ids (item 3).
5. `evidence_conflict` is an abstention reason in the schema package only.
6. IMP05 imports two private names (`StrictModel`, `HpoId`) from `genoarch_schema._types`; the schema package should export them or IMP05 should define its own.
7. IMP08 follow-ups that its own report lists: the strict calibration file is not adopted (owner step: copy it over `calibration.json`, rebuild); the API response model drops `status`; `api/genoarch_api/main.py` line 46 still falls back silently. `api/` was out of reach for IMP08 and for this task (integration only).
8. The generated roadmap block in `README.md` (from `web/data/roadmap.json`) still says that everything outside Step 1 has "no code to run". The README now lists tested library code under "How the code is organized today". The data file was not touched; the owner decides how the roadmap page should describe the packages. The roadmap test allows only Step 1 as Built, and that is unchanged.
9. The DOM tests need jsdom, which CI does not install (section 3).
10. Python 3.10 was not exercised (section 3).

## 9. Not integrated here and not built

Not applied by INT01:

| Item | Why |
| --- | --- |
| IMP10, IMP12, IMP13, IMP14, IMP15, IMP16, IMP17, IMP18, IMP19, MODEL01 | assigned to INT02 by its brief; some had no finished report when INT01 began (IMP16 was still being written) |
| SIM01 | INT02 puts it on its own branch, because merging it would publish a simulation page on the public site (owner decision) |
| LIC01 identifier-only index patch | it changes the shipped index bytes and every disease name the site shows; the options in its own options file (a to d) are open: owner decision |

Not built (so the README does not call it built):

- Any wiring of the packages into the Step 1 page, the engine or the API.
- An adapter between the intake page and the schema package.
- The `@resource` wrapper and its CI rule.
- Any live call to a public source: the connectors only replayed fixtures here; the first live refresh is the owner's step.
- Any activated workflow: the drafts in `infra/drafts/` are inert, and the 23 owner settings of IMP09's checklist are untouched.
- A browser run of the intake page (the opt-in test was not run).
- Any evaluation of the text-to-HPO proposer on real notes (its corpus is 60 SYNTHETIC texts).

## 10. Decisions for the owner before anything is pushed

1. **What goes public at the next push to main.** `pages.yml` builds `dist/site` on every push to main. The built site now contains `intake.html` and its scripts (reachable by address even without a link) and IMP08's changed Step 1 wording (F33 stops the page without a valid calibration file; F01 and F02 and F03 change what the open-world result says; F17 and F18 add the HPO statement; F23 and F24 change focus behaviour). The copy of both needs approval (IMP06 and IMP08 each wrote a copy-for-approval list), and the intake page's link and privacy paragraph (IMP06 sections 1.1 and 1.2) were deliberately not applied. Decide: approve and push, hold the intake page back, or hold both.
2. **The canonical JSON float rule, and who writes the case-record adapter** (sections 7 and 8). Hashes in the dossier will be stable for the life of the product once chosen.
3. **Activation and licences.** Whether to copy the drafts from `infra/drafts/` into `.github/workflows/` and work through the 23 owner settings; which LIC01 option (a to d) to take, if any; the connector against register licence letters for Europe PMC, Ensembl and Monarch; and the e-mail fields of two earlier commits (66a9169 and 123d2cb), which hold the vendor no-reply form (inherited from FIX03; public history is not rewritten by this branch).

Smaller items: adopting the strict calibration file (IMP08); FIX03's CI step for commit messages; installing jsdom in CI; adding a Python 3.10 run.

## 11. Reproduce

```text
python3.12 -m venv venv && venv/bin/python -m pip install --require-hashes --no-deps -r requirements-dev.lock
make lint
python -m pytest -q                      # root suite; set GENOARCH_JSDOM_PREFIX to a prefix holding node_modules/jsdom for the DOM tests
for pkg in packages/*/; do python -m pytest -q "$pkg" || exit 1; done     # one session per package (make test does both)
python scripts/build_static.py && git diff --exit-code -- web/data
python tests/guards/secret_scan.py --tree
```

The patch of this branch against `scope-readme-2026-12-23` is `plan/impl/INT01/INT01.patch`; the bundle is `plan/_outbox/INT01_integration.bundle` (branches `integration-r1-2026-12-23`, `scope-readme-2026-12-23`, `evidence-correction-2026-12-23`).
