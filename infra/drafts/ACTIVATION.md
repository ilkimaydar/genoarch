# Workflow and Dockerfile drafts: how to activate them

Everything here is a complete replacement or a new file. Nothing in `infra/drafts/` runs: GitHub reads workflows only from
`.github/workflows/`. A workflow file is review tier 0, so only the owner copies a draft there. `tests/guards/test_guard_workflows.py`
checks every draft on each test run (valid YAML, permissions, timeouts and a runner on every job, every `uses:` pinned or marked).

| Draft | Becomes | Needs before it works |
| --- | --- | --- |
| `ci.yml` | replaces `.github/workflows/ci.yml` | `requirements-dev.lock`; the scope and release branch merged (it checks `web/js/roadmap.js`) |
| `pages.yml` | replaces `.github/workflows/pages.yml` | `ci.yml` draft active first (it is called by this file); `requirements.lock`; Pages source set to GitHub Actions; the `browser` job (UX03-10) installs Playwright 1.63.0 without hashes: add it to a lock file or accept that first |
| `security.yml` | new `.github/workflows/security.yml` | `infra/requirements-ci-tools.lock`; `tests/guards/secret_scan.py`; dependency graph on |
| `release.yml` | new `.github/workflows/release.yml` | `ci.yml` draft active; `CHANGELOG.md` with a dated section for the tag (from the release hygiene branch) |
| `rollback.yml` | new `.github/workflows/rollback.yml` | the `github-pages` environment; at least one release tag |
| `Dockerfile` | replaces the root `Dockerfile` | `requirements.lock`; the digest owner step below |

## Order

1. Merge this branch and the scope and release branch. Run `python -m pytest -q`; the guard tests must pass.
2. Do the owner settings that protect `main` first: run `python scripts/owner_settings_checklist.py` and work through it (two-factor,
   push protection, branch ruleset, read-only default token, Dependabot, Pages source).
3. Copy `ci.yml`, open a pull request, and read the run. Only then copy `pages.yml`; a failing CI now blocks the deploy.
4. Copy `security.yml`, `release.yml` and `rollback.yml` one at a time, each in its own pull request that the owner approves.
5. After `pages.yml` is active, edit `docs/RELEASING.md` (it says the Pages workflow does not wait for CI), the matching line under
   "Known limitations" in `CHANGELOG.md`, and the test that pins those words. The edits are in `docs/impl/IMP09/PATCH_NOTES.md`.
6. Copy the `Dockerfile` draft after writing the base image digest (below).

## Markers

* `# PIN_BY_SHA_OWNER_STEP` after an action means the commit SHA of that version tag was not read when the draft was written. Read it
  from the action's repository, replace the tag with the full 40-character SHA, keep the version as a comment, and delete the marker.
  No draft carries this marker now: every action is pinned, and each SHA was read from the action's repository on 2026-12-23.
* `# PIN_BY_DIGEST_OWNER_STEP` in the `Dockerfile` draft means the base image is still a tag.
* The six actions that the active workflows already use keep the pins the active files carry (checkout v4, setup-python v5,
  setup-node v4, configure-pages v6.0.0, upload-pages-artifact v5.0.1, deploy-pages v5.0.1). The three Pages pins follow the
  public `main` branch, whose `pages.yml` was bumped to them after these drafts were written (INT04 merge); no draft or
  workflow was run, so the bump is untested here. Dependabot proposes later versions.

## After activation

* A job that fails on its first run is information, not a reason to remove its permission block: widen one permission at a time and say
  why in the pull request. Two guesses are recorded in `PATCH_NOTES.md` (the `pages: read` permission of the build job; the CodeQL
  and dependency-review behavior on this repository).
* The first comment lines of a copied file may stay; they stay true (a file in `infra/drafts/` does nothing).
* Delete a draft in the same pull request that activates it, so that two copies never drift apart. The guard test then checks the
  active file with the same strict rules (while a draft of `ci.yml` or `pages.yml` still exists, the older active file of that
  name gets only the light rules).
