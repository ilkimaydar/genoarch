# Contributing

Genoarch is for research use only: not a medical device, not for diagnosis, treatment or any clinical decision. Contributions are
welcome when they keep that boundary and keep every claim traceable to a file in this repository.

## Before you start

* For anything larger than a fix, open an issue first. There are two forms: a bug report, and a data, claim or literature report.
* Never put patient data, names, dates of birth or other identifiers into an issue, a pull request, a test or a fixture. Use HPO ids
  and synthetic examples only.
* Never commit a token, key, password, e-mail address or institutional proxy address, not even as an example. Write
  `YOUR_TOKEN_HERE` for a placeholder. The guard tests (below) fail on all of these.
* The status of every part of the project (built, specified or planned) is in the README and on the Roadmap page, generated from
  `web/data/roadmap.json`. Only Step 1 is built. A change that moves another item to built needs the code, the tests and an
  explicit edit of `BUILT_IDS` in `tests/core/test_roadmap.py`, so a reviewer sees it.

## Set up and check

```sh
make install                              # pip install -e ".[api,dev]"
make check                                # ruff, node --check, pytest
python scripts/build_static.py && git diff --exit-code -- web/data    # the build must not change committed data
```

If you change `web/data/roadmap.json`, run `make roadmap` and commit the README together with it.

To get exactly the packages CI uses, install from the hash-pinned lock file in a Python 3.12 environment. The command fails if
any package is missing from the lock or has a different hash:

```sh
python3.12 -m venv .venv && . .venv/bin/activate
python -m pip install --require-hashes --no-deps -r requirements-dev.lock
```

The lock files were resolved with Python 3.12 on Linux. The dev lock also installed and passed the whole suite on Python 3.13 when it
was written. It does not list the packages that pytest and anyio add on Windows (colorama) or below Python 3.11 (exceptiongroup, tomli),
so on those systems use `make install` instead.

## Lock files

`requirements.lock` (runtime) and `requirements-dev.lock` (runtime plus tests and linting) pin every package and its hashes.
`infra/requirements-ci-tools.lock` does the same for the tools that the security and release workflow drafts run (pip-audit and
the SBOM writer) in their own environment. Regenerate them with Python 3.12 whenever a requirement changes, and at least once a
month so that security fixes arrive:

```sh
python3.12 -m venv /tmp/lockenv && /tmp/lockenv/bin/python -m pip install pip-tools
/tmp/lockenv/bin/pip-compile --generate-hashes --no-emit-index-url --strip-extras --upgrade --output-file=requirements.lock requirements.txt
/tmp/lockenv/bin/pip-compile --generate-hashes --no-emit-index-url --strip-extras --upgrade --output-file=requirements-dev.lock requirements-dev.txt
/tmp/lockenv/bin/pip-compile --generate-hashes --no-emit-index-url --strip-extras --upgrade --output-file=infra/requirements-ci-tools.lock infra/requirements-ci-tools.in
```

Commit the lock files with the change that needed them. `tests/guards/test_guard_lockfiles.py` fails when a lock file is not fully
pinned, lacks a hash, or no longer satisfies a range in `requirements.txt` or `requirements-dev.txt`. The core package stays
numpy-only; a new runtime dependency is an owner decision (review tier 1).

## Branches, pull requests and review

* Branches are short-lived. People use `owner/slug` or any clear name; agents use `agent/ENG-nnn-slug`, where `ENG-nnn` is the task
  id. Nobody pushes to `main` except the owner, and nobody force-pushes.
* One concern per pull request. People get the default template. An agent opens its pull request with
  `?template=agent_pull_request.md` added to the compare URL, and fills in the task id, the specification section, the files
  touched, the tests run with their counts, the review tier and the open questions.
