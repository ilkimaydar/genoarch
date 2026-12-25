# IMP09 patch notes: release hygiene, workflow drafts and guard tests

Branch `impl-imp09-2026-12-23`, cut from `evidence-correction-2026-12-23` (base commit `123d2cb`). Written 2026-12-23. Genoarch is research-use-only
software; nothing in this branch changes what the platform claims.

## 1. In short

* IMP09 adds new files only. It edits no existing file. Nothing it adds starts a workflow: the five workflows and the Dockerfile are drafts
  in `infra/drafts/`, which GitHub never reads. Copying a draft into `.github/workflows/` is an owner step (review tier 0).
* 156 guard tests are new. The whole suite on this branch prints `316 passed` (the base commit prints 160) and
  `ruff check core api scripts tests` passes. The suite also passes in an environment built only from `requirements-dev.lock`
  (Python 3.13, `pip install --require-hashes --no-deps`, `pip check` clean). The one warning in a full run comes from the API tests
  (the Starlette test client says that its use with httpx is deprecated); the guards print none.
* On the base commit plus the scope and release patch (REPO02) plus this branch, the suite prints `373 passed` (section 5).
* The owner has 23 settings and decisions to take before or while activating drafts (section 6).
  `python scripts/owner_settings_checklist.py` prints them with the place to click and what each one protects.

## 2. Files added

| Area | Files |
| --- | --- |
| Policy | `CONTRIBUTING.md`, `SECURITY.md`, `CITATION.cff`, `CODEOWNERS`, `.github/dependabot.yml`, `.github/PULL_REQUEST_TEMPLATE/agent_pull_request.md` |
| Lock files | `requirements.lock` (15 packages), `requirements-dev.lock` (25), `infra/requirements-ci-tools.in` and `infra/requirements-ci-tools.lock` (49; pip-audit and the SBOM writer) |
| Drafts | `infra/drafts/ci.yml`, `pages.yml`, `security.yml`, `release.yml`, `rollback.yml`, `Dockerfile` and `ACTIVATION.md` |
| Guards | `tests/guards/`: helper modules `guard_support.py`, `secret_scan.py` (also a command line tool) and `workflow_check.py`, the allowlist `secret_allowlist.txt` (no entries), and ten `test_guard_*.py` files |
| Owner script | `scripts/owner_settings_checklist.py` (prints text or a markdown table; imports only the standard library; changes nothing) |
| This note | `docs/impl/IMP09/PATCH_NOTES.md` |

The guard tests, by file:

| File | Tests | What it holds |
| --- | --- | --- |
| `test_guard_no_network.py` | 21 | No remote resource in any page, stylesheet or script of `web/`, in a fresh static build, or in the single-file page. It loads the repository's own page rules from `tests/core/test_web_static.py`; each rule has a sample that must be flagged. |
| `test_guard_secrets.py` | 10 | No credential-shaped string in any tracked or new text file; nothing under `web/` can be allowlisted; every rule has a control that is built at run time; a finding shows only its first four characters, its length and a fingerprint; the history scan finds a secret that a later commit deleted. |
| `test_guard_workflows.py` | 38 | Every draft and every active workflow: pins by 40-character SHA or the owner marker, job-level permissions, timeouts, runners, no `pull_request_target`, no expression that others can influence inside a `run:` script, `bash -n` on every `run:` block and `compile()` of embedded Python; the five drafts' own properties; Dependabot, CODEOWNERS (exactly the tier 0 paths) and the agent template fields. |
| `test_guard_lockfiles.py` | 11 | Every package pinned with hashes; the dev lock contains the runtime lock; every range in `requirements.txt` and `requirements-dev.txt` is met by the locked version; the lock's Python equals CI's and the image's; every install from a lock uses `--require-hashes --no-deps`. |
| `test_guard_fixed_paths.py` | 5 | `scripts/build_static.py` and its default `dist` folder do not move; the build writes what the drafts fetch and attach; the Pages artifact path is always `dist/site`; the Dockerfile draft differs from the root Dockerfile only in its install lines. |
| `test_guard_core_imports.py` | 3 | `core/` imports only the standard library and numpy; the package declares numpy as its only runtime dependency. |
| `test_guard_compile.py` | 55 | `compileall` over every tracked Python file, and one test per file that it parses with the Python 3.10 grammar. |
| `test_guard_identifiers.py` | 5 | No email-shaped string and no institutional proxy address in any tracked or new text file. |
| `test_guard_licence_register.py` | 4 | A hook for the licence register: it passes while `docs/LICENCE_REGISTER.md` does not exist; once it exists it needs the generated-file marker and heading, and runs the register package's `check` when that package exists. |
| `test_guard_owner_checklist.py` | 4 | The script imports nothing that could reach the network or the disk, prints the checklist and exits zero, lists every ENG-003 owner step with what it protects, and holds no address, email, token or emoji. |

