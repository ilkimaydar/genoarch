# Genoarch

**Website: [ilkimaydar.github.io/genoarch](https://ilkimaydar.github.io/genoarch/)** · [Hugging Face Space](https://huggingface.co/spaces/ilkimaydar/genoarch) · [Data card](docs/DATA_CARD.md) · [Literature](docs/LITERATURE.md) · [Deploy](docs/DEPLOY.md)

Genoarch ranks candidate diseases and genes for undiagnosed cases from a patient's phenotype terms (Human Phenotype
Ontology, HPO), gives a model confidence for the ranking, flags phenotype sets that match known diseases no better than
random phenotype sets of similar specificity, suggests the next phenotype worth examining, and lists gene-association
hypotheses for follow-up.

**Research use only. Genoarch is not a medical device and must not be used for diagnosis, treatment or any clinical decision.**

## Live

* **Website: [ilkimaydar.github.io/genoarch](https://ilkimaydar.github.io/genoarch/)** (GitHub Pages, redeployed from
  `main` by `.github/workflows/pages.yml` on every push).
* In-browser build (Claude artifact, public link; `dist/genoarch.html` is produced by `python scripts/build_static.py`): https://claude.ai/artifact/5r1wD8Pn2ezzAmgU5BNbsS
* Hugging Face Space: [huggingface.co/spaces/ilkimaydar/genoarch](https://huggingface.co/spaces/ilkimaydar/genoarch)
  (static Space; the files of `dist/hf-space/` were uploaded by hand, see docs/DEPLOY.md; the workflow "Publish static
  build to the Hugging Face Space" stays optional and needs the repository secret `HF_TOKEN`).

## What it does

| Output | How |
| --- | --- |
| Ranked diseases | Resnik best-match average (BMA) between patient terms and HPO disease annotations; asymmetric, symmetric and a blended mode |
| Ranked genes | Gene probability = sum of linked disease probabilities, split across a disease's genes |
| Model confidence | Softmax over diseases with a temperature fitted on a disease-disjoint calibration slice of Phenopacket Store; over-confident when the case's own paper is withheld from the evidence (see Evaluation) |
| Uncertainty | Top-1 probability, top-1 margin, entropy (bits, normalised), probability on diseases without a linked gene |
| Open-world flag | Permutation null (IC-matched random phenotype sets), max-T statistic; abstain when p > 0.05 |
| Next phenotypes | Expected information gain over the current disease posterior |
| Gene hypotheses | Genes outside the top diseases that share specific (high-IC) phenotypes with the patient, with the evidence terms |
| Evidence | Per disease: patient term, closest annotation, most informative shared ancestor, IC, annotated frequency |

The same engine exists twice: `core/genoarch_core/engine.py` (Python, numpy only) and `web/js/engine.js`
(browser). They produce the same ranking for the same input; see Parity below.

## Quickstart

Open the single-file build: `make static`, then open `dist/genoarch.html` in a browser. Nothing is uploaded; the
analysis runs in the page.

Python and API:

```sh
make install          # pip install -e ".[api,dev]"
make test             # pytest: core, API, JS parity on the mini fixture
make serve            # API + web app at http://127.0.0.1:8000 (OpenAPI docs at /docs)
```

```python
import json, sys
sys.path.insert(0, "core")
from genoarch_core.engine import Engine
from genoarch_core.index_io import read_index

engine = Engine(read_index("web/data/index.json.gz"), json.load(open("web/data/calibration.json")))
result = engine.analyze(["HP:0001166", "HP:0001083", "HP:0002616"], absent=[])
print(result["genes"][0]["symbol"], result["uncertainty"]["open_world"]["abstain"])
```

Docker (one image: FastAPI serving the API and `web/`):

```sh
docker compose up --build   # http://127.0.0.1:8000
```

Rebuild data, index and calibration from the public releases:

```sh
make data       # HPO v2026-09-01 and Phenopacket Store 0.1.27 from GitHub releases, sha256-verified
make index      # web/data/index.json.gz
make calibrate  # web/data/calibration.json + evaluation logs
make parity     # JS vs Python on the 20 fixed patients
make static     # dist/site, dist/hf-space, dist/genoarch.html
```

## Literature

The website has a Literature page (route `#literature`) with published work on phenotype-driven diagnosis of undiagnosed
disease. The same records are listed by topic in [docs/LITERATURE.md](docs/LITERATURE.md); both are generated from
`web/data/literature.json`. Inclusion is not endorsement. To rebuild from a record file in the schema of
`scripts/validate_literature.py`:

```sh
python scripts/validate_literature.py records.tsv
python scripts/build_literature_json.py records.tsv --second-pass   # web/data/literature.json; omit the flag without a second pass
python scripts/build_literature_md.py                               # docs/LITERATURE.md
```

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | status, data versions, defaults |
| GET | `/hpo/search?q=` | term search by label, synonym or id |
| POST | `/rank` | diseases, genes, uncertainty, open-world test, evidence |
| POST | `/next-phenotypes` | next-best phenotypes by expected information gain |
| POST | `/hypotheses` | gene-association hypotheses |
| POST | `/analyze` | all of the above in one call |
| GET | `/method` | method card |

## Architecture

```
HPO release files ──> scripts/build_index.py ──> web/data/index.json.gz (1.45 MB gzip)
                                                     │
Phenopacket Store ──> scripts/calibrate_evaluate.py ─┼─> web/data/calibration.json (beta, w, T)
                                                     │
                 core/genoarch_core (Python) <───────┼───────> web/js/engine.js (browser)
                          │                                         │
                 api/genoarch_api (FastAPI)                 web/ (static app, works with no backend)
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Deployment, including Cloudflare in front of genoarch.ai:
[docs/DEPLOY.md](docs/DEPLOY.md). Data: [docs/DATA_CARD.md](docs/DATA_CARD.md). Model and evaluation:
[docs/MODEL_CARD.md](docs/MODEL_CARD.md). Literature: [docs/LITERATURE.md](docs/LITERATURE.md). Interface rules: [docs/DESIGN.md](docs/DESIGN.md).

## Data versions

* HPO ontology release 2026-09-01 and annotation release 2026-09-02 (hpo.jax.org; files from the
  `obophenotype/human-phenotype-ontology` GitHub release `v2026-09-01`, sha256 in docs/DATA_CARD.md)
* Index content: 19,178 phenotype terms (Phenotypic abnormality subtree), 12,865 diseases (8,463 OMIM,
  4,355 Orphanet, 47 DECIPHER), 5,268 genes, 264,562 disease-phenotype annotations
* Phenopacket Store 0.1.27 (10,377 phenopackets) for calibration and evaluation only; no case data is in the index

## Evaluation (test slice)

**The headline figures were measured with the case's own paper in the index (inflated by source-publication overlap).**
For 5,346 of the 6,726 test cases (79.5%) the case's own source paper is cited by the annotation rows of the case's own
disease, and the disease-disjoint split does not remove those rows from the index. With that paper withheld from the
evidence (strict leave-publication-out), disease top-1 is 0.232 (95% CI 0.175-0.284) and gene top-1 is 0.305
(0.244-0.360); for papers published in 2020 or later they are 0.14 (0.08-0.21) and 0.18 (0.12-0.25). Method, all tables and
what was not tested: [docs/EVALUATION.md](docs/EVALUATION.md).

Disease-disjoint split of Phenopacket Store 0.1.27: calibration slice 3,619 cases; test slice 6,726 cases from
537 diseases. Default configuration (blended mode, OMIM + Orphanet + DECIPHER). Intervals are 95% cluster-bootstrap
intervals over the 537 test diseases; the open-world rows use Wilson intervals:

| Metric | Case's own paper in the index (reported; inflated by source-publication overlap) | Case's own paper withheld (strict leave-publication-out) |
| --- | --- | --- |
| Gene top-1 | 0.658 (0.609-0.707) | 0.305 (0.244-0.360) |
| Gene top-3 | 0.737 (0.688-0.785) | 0.392 (0.326-0.453) |
| Gene top-10 | 0.818 (0.775-0.859) | 0.489 (0.424-0.549) |
| Disease top-1 | 0.613 (0.557-0.667) | 0.232 (0.175-0.284) |
| Disease top-10 | 0.764 (0.709-0.815) | 0.393 (0.324-0.453) |
| Expected calibration error (15 bins) at the reported temperature 0.1736 | 0.119 (0.087-0.152) | 0.090 (0.065-0.126) |
| Expected calibration error before temperature scaling | 0.609 | not measured |
| Open-world test: abstain rate on 200 test cases | 0.245 (0.191-0.309) | 0.300 (0.241-0.367) |
| Open-world test: abstain rate on random phenotype sets (200 cases) | 0.960 | not measured |

At the reported temperature the strict posteriors are over-confident (mean top-1 confidence 0.318 against disease top-1
accuracy 0.232), while the full-index posteriors are under-confident (0.501 against 0.613). Refitting the temperature on
the calibration slice under the same removal gives 0.2478; this site still uses 0.1736. The open-world test asks whether a
phenotype set resembles any disease more than random sets do, not whether the right disease is present, so it does not
register the loss; in the second column, 43 of the 200 cases have their disease removed from the index.

The point values of the first column come from the logged run `run_20261118T224839Z`; its summary is committed as
[docs/evaluation/summary.json](docs/evaluation/summary.json) and [docs/evaluation/README.md](docs/evaluation/README.md)
lists which logs are and are not in the repository. All intervals and the second column come from experiment E0b, an
internal analysis that has not been peer reviewed and whose scripts and per-case results are not in this repository
([docs/EVALUATION.md](docs/EVALUATION.md) lists its sources). The strict figures can still be optimistic for cases not yet
published. The evaluation uses solved phenopacket cases
(Phenopacket Store 0.1.27) as a retrospective proxy for undiagnosed cases; no open cohort of truly undiagnosed patients is
available to us, so none of the figures above is a measurement on undiagnosed patients: they describe solved, published
cases. Expect lower accuracy on undiagnosed cohorts.

## Parity (Python vs JavaScript)

On 20 fixed patients (16 Phenopacket Store test cases and 4 edge cases), all 20 full analysis outputs match:
10,575 of 10,852 floating-point values are bit-identical, the largest difference is 8.9e-16 (posterior
exponentials), and every ranking-defining value (scores, null statistics) is bit-identical. The parity report is
not committed; see [docs/evaluation/README.md](docs/evaluation/README.md), and `make calibrate parity` writes a new
one to `dist/eval/parity/parity_report.json`.

## Limits

* Phenotype-only ranking; no variant, inheritance or segregation input in this version.
* Accuracy and calibration are bounded by HPO annotation coverage and by how cases were phenotyped.
* The reported accuracy was measured with the case's own source paper in the index (inflated by source-publication
  overlap): under two-fifths of the reported disease top-1 and under half of the reported gene top-1 remain when that paper
  is withheld (see Evaluation).
* Absent phenotypes are accepted and used for suggestions, but their ranking weight was fitted to 0 on the
  calibration slice (penalising them lowered accuracy there); users can override it.
* The open-world test rarely detects a missing disease when similar diseases exist (abstain 0.285 after removing
  all diseases of the causal gene vs 0.245 with them).
* OMIM and Orphanet entries for the same condition are not merged.

## License

Code: MIT ([LICENSE](LICENSE)). Data: this product uses the Human Phenotype Ontology (hpo.jax.org). The
index in `web/data/` is derived from the HPO files, not a copy of them; the processing steps are listed in
docs/DATA_CARD.md. The HPO versions are displayed; cite the HPO as the HPO project asks. OMIM and Orphanet content
reaches Genoarch through the HPO annotation files; check their own terms before any commercial use (not verified
here). Third-party components, sources and terms are listed in [NOTICE](NOTICE); the MIT licence covers the code
only. Typefaces: IBM Plex Sans and IBM Plex Mono, SIL Open Font License 1.1 (`web/fonts/OFL.txt`), served from this
repository; the page loads no third-party resources.

## AI-use disclosure

The code, documentation and evaluation scripts were written with assistance from an AI model (Anthropic Claude)
under the direction of the project owner. Every reported number comes from a logged run.
