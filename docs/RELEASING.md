# Releasing Genoarch

How a version of Genoarch is checked, labelled and published. Genoarch is for research use only: a release is a labelled snapshot
of the code and data, not a clinical validation, and the release notes must say so.

## Who does what

* The project owner approves every push to `main` and creates every tag and GitHub Release. No workflow, script or agent tags,
  pushes or publishes on its own. Nobody force-pushes.
* Contributors and agents prepare a branch, run the checks below and hand over the commits. The owner decides.
* Nothing in a release step publishes to Hugging Face. The Space is not a copy of the website (docs/ARCHITECTURE-HF.md).

## Versioning

Versions follow [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html). The first proposed release is 0.1.0. No tag or
GitHub Release exists yet.

| Change | Bump |
| --- | --- |
| An incompatible change to an API route, a response field, the schema of a JSON data file or the meaning of an output | MAJOR; before 1.0.0 it may come in a MINOR release, and the changelog says so |
| A roadmap item that moves from specified to built; a new route, field or page; a new HPO or Phenopacket Store release that changes any ranking | MINOR |
| A fix that leaves results unchanged; wording; documentation; a dependency pin | PATCH |

1.0.0 is reserved for the first stability promise on the API. A change to any figure in the evidence tables is listed under
"Numbers that moved" in the changelog and in the release notes.

The version number is kept in these places, and `tests/core/test_release_hygiene.py` fails when they disagree:

* `pyproject.toml` (`version`)
* `core/genoarch_core/engine.py` and `web/js/engine.js` (`ENGINE_VERSION`)
* `web/index.html` (the footer text before the page replaces it with the engine's value)
* `docker-compose.yml` and the `docker-build` and `docker-run` targets of the `Makefile` (image tag)
* `CITATION.cff` (`version`)
* `CHANGELOG.md` (the newest version heading)
* `docs/MODEL_CARD.md` (title)

## Before the tag

Work on a branch. Run every command from the repository root.

1. The `[Unreleased]` section of `CHANGELOG.md` has an honest entry for every user-visible change, and a "Numbers that moved"
   entry for every figure that changed. Say what is not done as plainly as what is.
2. `python scripts/build_roadmap_md.py --check` passes. `web/data/roadmap.json` is a dated snapshot (`as_of`) of the project's
   planning files, which change faster than this repository: re-read them, update the rows (status, release target, specification
   file, task count) and the date, run `make roadmap` and commit both files. Only Step 1 may be marked built, and only for what
   runs; a test enforces the rest.
3. `make check` passes: ruff, `node --check` on the scripts, and pytest, which includes the test that fails when the website loads
   anything from another host.
4. `python scripts/build_static.py` runs, and `git diff --exit-code -- web/data` shows no change (the build must not alter
   committed data).
5. Serve `dist/site/` locally (`python -m http.server --directory dist/site 8080`), open the Analyze and Roadmap pages, and read
   the browser's network panel: every request is same-origin.
6. Change the version everywhere listed above.
7. In `CHANGELOG.md`, rename `[Unreleased]` to `[X.Y.Z] - YYYY-MM-DD`, add a new empty `[Unreleased]` above it, and add the compare
   links at the bottom of the file.
8. Commit these changes alone with the message `Release X.Y.Z`.

## Push, tag, release, deploy

1. Push the branch and read the CI result for that commit. The Pages workflow does not wait for CI, so do not push to `main` on a
   red or missing result.
2. The owner pushes to `main`. `.github/workflows/pages.yml` runs on every push to `main` and on manual dispatch, builds
   `dist/site` and deploys it to GitHub Pages. Watch the run, then open the site and check the footer version and the Roadmap page.
3. The owner tags the pushed commit: `git tag -a vX.Y.Z -m "Genoarch X.Y.Z"`, then `git push origin vX.Y.Z`.
4. The owner creates the GitHub Release from the tag. Title: `Genoarch X.Y.Z`. Notes: the research-use-only sentence first, then
   the changelog section for the version, including "Numbers that moved" and "Known limitations". Mark releases below 1.0.0 as
   pre-releases. Optionally attach `dist/genoarch.html` and its SHA-256.
5. Optional: if the owner connects an archive service, it can mint a DOI for each GitHub Release. Put the DOI in `CITATION.cff`
   in the commit after the release; never invent one beforehand.

## Rolling back

Never move or delete a published tag. To undo a bad release, revert the commit on `main` (`git revert`, then push) so that Pages
redeploys, publish the next patch version, and edit the old GitHub Release to say that it is superseded and why.

## Moving to a custom domain

No custom domain is set. Set one only after it is registered and its DNS records point at GitHub Pages: while a custom domain is
set, the `github.io` address redirects to it, so a domain that does not resolve takes the site down (see docs/DEPLOY.md).
The pages use relative links and work under any path. When the address changes, update every file that contains the old public
address or the planned brand domain, and no other:

* `README.md`
* `CITATION.cff`
* `docs/DEPLOY.md`
* `pyproject.toml` (Homepage)
* `scripts/build_static.py` (`SITE_URL`, used for the Roadmap links of the single-file page)
* `web/index.html` (About, Contact)
* `web/sitemap.xml`

`tests/core/test_release_hygiene.py` fails when a file outside this list starts to contain either address, so the list stays true.