## 3. Proposed edits to shared files (not applied)

IMP09 touched no shared file. When a draft becomes active, three existing files and the Makefile should change with it, or the release guide
and the changelog will say something that is no longer true. The edits come as four small diffs (one line of context each), grouped by the
draft that makes them true:

| Diff | Apply with | What it changes |
| --- | --- | --- |
| A | the lock files (any time) | `Makefile`: a target `install-locked` that installs `requirements-dev.lock` with `--require-hashes --no-deps` |
| B | the `pages.yml` draft | `docs/RELEASING.md` push steps 1 and 2; `tests/core/test_release_hygiene.py` (the phrase it requires becomes `waits for CI`); `CHANGELOG.md` (delete the known limitation that the Pages workflow does not wait for CI) |
| C | the `release.yml` draft | `docs/RELEASING.md`: the first bullet of "Who does what" and push step 4 |
| D | the `rollback.yml` draft | `docs/RELEASING.md`: the "Rolling back" paragraph |

Apply B with the `pages.yml` draft so that the sentence in `docs/RELEASING.md`, the pinned phrase in the test and the changelog line change in one
pull request. Delete the changelog line only if the Pages workflow is active before 0.1.0 is tagged; after the tag, the changelog is history, so
describe the change in the next version's section instead.

The files `docs/RELEASING.md`, `CHANGELOG.md` and `tests/core/test_release_hygiene.py` come from REPO02 and do not exist on the base commit; the
Makefile hunk assumes REPO02's Makefile edit. The diffs therefore apply to the tree after REPO02 is integrated. Checked on 2026-12-23 in a
scratch copy of that tree: the four diffs, taken from this file, apply in all 24 possible orders with the same result; after each of eight subsets
(each diff alone, B with C, C with D, B with D, and all four), `tests/core/test_release_hygiene.py` plus `tests/guards` print `195 passed`.

Diff A (Makefile):

```diff
diff --git a/Makefile b/Makefile
--- a/Makefile
+++ b/Makefile
@@ -7,3 +7,3 @@ PORT ?= 8000

-.PHONY: help install data index calibrate parity static literature roadmap test lint check serve docker-build docker-run clean
+.PHONY: help install install-locked data index calibrate parity static literature roadmap test lint check serve docker-build docker-run clean

@@ -15,2 +15,5 @@ install:          ## install the package with API and dev extras

+install-locked:   ## install the exact hash-pinned packages that CI uses (Python 3.12 on Linux or macOS; see CONTRIBUTING.md)
+	$(PY) -m pip install --require-hashes --no-deps -r requirements-dev.lock
+
 data:             ## download pinned HPO release files and Phenopacket Store, verify sha256
```

Diff B (with `pages.yml`):

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -64,3 +64,2 @@ bottom of this file.
 - The accuracy figures describe solved, published cases (Phenopacket Store 0.1.27), not undiagnosed patients.
-- The GitHub Pages workflow deploys on every push to `main` without waiting for the CI workflow.
 - The Hugging Face Space holds a static copy of the site from an earlier build and may show older text and figures than this repository.