* A second reviewer (an agent session or a person) reads an agent's pull request before the owner sees it.
* Review tiers (ENG01 section 5). Tier 0 is owner only and is never merged automatically: `.github/workflows/**`,
  `db/migrations/**`, `web/**`, `web/data/**` and `CODEOWNERS` (the rule is in `CODEOWNERS`), plus settings, secrets, billing,
  legal wording, the licence register, calibration and evaluation numbers and golden snapshots. Tier 1 needs a one-page brief for
  the owner (a new stage, a schema or API change, a new runtime dependency). Tier 2 is read by a second agent. Tier 3 (test
  additions, typo fixes, dev-tool patch updates) may merge on green CI with a recorded standing approval.
* A workflow file is tier 0. To change one, put the complete new file in `infra/drafts/` and describe the change; the owner copies
  it into `.github/workflows/` (see `infra/drafts/ACTIVATION.md`). Pin every third-party action by its full commit SHA, with the
  version as a trailing comment, and only with a SHA that was read from the action's own repository. When a SHA has not been
  read, write the version tag and the line `# PIN_BY_SHA_OWNER_STEP`.
* Agents never click through terms, consent or purchase screens, change a ruleset or a required check, approve their own work, or
  use a credential that is not theirs.

## Guard tests

`tests/guards/` holds tests that fail when a repository-wide rule is broken. They need no network and run inside `python -m pytest -q`:

| Guard | Fails when |
| --- | --- |
| `test_guard_no_network.py` | the website or the built site loads or fetches anything from another host (the rules of `tests/core/test_web_static.py`, applied to every page and script, plus forms, meta refresh and base tags) |
| `test_guard_secrets.py` | a tracked file holds a credential-shaped string: a known token prefix, a private key block, a URL with a password, a password-like assignment, or a long high-entropy string. Output is redacted |
| `test_guard_core_imports.py` | a module in `core/` imports anything but the standard library and numpy |
| `test_guard_compile.py` | a tracked Python file does not pass `python -m compileall` |
| `test_guard_identifiers.py` | a tracked file holds an e-mail address or an institutional proxy address |
| `test_guard_lockfiles.py` | a lock file is unpinned, lacks hashes, or disagrees with the requirement files |
| `test_guard_workflows.py` | a workflow draft or `dependabot.yml` is malformed, a job lacks permissions, a timeout or a runner, or an action is neither pinned by SHA nor marked |
| `test_guard_licence_register.py` | `docs/LICENCE_REGISTER.md` exists and is not a current generated file (passes while the file is absent) |

A false positive in the secret guard goes into `tests/guards/secret_allowlist.txt` as a line `path glob | fingerprint | reason`,
with the fingerprint that the failing test prints. Never allow a real credential: revoke it (see `SECURITY.md`). Nothing under
`web/` can be allowed.

## Rules for a change

* One concern per pull request, with a short description of what changed and why.
* Every number or statement about the method must be traceable to a committed file; name the file. A figure that changes is
  recorded in `CHANGELOG.md` under "Numbers that moved".
* Do not change the research-use-only statement or the licence texts without explaining why.
* The website loads nothing from other hosts; a test fails if it does. Interface rules are in `docs/DESIGN.md`.
* If a model wrote a substantial part of a change, say so in the pull request, as the README does.
* Contributions are accepted under the repository's MIT licence ([LICENSE](LICENSE)).

Releases follow [docs/RELEASING.md](docs/RELEASING.md).

## Commit messages

A commit message must not hold a link to a coding-tool session or a session id, a co-author or generated-by line that names an AI
coding tool, an e-mail address, a library-proxy host name or a token. A model's part in a change is stated in the pull request (see
the rules above), not in a trailer. Commits that are already public are not rewritten; the check is for new ones. `make hooks`
installs it as a local `commit-msg` hook (a different existing hook is left alone, and `git commit --no-verify` skips the check for one
commit). The hook runs `scripts/check_commit_message.py`, which names the line and the kind of each problem and does not print the
text. To check a commit that exists: `git log -1 --format=%B <commit> | python scripts/check_commit_message.py -`.

Reports of security problems follow [SECURITY.md](SECURITY.md), not a public issue.
