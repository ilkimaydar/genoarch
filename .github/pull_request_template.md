## What and why

<!-- One concern per pull request. Link the issue if there is one. -->

## Checks

- [ ] `make check` passes (ruff, node --check, pytest), or the three commands in CONTRIBUTING.md were run
- [ ] No change to `web/data/index.json.gz`, calibration numbers or evaluation summaries, unless this pull request is about them and says so
- [ ] Every number or statement about the method is traceable to a committed file (name the file)
- [ ] The research-use-only statement and the licence texts are unchanged, or the change is explained
- [ ] No patient data, secrets or personal data in the diff
- [ ] If `web/` changed: `python scripts/build_static.py` ran and `git status` shows only intended changes