diff --git a/docs/RELEASING.md b/docs/RELEASING.md
--- a/docs/RELEASING.md
+++ b/docs/RELEASING.md
@@ -59,6 +59,7 @@ Work on a branch. Run every command from the repository root.

-1. Push the branch and read the CI result for that commit. The Pages workflow does not wait for CI, so do not push to `main` on a
-   red or missing result.
-2. The owner pushes to `main`. `.github/workflows/pages.yml` runs on every push to `main` and on manual dispatch, builds
-   `dist/site` and deploys it to GitHub Pages. Watch the run, then open the site and check the footer version and the Roadmap page.
+1. Push the branch and read the CI result for that commit. The Pages workflow waits for CI and deploys only if it passes, but a red
+   result is cheaper to fix on the branch than after `main` has moved.
+2. The owner pushes to `main`. `.github/workflows/pages.yml` runs on every push to `main` and on manual dispatch: it runs CI, builds
+   `dist/site` from the hash-pinned packages and deploys it to GitHub Pages, then fetches the live site once. Watch the run, then open
+   the site and check the footer version and the Roadmap page.
 3. The owner tags the pushed commit: `git tag -a vX.Y.Z -m "Genoarch X.Y.Z"`, then `git push origin vX.Y.Z`.
diff --git a/tests/core/test_release_hygiene.py b/tests/core/test_release_hygiene.py
--- a/tests/core/test_release_hygiene.py
+++ b/tests/core/test_release_hygiene.py
@@ -81,3 +81,3 @@ def test_releasing_guide_covers_the_release_path():
     for needle in ("Semantic Versioning", "make check", "scripts/build_static.py", "git diff --exit-code -- web/data", "git tag -a", "GitHub Release",
-                   ".github/workflows/pages.yml", "does not wait for CI", "approves every push", "Never move or delete a published tag",
+                   ".github/workflows/pages.yml", "waits for CI", "approves every push", "Never move or delete a published tag",
                    "build_roadmap_md.py --check", "Numbers that moved", "custom domain", "No tag or GitHub Release exists yet"):
```

Diff C (with `release.yml`):

```diff
diff --git a/docs/RELEASING.md b/docs/RELEASING.md
--- a/docs/RELEASING.md
+++ b/docs/RELEASING.md
@@ -7,4 +7,4 @@ of the code and data, not a clinical validation, and the release notes must say

-* The project owner approves every push to `main` and creates every tag and GitHub Release. No workflow, script or agent tags,
-  pushes or publishes on its own. Nobody force-pushes.
+* The project owner approves every push to `main`, creates every tag and publishes every GitHub Release. A workflow may prepare a
+  draft release; no workflow, script or agent tags, pushes or publishes on its own. Nobody force-pushes.
 * Contributors and agents prepare a branch, run the checks below and hand over the commits. The owner decides.
@@ -65,5 +65,7 @@ Work on a branch. Run every command from the repository root.
 3. The owner tags the pushed commit: `git tag -a vX.Y.Z -m "Genoarch X.Y.Z"`, then `git push origin vX.Y.Z`.
-4. The owner creates the GitHub Release from the tag. Title: `Genoarch X.Y.Z`. Notes: the research-use-only sentence first, then
-   the changelog section for the version, including "Numbers that moved" and "Known limitations". Mark releases below 1.0.0 as
-   pre-releases. Optionally attach `dist/genoarch.html` and its SHA-256.
+4. Pushing the tag starts `.github/workflows/release.yml`. It checks the tag against `pyproject.toml` and the dated section of
+   `CHANGELOG.md`, builds the site, `dist/genoarch.html`, a CycloneDX SBOM and SHA-256 checksums, records a build provenance
+   attestation and creates a draft GitHub Release (Title: `Genoarch X.Y.Z`; notes: the research-use-only sentence first, then the
+   changelog section, including "Numbers that moved" and "Known limitations"; releases below 1.0.0 are marked pre-release). It
+   never publishes: the owner reads the draft and publishes it, or deletes it.
 5. Optional: if the owner connects an archive service, it can mint a DOI for each GitHub Release. Put the DOI in `CITATION.cff`
