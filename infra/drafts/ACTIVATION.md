# Workflow and Dockerfile drafts: how to activate them

Everything here is a complete replacement or a new file. Nothing in `infra/drafts/` runs: GitHub reads workflows only from
`.github/workflows/`. A workflow file is review tier 0, so only the owner copies a draft there. `tests/guards/test_guard_workflows.py`
checks every draft on each test run (valid YAML, permissions, timeouts and a runner on every job, every `uses:` pinned or marked).

| Draft | Becomes | Needs before it works |
| --- | --- | --- |
| `ci.yml` | replaces `.github/workflows/ci.yml` | `requirements-dev.lock`; the scope and release branch merged (it checks `web/js/roadmap.js`) |
| `pages.yml` | replaces `.github/workflows/pages.yml` | `ci.yml` draft active first (it is called by this file); `requirements.lock`; Pages source set to GitHub Actions; the `browser` job (UX03-10) installs Playwright 1.63.0 by version alone: copy `pages.activated.yml` instead, which installs it from `infra/requirements-browser.lock` (section 'Pages gate') |
| `pages.activated.yml` | replaces `.github/workflows/pages.yml` (use it instead of `pages.yml`) | the same as `pages.yml`, plus `infra/requirements-browser.lock`; delete `pages.yml` and this file in the pull request that activates it |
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
7. Delete the repository secret `HF_TOKEN` once the owner has decided to (below, "The repository secret `HF_TOKEN`").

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

## Pages gate (UX03-10, SEC01-002): the owner steps

Today the active `.github/workflows/pages.yml` equals the one on public `main`: a push deploys after `build` alone, without waiting for CI, the
Shield scan or a real-browser test. Nothing in this repository changes that until the owner acts. Neither workflow has run on GitHub here.

1. Read `infra/requirements-browser.lock` (four wheels: Playwright 1.63.0, greenlet, pyee, typing-extensions; hashes computed from the downloaded
   files; scope CPython 3.12, Linux x86_64) and `infra/drafts/pages.activated.yml`. Refresh the lock with the command in its header when the
   Playwright version or the runner changes. The browser binary is not pinned: the job uses the runner's Chrome when present.
2. In a branch, make the `ci.yml` draft active first (table above), then replace the Pages workflow:
   `cp infra/drafts/pages.activated.yml .github/workflows/pages.yml`, delete `infra/drafts/pages.yml` and `infra/drafts/pages.activated.yml`
   in the same commit, and open a pull request that you approve (workflow files are review tier 0).
3. Confirm that the `main` ruleset requires the CI and Shield checks before the first push to `main` (UNVERIFIED here: the settings are not
   readable from this workspace). In GitHub: Settings, Rules, Rulesets, the ruleset that targets `main`, "Require status checks to pass": the list
   must name the CI job (job id `test` in `ci.yml`, which sets no job name) and the Shield job (`Shield`, in `shield.yml`). Copy the exact strings from the
   checks list of a recent pull request. With the GitHub CLI, `gh api repos/OWNER/REPO/rules/branches/main` lists the rules in force for the
   branch (the command is from memory of GitHub's REST documentation and was not run here). If a required check is missing, add it, or accept
   that a push can deploy without it.
4. After the merge, watch the first run of `Deploy static build to GitHub Pages`: the jobs must run in the order `ci`, `browser`, `build`, `deploy`,
   and `deploy` must show as skipped when `browser` fails. To test the gate once without deploying, run the workflow from a scratch branch whose
   `tests/browser/test_step1_browser.py` fails on purpose and check that `build` and `deploy` do not start (if the `github-pages` environment
   limits deployments to `main`, the deploy job is refused there anyway).
5. Record in `CHANGELOG.md` which of the two is now true: the Pages workflow waits for CI and a real-browser test, or the ruleset enforces the checks.

## The repository secret `HF_TOKEN` (owner step; decision 2 of `docs/ARCHITECTURE-HF.md` section 8)

No workflow in this repository or in `infra/drafts/` reads the secret `HF_TOKEN` any more (the Hugging Face Space is converted by hand, and
`tests/core/test_release_hygiene.py` fails if any workflow file in `.github/workflows/` or `infra/drafts/`, the Pages and release workflows included, names it). A secret that nothing reads is a standing risk, so the plan is to delete it
unless the owner wants to keep it for a future promotion job. Only the owner can do this; no agent has the secret or may touch it.

1. Decide: delete, or keep for a promotion job (`docs/ARCHITECTURE-HF.md` section 8, decision 2). If you keep it, write the reason and the job's name in `CHANGELOG.md`.
2. To delete it, in a browser signed in to GitHub as the repository owner: open the repository's page, click the **Settings** tab, and in the left sidebar,
   under the heading **Security**, open **Secrets and variables** and then **Actions**. On that page, under **Repository secrets**, find the row named `HF_TOKEN`, click
   the trash-can (delete) button at the end of that row, and confirm in the dialog that opens. If the secret is also listed under **Environment secrets** of the
   `github-pages` or another environment (Settings, **Environments**, the environment's name), delete that copy there too.
3. Deleting the secret on GitHub does not revoke the token. On the Hugging Face side, the owner may revoke or replace the access token that the secret held (the
   account's token settings; look for the token by the name it was given when it was created). Do this only if no other tool of yours uses it.
4. Check the result: the `HF_TOKEN` row no longer appears under **Repository secrets**, and the next workflow run does not fail on a missing secret (none reads it).

UNVERIFIED: the names and the order of the buttons above are written from memory of GitHub's and Hugging Face's settings pages. They were not tested against the live
pages, because this workspace cannot open them, so compare each name with what the page shows.
