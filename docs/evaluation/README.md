# Evaluation records

Small JSON records that the README, the Model card and the Data card quote. Each file is a byte-for-byte copy of a
file written by one run in the maintainers' working directory (`exp/platform_eval/`, which is not part of this
repository). The copies were made with `cp` and compared by sha256 with the originals.

## Committed files

| File | Written by | Run folder (outside the repository) | Source path in that folder | sha256 | Bytes | Status |
| --- | --- | --- | --- | --- | --- | --- |
| `summary.json` | `scripts/calibrate_evaluate.py` | `run_20261118T224839Z` | `run_20261118T224839Z/summary.json` | `684cd509d12a3137bb5f55ca2a4dde77203d62a7a09f7c21c9b80933cc231da3` | 34,840 | copied unmodified |
| `stats.json` | `scripts/index_stats.py --hpo-dir data/hpo --out stats.json` | `index_stats_20261118T231000Z` | `index_stats_20261118T231000Z/stats.json` | `2dea740f08609ff647acabf20c8b9818e5417e44f552df25b1a706b139d01b4d` | 1,525 | copied unmodified |
| `index_build_report.json` | `scripts/build_index.py --report` | `index_stats_20261118T231000Z` | `index_stats_20261118T231000Z/index_build_report.json` | `aa9aad29b0942ab7e912a4abde400a6a08648d0bfbbdd40c00f44ed3a09aabe6` | 301 | copied unmodified |

* `summary.json` is the evaluation summary of the run `run_20261118T224839Z`. The copy of `calibrate_evaluate.py`
  that the run saved in its folder is byte-identical to `scripts/calibrate_evaluate.py` at commit `79f95db`.
  The run recorded `git_commit_at_run` `abbe4252996427f214e2ddb7ef7a9208c7c8ab97` and used the index file with sha256
  `9ff8cc6bf2fa9d8bd64a65e56aecf49e15ca48e7d3eb10f1e20bd88c53aade02` (see `index.sha256` in the file).
* `stats.json` holds the statistics quoted in `docs/DATA_CARD.md`; `index_build_report.json` holds the size and
  count report of the index build.
* The files record the absolute paths of the machine that produced them (`index.path` and `store.path` in
  `summary.json`, `hpo_dir` in `stats.json`). They are kept unmodified.
* `web/data/calibration.json` (`evaluation.log`), `web/data/method_card.json` (`log`) and
  `web/data/eval_reliability.json` (`source`) name the run folder as `exp/platform_eval/run_20261118T224839Z`. That
  path exists in the maintainers' working directory only; its `summary.json` is the copy in this directory.

## Logs that are not committed

| Log | Used for | Why not here |
| --- | --- | --- |
| `run_20261118T224839Z/test_cases.jsonl` (about 9.9 MB), `open_world_cases.jsonl`, `next_phenotype_sim.jsonl`, `run.log`, `stdout.log` | per-case rows behind `summary.json` | size, or per-case rows not copied |
| `run_20261118T224839Z/parity_patients.json` | the 20 fixed patients of the parity check | not copied |
| `parity_20261118T225909Z/` (`parity_report.json`, `parity_spec.json`, `parity_js.json`, `parity_python.json`) | parity statement in the README | not copied |
| `null_standardization_prototype/` (`output.txt`, `proto_null.py`) | design decision log in `docs/MODEL_CARD.md` (78.7%, 96.7%, 21.3%) | not copied |

Numbers that rest only on these logs (the parity totals, the null-standardisation percentages) cannot be checked from
this repository alone.

## Regenerating

* `make data` downloads the pinned HPO release files and Phenopacket Store 0.1.27 and verifies sha256 (about 110 MB).
* `make calibrate` runs `scripts/calibrate_evaluate.py`; it writes `summary.json`, `test_cases.jsonl`,
  `open_world_cases.jsonl`, `next_phenotype_sim.jsonl`, `run.log` and `parity_patients.json` to `dist/eval/` and
  rewrites `web/data/calibration.json`.
* `make parity` runs `scripts/parity_check.py` on `dist/eval/parity_patients.json` and writes
  `dist/eval/parity/parity_report.json`.
* `python scripts/index_stats.py --hpo-dir data/hpo --out stats.json` writes the statistics file.