```

Diff D (with `rollback.yml`):

```diff
diff --git a/docs/RELEASING.md b/docs/RELEASING.md
--- a/docs/RELEASING.md
+++ b/docs/RELEASING.md
@@ -76,3 +76,5 @@ Work on a branch. Run every command from the repository root.
 Never move or delete a published tag. To undo a bad release, revert the commit on `main` (`git revert`, then push) so that Pages
-redeploys, publish the next patch version, and edit the old GitHub Release to say that it is superseded and why.
+redeploys, publish the next patch version, and edit the old GitHub Release to say that it is superseded and why. To put an earlier
+release back on the site at once, the owner starts `.github/workflows/rollback.yml` with the tag and types ROLLBACK; `main` is not
+changed, so the next push to `main` deploys `main` again.

```

## 4. Lock files

* `requirements.lock`, `requirements-dev.lock` and `infra/requirements-ci-tools.lock` are pip-tools 7.7.0 output
  (`--generate-hashes --no-emit-index-url --strip-extras`), resolved on Python 3.12.3 on Linux, the Python that CI and the Docker image use.
  The regeneration commands are in `CONTRIBUTING.md`; the three files hold 15, 25 and 49 pinned packages. Install with
  `python -m pip install --require-hashes --no-deps -r requirements-dev.lock`: pip then refuses a package that is missing or has another hash.
* The dev lock was compiled with `pyyaml>=6` added to `requirements-dev.txt`, because REPO02 adds that line (the guards parse YAML). On the
  base commit's own `requirements-dev.txt` the lock is a superset and every guard still passes.
* The locks do not cover Windows (pytest and anyio add colorama there) or Python below 3.11 (exceptiongroup, tomli); on those systems use
  `make install`. The dev lock was installed alone into a clean Python 3.13 environment and passed the whole suite there too.
* pip-audit 2.10.1 (the PyPI advisory service, 2026-12-23) found no known vulnerability in `requirements.lock`, `requirements-dev.lock` or
  `infra/requirements-ci-tools.lock`.
* Dependabot may not read files that end in `.lock` (UNVERIFIED). If it does not, the monthly regeneration in `CONTRIBUTING.md` is the update path,
  and the `pip-audit` job of the security draft audits the locks either way.
* The Dockerfile draft installs `requirements.lock` the same way. Its base image is still the tag `python:3.12-slim`: no registry digest was read,
  so none is written, and the line `# PIN_BY_DIGEST_OWNER_STEP` marks the step.

## 5. Overlap with REPO02 and how to integrate

REPO02 (scope and release hygiene) and IMP09 both write some of the same new files:

| Path | REPO02 | IMP09 | Resolution |
| --- | --- | --- | --- |
| `CONTRIBUTING.md` | new | new, a superset (adds lock commands, platform note, branch and review rules, the guard table) | add/add conflict: take IMP09's |
| `SECURITY.md` | new | new: REPO02's text kept word for word (route is still a PLACEHOLDER, no address), plus two sections | add/add conflict: take IMP09's |
| `CITATION.cff` | new | new, byte-identical (placeholders for authors, ORCID and DOI) | no conflict when merged; exclude it with `git apply` |
| `requirements-dev.txt` | adds `pyyaml>=6` | not edited; the dev lock already holds pyyaml | none |
| `.github/workflows/ci.yml` | edited (adds the roadmap script check) | `infra/drafts/ci.yml` is a full replacement built on that text | owner step |
| `.github/workflows/hf-space.yml` | edited (`permissions: {}`) | not touched; the guard gives this file only the light rules | none |
| `.github/pull_request_template.md` | edited | an agent template in a folder (section 7) | none |
| `docs/RELEASING.md`, `CHANGELOG.md`, `tests/core/test_release_hygiene.py` | new | the staged edits of section 3 | owner step |
| `Makefile` | edited | diff A needs REPO02's line | optional |

