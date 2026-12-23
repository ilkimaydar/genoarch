# Contributing

Genoarch is for research use only: not a medical device, not for diagnosis, treatment or any clinical decision. Contributions are
welcome when they keep that boundary and keep every claim traceable to a file in this repository.

## Before you start

* For anything larger than a fix, open an issue first. There are two forms: a bug report, and a data, claim or literature report.
* Never put patient data, names, dates of birth or other identifiers into an issue, a pull request, a test or a fixture. Use HPO ids
  and synthetic examples only.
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

## Rules for a change

* One concern per pull request, with a short description of what changed and why.
* Every number or statement about the method must be traceable to a committed file; name the file. A figure that changes is
  recorded in `CHANGELOG.md` under "Numbers that moved".
* Do not change the research-use-only statement or the licence texts without explaining why.
* The website loads nothing from other hosts; a test fails if it does. Interface rules are in `docs/DESIGN.md`.
* If a model wrote a substantial part of a change, say so in the pull request, as the README does.
* Contributions are accepted under the repository's MIT licence ([LICENSE](LICENSE)).

Reports of security problems follow [SECURITY.md](SECURITY.md), not a public issue.