REPO02's release-hygiene test pins properties of files that the drafts replace; the drafts keep them: no `huggingface` in `ci.yml` or `pages.yml`;
the four literal `node --check web/js/<name>.js` lines; no public address outside the files REPO02 lists; CITATION.cff authors; the PLACEHOLDER
route in SECURITY.md.

Two ways to integrate, both checked on 2026-12-23 (base commit plus the REPO02 patch as the starting tree):

1. Merge: `git merge impl-imp09-2026-12-23` stops with add/add conflicts in `CONTRIBUTING.md` and `SECURITY.md` only. Run
   `git checkout --theirs CONTRIBUTING.md SECURITY.md`, `git add` both and commit. The suite prints `373 passed` and ruff passes.
2. Patch: `git apply --exclude=CONTRIBUTING.md --exclude=SECURITY.md --exclude=CITATION.cff IMP09.patch`, then write IMP09's two files over
   REPO02's (`git show impl-imp09-2026-12-23:CONTRIBUTING.md > CONTRIBUTING.md`, likewise `SECURITY.md`). The suite prints `373 passed` and
   ruff passes. If IMP09 is applied first, exclude the same three paths from REPO02's patch instead.

Two activation scenarios, measured on 2026-12-23 on the tree of route 2 (REPO02 plus this branch, final commit): with diffs A to D applied and the
five drafts and the Dockerfile copied into place (the draft copies kept), the suite prints `382 passed` and ruff passes; with the draft copies then
removed, as `infra/drafts/ACTIVATION.md` advises, it prints `360 passed, 7 skipped` (the seven tests that compare an active file with its draft skip;
the active files keep the strict structure checks) and ruff passes.

What the guards expect of the other implementation branches:

* A change to `requirements.txt` or `requirements-dev.txt` needs regenerated lock files in the same commit (commands in `CONTRIBUTING.md`).
* `core/` imports numpy and the standard library only.
* `scripts/build_static.py` keeps its name and its default `dist` output; the site stays in `dist/site`.
* No page in `web/` loads a remote resource; no credential-shaped string or email-shaped string appears in any tracked or new text file
  (build test controls by concatenation, as the guards do).
* When `docs/LICENCE_REGISTER.md` exists it carries the generated-file marker on line 1 and the heading `# Licence register`. If the register
  package is `packages/genoarch_resources/genoarch_resources`, the hook runs `python -m genoarch_resources check` against it.

## 6. Activation order and owner steps

Nothing in this branch runs by itself. Read `infra/drafts/ACTIVATION.md` for the order; in short: merge this branch and REPO02 and run the tests;
do the settings below that protect `main`; copy `ci.yml` and read the first run; copy `pages.yml` (a failing CI now blocks the deploy) together with
diff B; copy `security.yml`, `release.yml` and `rollback.yml` one at a time with diffs C and D; write the base image digest before copying the
Dockerfile. `VERIFIED` below means that the console path was read in GitHub's documentation (the status column of the plan's owner checklist,
AP01, or a page read on 2026-12-23); `UNVERIFIED` means it was not read, so look at the console and correct the list; `n/a` marks a step that is
not a console click.

| No. | Id | Step | Status |
| --- | --- | --- | --- |
| 1 | OS-052 | Turn on two-factor authentication with an authenticator app and save the recovery codes | VERIFIED |
| 2 | ENG-003 | Create a separate identity for agents: a machine user or a GitHub App that can push branches and open pull requests but cannot push main, edit rulesets, read secrets or change settings | UNVERIFIED |
| 3 | OS-053 | Enable secret scanning push protection | VERIFIED |
| 4 | OS-054 | Enable Dependabot alerts | VERIFIED |
| 5 | OS-055 | Enable Dependabot version updates; merge .github/dependabot.yml (this work adds it) | VERIFIED |
| 6 | OS-056 | After the first Dependabot run, check that the pip ecosystem reads requirements.txt and says nothing about the .lock files | UNVERIFIED |
| 7 | ENG-003 | Enable private vulnerability reporting, then replace the PLACEHOLDER route in SECURITY.md | UNVERIFIED |
| 8 | OS-058 | Create a branch ruleset for main: pull request required, status check required, linear history | VERIFIED |
| 9 | OS-059 | Add rules that block force pushes and branch deletion to the same ruleset | UNVERIFIED |
| 10 | ENG-003 | Switch on required review from Code Owners in the ruleset, and keep CODEOWNERS in the repository | UNVERIFIED |
| 11 | OS-060 | Set the default GITHUB_TOKEN permission to read-only; let each workflow ask for more | UNVERIFIED |
| 12 | OS-057 | Confirm that the Pages source is GitHub Actions | VERIFIED |
| 13 | OS-062 | Check the github-pages environment; add required reviewers or a branch rule if wanted; create a production environment later | VERIFIED |
| 14 | OS-061 | Create no Actions secret for these drafts: they use only the job token. Create a secret only when a later workflow needs one, typed by the owner | VERIFIED |
| 15 | OS-063 | Do not create a personal access token for workflows; if an outside tool must push, use a fine-grained token for one repository with a short expiry | VERIFIED |
| 16 | ENG-004 | Copy the workflow drafts from infra/drafts/ into .github/workflows/ in the order of infra/drafts/ACTIVATION.md, one pull request each | n/a |
| 17 | ENG-004 | Read the commit SHA of any action that still carries the marker PIN_BY_SHA_OWNER_STEP, and the digest of the base image (marker PIN_BY_DIGEST_OWNER_STEP) | n/a |
| 18 | ENG-004 | After the pages draft is active, update docs/RELEASING.md, the Known limitations line of CHANGELOG.md and the test that pins them | n/a |
| 19 | ENG-006 | Decide whether to accept the licence terms of the gitleaks GitHub Action (this work does not use it) | n/a |
| 20 | ENG-006 | On the first run of the security workflow, confirm that CodeQL and dependency review work for this repository | UNVERIFIED |
| 21 | OS-064 | Create the first release tag yourself, on a commit that passed CI; read and publish the draft release that the release workflow makes | VERIFIED |
| 22 | OS-065 | Know the limits of scheduled workflows before relying on the weekly security run | n/a |
| 23 | OS-068 | Do not enter a custom domain in Pages until the domain is owned, its DNS is live and the TXT verification is done | VERIFIED |

Also before the first activation: merge REPO02 first (the CI draft checks `web/js/roadmap.js`). After the first activation: regenerate the lock
files each month; replace the base image tag with a digest; read the first run of each workflow and widen a permission only for a reason that is
written in the pull request.

## 7. Decisions, deviations, guesses and what was read

Decisions and deviations:

* The agent pull request template is `.github/PULL_REQUEST_TEMPLATE/agent_pull_request.md` (a folder template), not
  `.github/PULL_REQUEST_TEMPLATE.md`: the base already has `.github/pull_request_template.md`, and two files whose names differ only in case would
  collide on a case-insensitive file system. An agent selects it with `?template=agent_pull_request.md` on the compare URL (GitHub's query
  parameter for folder templates, from general knowledge: UNVERIFIED). Its fields follow ENG01 section 5: task id, specification section, files
  touched, tests run, review tier, second review, open questions.
* CODEOWNERS lists exactly the owner-only paths of ENG01 section 5 (`/.github/workflows/**`, `/db/migrations/**`, `/web/**`, `/web/data/**`,
  `/CODEOWNERS`) with the repository owner's public handle (taken from the repository URL) and has no catch-all line. If the repository moves to an
  organization, change the handle in that one file; the guard test then still checks the path list.
* Pins: eleven actions are pinned by full commit SHA (twelve rows below, because the CodeQL `init` and `analyze` entries share one repository).
  The five that IMP09 adds (upload-artifact, download-artifact, CodeQL, attest, dependency review) were each read in both directions on
  2026-12-23: the SHA exists in the action's own repository and the version tag resolves to the same SHA. The six that the active workflows
  already use keep the pins and the major-version comments they have (checkout v4, setup-python v5, setup-node v4, configure-pages v5,
  upload-pages-artifact v3, deploy-pages v4). Each of those six commits was confirmed to exist in its repository on 2026-12-23 (commit dates between
  2024-02 and 2026-07); which release each one equals was not looked up. Newer majors exist (checkout v7.0.1, setup-python v7.1.0, setup-node
  v7.2.0, configure-pages v6.0.0, upload-pages-artifact v5.0.1, deploy-pages v5.0.1), and Dependabot will propose them. No
  `PIN_BY_SHA_OWNER_STEP` marker remains.
* The release draft uses `actions/attest`, not `actions/attest-build-provenance`: the README of the latter says that it is now a wrapper and that
  new workflows should use `actions/attest`. Both READMEs were read. Attestations work in public repositories on all current plans and in private
  or internal ones only on GitHub Enterprise Cloud; the repository's visibility was not checked here.
* The `gitleaks` GitHub Action is not used: its current release carries a licence that needs a key for organizations (read on 2026-12-23).
  The repository's own scanner (`tests/guards/secret_scan.py`, run as a test and in a job of the security draft) covers the repository and its
  history; GitHub push protection (owner step 3) covers the push.
* `pip-audit` and the SBOM writer run from `infra/requirements-ci-tools.lock` in an isolated environment, not through a third-party action, so that
  every tool version is one hash-pinned line. The SBOM command is `cyclonedx-py requirements requirements.lock --pyproject pyproject.toml --of JSON
  --sv 1.6 --output-reproducible` (run twice: identical output; 15 components).
* `SECURITY.md` and `CODEOWNERS` are the drafts that owner step OS-067 asks for; the owner merges them. The existing `hf-space.yml` and its
  `HF_TOKEN` secret are not touched (REPO02 only sets its permissions); the guards give that file only the light rules because it uses a secret
  other than the job token.
* `ubuntu-latest` stays, as in the active workflows. A pinned runner label is an owner choice (which labels exist was not read).
* The release draft creates a draft release only: `gh release create --draft --verify-tag`, plus `--prerelease` for tags that start with `v0.`
  (all three flags exist in `gh` 2.89.0, checked with its own help; the runner's version was not read). A tag that does not equal the version in
  `pyproject.toml`, or a missing or unreleased `CHANGELOG.md` section, stops the build job.
* The smoke check after a deploy fetches the live page and the compact index with retries. If it fails, the deployment has already happened: use the
  rollback workflow, or push a fix.

Guesses to check on the first run (each is written in the draft as a least-privilege or default choice, not as a fact):

1. `pages: read` in the build jobs of `pages.yml` and `rollback.yml`. Read: the pinned `configure-pages` only calls the Pages "get site" API unless
   its `enablement` input is true (it is not), and that input needs a token other than the job token. Not read: whether a job token with `pages: read`
   may make that call. GitHub's starter workflow for Pages grants `pages: write` for the whole workflow. If "Configure Pages" fails with a 403, give
   the build job `pages: write` and change the assertion in `test_pages_draft_deploys_only_after_ci_and_build` that forbids it there.
2. CodeQL and dependency review. The starter workflow for CodeQL asks for `security-events: write` always and for `actions: read` and
   `contents: read` only in private repositories; the draft has `contents: read` and `security-events: write`. If the repository is private, add
   `actions: read`. That CodeQL and dependency review are free for this repository, and how dependency review treats files that end in `.lock`,
   are UNVERIFIED. The input `fail-on-severity: high` exists at the pinned commit (its `action.yml`, read).
3. The publish job of the release draft has `contents: write`, `id-token: write` and `attestations: write`. The attestation action's README also
   lists `artifact-metadata: write`, for storage records, which need `push-to-registry: true`; that is not used here, so it should not be needed
   (UNVERIFIED). Add it only if the step fails and says so.
4. Reusable workflow. `pages.yml` and `release.yml` call `ci.yml` with `uses: ./.github/workflows/ci.yml`. The called workflow's concurrency group
   differs from each caller's group; what happens when two are equal was not read.
5. Dependabot. `github-actions` is VERIFIED (AP01, OS-055). The `pip` and `docker` ecosystem names are from general knowledge (UNVERIFIED).
6. Secret formats. The scanner's token formats were written from general knowledge, not from each vendor's documentation (UNVERIFIED). It is a
   backstop for GitHub push protection, not a replacement.

Pinned actions (every commit was read in its own repository on 2026-12-23; a full version is the tag that resolves to the commit, a bare major is the comment the active workflow already had):

| Action | Version | Commit | Used in |
| --- | --- | --- | --- |
| `actions/attest` | v4.2.2 | `1e69f48acb82d1966a394da916b4c1698aa569d6` | release.yml |
| `actions/checkout` | v4 (kept from the active workflow) | `11d5960a326750d5838078e36cf38b85af677262` | ci.yml, pages.yml, release.yml, rollback.yml, security.yml |
| `actions/configure-pages` | v5 (kept from the active workflow) | `983d7736d9b0ae728b81ab479565c72886d7745b` | pages.yml, rollback.yml |
| `actions/dependency-review-action` | v5.0.1 | `bbc44d14a204704ccc493733616cd1e93a0321ec` | security.yml |
| `actions/deploy-pages` | v4 (kept from the active workflow) | `d6db90164ac5ed86f2b6aed7e0febac5b3c0c03e` | pages.yml, rollback.yml |
| `actions/download-artifact` | v8.0.2 | `9000827ccba6bdab643e8b6fd33ac0654aef8333` | release.yml |
| `actions/setup-node` | v4 (kept from the active workflow) | `49933ea5288caeca8642d1e84afbd3f7d6820020` | ci.yml |
| `actions/setup-python` | v5 (kept from the active workflow) | `a26af69be951a213d495a4c3e4e4022e16d87065` | ci.yml, pages.yml, release.yml, rollback.yml, security.yml |
| `actions/upload-artifact` | v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | release.yml |
| `actions/upload-pages-artifact` | v3 (kept from the active workflow) | `56afc609e74202658d3ffba0e8f6dda462b719fa` | pages.yml, rollback.yml |
| `github/codeql-action/analyze` | v4.39.7 | `536ab0cf61cdc964bbc218ac93b5274e7c297b2c` | security.yml |
| `github/codeql-action/init` | v4.39.7 | `536ab0cf61cdc964bbc218ac93b5274e7c297b2c` | security.yml |

Also read on 2026-12-23: the `deploy-pages` README at its pinned commit (the deploy job needs at least `pages: write` and `id-token: write`, which
is what the draft grants and the guard asserts), the `configure-pages` source and `action.yml`, the starter workflows for Pages and CodeQL, and the
`action.yml` of `actions/attest` and `actions/dependency-review-action`.

## 8. Not built

* ENG-007 dependency licence scan (the guard test only holds a hook for the licence register).
* ENG-005's path-filtered CI split (the guard tests are built; the workflows run everything).
* ENG-009: environments as code, `.env.example`, Space README templates and Actions environment definitions (only the owner checklist script exists).
* ENG-010 local stack. ENG-011's labeler and pull request checker (the template and the branch naming rule exist).
* README, roadmap page, changelog and the releasing guide: REPO02 owns them; this branch only proposes the diffs of section 3.
* No workflow was run, no tag or release was made, no setting, secret or environment was changed, and nothing was pushed.

## 9. Reproduce

```sh
python3.12 -m venv .venv && . .venv/bin/activate
python -m pip install --require-hashes --no-deps -r requirements-dev.lock
python -m pytest -q                                       # 316 passed on this branch
python -m pytest -q tests/guards                          # 156 passed
ruff check core api scripts tests
python scripts/owner_settings_checklist.py                # the owner steps as text; add --markdown for a table
python tests/guards/secret_scan.py --tree                 # exit 0 when no credential-shaped string is tracked
python tests/guards/secret_scan.py --history              # the same over every commit
```
