# Data card

## Sources

| File | Release | Bytes | sha256 | Public source |
| --- | --- | --- | --- | --- |
| `hp.json` | HPO 2026-09-01 | 21,915,519 | `a7b3a012e7b4007a35a7cf8da35f2373b54cc16907f80d13d62470d31f833501` | github.com/obophenotype/human-phenotype-ontology/releases/download/v2026-09-01/hp.json |
| `hp.obo` | HPO 2026-09-01 | 10,863,613 | `93dace952fcb3ec4728818857f6ba76bc2d5312f4d83266519b8694b8e798f22` | same release, `hp.obo` |
| `phenotype.hpoa` | annotations 2026-09-02 | 35,816,037 | `e89aa39c8f97bf5a52c5d160f9250a603681d630ade8ec2679d84ac5aece1f72` | same release, `phenotype.hpoa` |
| `genes_to_disease.txt` | 2026-09-01 release | 1,492,039 | `7937a1b92779dc8614e39ace623b443c7c71dd15e4de11d5e52b14e331ab5978` | same release |
| `genes_to_phenotype.txt` | 2026-09-01 release | 20,821,704 | `507a17bff9c49e6329fbd88b1f91734fa7e9fdea5c06304044c0892eb6ab248c` | same release |
| `all_phenopackets.zip` | Phenopacket Store 0.1.27 | 19,431,098 | `d0c70005bb09b87035087516252b6b539fbc0415be7c664b73c9cde7eedf205a` | github.com/monarch-initiative/phenopacket-store/releases/download/0.1.27/all_phenopackets.zip |

The full release files are not redistributed in this repository; `scripts/fetch_data.sh` downloads and verifies them.

## Processing into the index

* Terms: the Phenotypic abnormality subtree (HP:0000118 and descendants): 19,178 of 19,894 current terms.
  Labels, synonyms and `is_a` links are copied unchanged. 588 obsolete terms map to their replacements and
  alternative ids map to current terms.
* Disease annotations: `phenotype.hpoa` has 286,651 rows. Rows with qualifier NOT are excluded from the
  positive profile. 17,736 disease-term pairs fall outside the Phenotypic abnormality subtree (aspects I
  8,978, C 8,557, H 124, M 77: inheritance, clinical course, past history, modifiers) and are not used for
  similarity. Several frequency observations of one
  pair are pooled (all fractions: sum of numerators / sum of denominators; otherwise the maximum; HPO frequency
  terms use class midpoints). 3,018 pairs with pooled frequency 0 are dropped. Unknown frequency is stored as
  unknown and read as 0.5 where a frequency is needed.
* Result: 12,865 diseases (8,463 OMIM, 4,355 Orphanet, 47 DECIPHER) with 264,562 annotations.
* Information content: IC(t) = ln(N / n_t), N = 12,865, n_t = diseases annotated to t or a descendant;
  rounded to 1e-6.
* Genes: `genes_to_disease.txt` links of 5,550 genes; 5,268 genes keep at least one link to an annotated
  disease (3,441 links point to diseases without phenotype annotations). Association types: OMIM links are
  MENDELIAN or POLYGENIC; Orphanet links are UNKNOWN in this release.
* Gene phenotype profiles are derived as the union of each gene's disease annotations. They equal the
  `genes_to_phenotype.txt` profile for 4,381 of 5,268 genes. For the other 887 genes the file has extra terms and
  no gene has union terms missing from it; the extra rows are 1,930 rows whose disease-term pair has pooled
  frequency 0 and 131 rows whose pair is NOT-qualified in `phenotype.hpoa`, both excluded from the index on purpose.
* Genes: 4,972 have at least one OMIM link; 296 are linked only through Orphanet.

Logs: [evaluation/stats.json](evaluation/stats.json) (from `scripts/index_stats.py`) and
[evaluation/index_build_report.json](evaluation/index_build_report.json) (from `scripts/build_index.py --report`) for the
values above (see [evaluation/README.md](evaluation/README.md)); index file sha256 `9ff8cc6bf2fa9d8bd64a65e56aecf49e15ca48e7d3eb10f1e20bd88c53aade02`.

## Result object and provenance

The page builds one result object per analysis: what `Engine.analyze` returns (the Python engine returns the same keys) and, added by the page and never
by the engine, `provenance` and `input` (what was entered, including each identifier as typed and as resolved). The export puts them first.

### Provenance block

Every value is read when the block is made, from the files the page loaded: the metadata of the index (`meta` in `data/index.json.gz`, written by
`scripts/build_index.py`) and `data/calibration.json`. A value those files do not hold is the literal string `unknown`. Nothing is estimated, no clock is
read, and the same data and settings give the same block. The block is shown on the page under "Provenance of this result", so a screenshot or a printout
carries it, and it is in the export under `provenance`.

| Key | Holds | Read from |
| --- | --- | --- |
| `tool`, `tool_version` | `genoarch` and the engine version | `ENGINE_VERSION` in `web/js/engine.js` |
| `tool_commit` | `unknown` | the static page has no build stamp (UX01 F36 would add one) |
| `engine` | the engine string, `genoarch-engine 0.1.0` | the engine in use |
| `computed_by` | `browser`, or `server` when the optional API computed the result | the page's mode |
| `hpo_ontology_release`, `hpo_annotation_release` | `2026-09-01`, `2026-09-02` for this build | `meta.ontology_version`, `meta.annotation_header.version` |
| `index_build_date` | `unknown`: the index metadata holds no build date | none; a test fails if a date field ever appears in `meta` |
| `index_counts` | terms, diseases, genes, annotations | `meta.counts` |
| `input_files` | one `{name, sha256, bytes, url}` per HPO file the index was built from, or `unknown` | `meta.inputs` |
| `calibration` | `created_utc`, `version`, `variant`, `engine_version`, `fitted_on`, `fitted_on_cases` | the calibration file (`variant` is named only by the optional strict file) |
| `upstream` | an empty list: reserved for the provenance pins of the stage results a later step computes from; Step 1 has none | none |

The hash of the index file itself is not in its metadata, so it is not in the block; it is given under Processing into the index above. For a result the optional
API computed, the page cannot read the server's files: the release identifiers and counts come from the server's `GET /health` reply, the engine string from
the server's result, and everything else is `unknown`. The page's own index is never described as the server's.

### Data manifest and "Knowledge as of"

`web/data/data_manifest.json` is a read-only record of the one data release a build holds. It lists only what the metadata of `data/index.json.gz` and
`data/calibration.json` already holds, made by the page's own `buildManifest` from the provenance block (`node tests/js/firstuse_check.mjs manifest <spec>`, with a
spec naming the two files; a test regenerates it and compares). Keys: `format` (`genoarch-data-manifest`), `schema_version` (`1.0`), `read_only` (`true`),
`description`, and `releases`, a list with one entry in this version: `knowledge_as_of`, `hpo_ontology_release`, `hpo_annotation_release`, `index_file`,
`index_build_date` (`unknown`: the index metadata holds none), `index_counts`, `sources` (for each HPO input file its `name`, `sha256`, `bytes` and `url`, as the
index metadata records them) and `calibration` (`file`, `created_utc`, `variant`, `fitted_on`, `fitted_on_cases`). A value the metadata does not hold is the string
`unknown`. The hash of the index file itself is not in its own metadata, so the manifest has none; the evaluation record `docs/evaluation/summary.json` gives it for the
committed index. Switching between releases is out of scope: the manifest describes one release and the page holds one.

`Knowledge as of <date>` is shown under the heading of a result, written into the JSON export (`data_notice.knowledge`) and the CSV export (`# knowledge_as_of:`). The
date is the later of the two release dates in the index metadata (`ontology_version` and `annotation_header.version`); for a result a server computed it is the later of
the two dates in the server's `/health` reply; it is `unknown` when none can be read.

### Result file

The export is one JSON object with `format` `genoarch-result` and `schema_version` `1.0` (a string). Its top-level keys, in this order, are the page's own keys
and then the keys of the engine result in the engine's order. The Python engine returns the same engine keys; it has no `format`, `schema_version`,
`provenance`, `data_notice` or `input`.

| Key | Holds |
| --- | --- |
| `format` | `genoarch-result` |
| `schema_version` | `1.0`: additive changes keep the number; a change that removes or renames a key, or changes what one means, gets a new number |
| `engine` | the engine string |
| `status` | `answered`, or `abstained` when the open-world test finds the phenotypes no better than random phenotype sets (a result without the field gets it from the page) |
| `research_use_only` | the research-use-only sentence, as in the method card |
| `provenance` | the block above |
| `data_notice` | the derived-index sentence (`index`), the HPO statement and citation as in NOTICE (`hpo_statement`, `hpo_citation`), and `knowledge`: the sentence `Knowledge as of <date>`, with the date read from the index metadata (see Data manifest below; `unknown` when the metadata holds no date) |
| `input` | each phenotype as entered (`input_id`) and as resolved (`resolved_id`), its role, how many diseases it is annotated to, and the uninformative-term share used |
| `query` | the engine's account of the query: present and absent terms, those used, unresolved entries, warnings |
| `settings` | mode, disease sources, T, absent weight, w, alpha, random patients, whether fitted values were used (`fitted_values`; `calibrated` is its deprecated copy, see below), universe size, ruled-out diseases |
| `diseases` | the ranked diseases with score, probability and null z-score |
| `genes` | the ranked genes with probability |
| `uncertainty` | entropy, margin, the share of probability on diseases with no linked gene, and the open-world test |
| `evidence` | the match evidence of the top diseases |
| `next_phenotypes` | the terms that would most change the ranking, with expected information gain (a research hypothesis, not an examination order) |
| `hypotheses` | gene hypotheses |

#### Deprecated key: `settings.calibrated`

`settings.fitted_values` says whether the fitted values (temperature, absent weight and w) were used as they are, with no override by the user. It replaces
`settings.calibrated`, the earlier name of the same flag. The strict leave-publication-out test shows that the confidence runs too high without the case's
own paper (disease top-1 accuracy 0.232 and gene top-1 accuracy 0.305 with the paper withheld, against 0.613 and 0.658 with it in the index), so a flag named
calibrated could be read as a promise that the evidence does not keep.

For one release both keys are written and always carry the same value: in the result file, in the Python engine result, in the `settings` object of the API
replies and in the `GET /health` reply. After that release `calibrated` is removed; a removed key gets a new `schema_version` (see the table above). Read
`fitted_values` from now on. A result file written before the rename has only `calibrated`, and the page still reads it.

### Files the page makes and reads

All of this happens in the browser; nothing is sent to a server. A file name holds only letters, digits and hyphens before its extension:
`genoarch-results-hpo-<release>.json` or `.csv`, where `<release>` is the HPO ontology release of the provenance block (left out when that is `unknown`). The name holds
no date or time, so the same result gives the same name and the same bytes. Every file carries the research-use-only sentence and the provenance block.

**Download JSON** writes the result file above: the text that "Copy results as JSON" copies.

**Download CSV** writes the ranked tables as one CSV file: UTF-8 without a byte-order mark, lines ending in CRLF, fields quoted as in RFC 4180. It starts with lines that
begin with `# `, which say what the file is; the table starts at the line that begins with `table,`. Read it with a reader that skips comment lines (for example
`pandas.read_csv(path, comment="#")`). A text cell that a spreadsheet could read as a formula (it starts with `=`, `+`, `-`, `@`, a tab or a carriage return) gets a
leading apostrophe; numbers are written in full and never changed. A spreadsheet that assumes another encoding shows non-ASCII letters wrongly: import the file as UTF-8.

The `# ` lines are one line that describes the file, then `research_use_only` (the sentence), `format`, `schema_version`, `status` (with a `status_note` line when it is `abstained`: the rows are then
candidates listed for completeness, not a top gene or disease), the provenance values `engine`, `tool_version`, `tool_commit`, `computed_by`, `hpo_ontology_release`,
`hpo_annotation_release`, `index_build_date`, `input_file_sha256` (one line per HPO source file, its name and its sha256; `input_files` when they are unknown),
`calibration_created_utc`, `calibration_variant` and `calibration_fitted_on`, then `settings`, `ruled_out_diseases`, `data_notice`, `hpo_statement`, `hpo_citation`,
`knowledge_as_of` (the date alone) and `columns` (a one-line key to the columns).

| Column | Holds |
| --- | --- |
| `table` | `query` (each phenotype as resolved), `gene`, `disease`, `next_phenotype` or `hypothesis` |
| `rank` | position in its table (the order of the phenotype list for `query`) |
| `id` | HPO term (`query`, `next_phenotype`), NCBI Gene id (`gene`) or disease id (`disease`); empty for `hypothesis` |
| `name` | term name, gene symbol or disease name |
| `probability` | model probability of a gene or disease (not a diagnosis) |
| `score` | disease score; the mean matched information content of a gene hypothesis |
| `z_null` | the disease score standardised against the random-patient null; empty when the open-world test is off |
| `linked` | the genes of a disease; the first three diseases of a gene; the diseases a next phenotype supports; the diseases a hypothesis gene is known for |
| `eig_bits` | expected information gain in bits (`next_phenotype` rows) |
| `p_present` | the model probability that the phenotype is present (`next_phenotype` rows) |
| `note` | for `query`: the role (`present` or `absent`), with a note on a replaced identifier or an uninformative term; for `gene`: how many diseases are linked when more than the first three; for `hypothesis`: the number of matching terms |

**Load saved results** reads a file made by Download JSON. The file must be JSON of at most 5 MB with `format` `genoarch-result` and a `schema_version` the page lists
(only `1.0`: a later number, a number that is not a string and a missing one are refused, not guessed at), at most 300 phenotypes and at most 200 ruled-out
diseases. A file that fails a check is refused with a message and nothing changes. A file with neither `format` nor `schema_version`, such as results copied before
these existed, is refused. What is restored is the phenotype list (as entered, so a replaced identifier stays visible), the settings the page offers (similarity,
disease sources, absent weight, random patients) and the ruled-out diseases the loaded index knows; entries it cannot use are named with the reason. The ranking in the
file is not shown. It is computed again with the data in the page, and the page says whether the new ranking matches the saved one (the same top diseases in the same
order, probabilities equal to 1e-9, the same status) and where the data differ (HPO releases, calibration file, engine, fitted temperature or blend weight).

### Phenotype link

"Make a link to this list" writes `#analyze?v=1&present=HP:0001166,HP:0001083&absent=HP:0001250` after the page address: the identifiers as entered, comma separated,
and nothing else (no settings, no results). A browser does not send the part after `#` to a server, so the list is not sent anywhere when a link is made or opened;
anyone who gets the link can read it, and browser history keeps it. No link is made until the button is pressed. A link with another `v`, a broken `%` escape, more than
300 entries or no usable phenotype is refused with a message, and the page keeps its own list.

## Evaluation data

Phenopacket Store 0.1.27: 10,377 phenopackets. Present terms are features without `excluded`; absent terms are
features with `excluded: true`; the truth disease is the interpretation's diagnosis; the truth gene is the
gene symbol of the genomic interpretation. 29 cases have a disease id that is not annotated in this HPO release
and 3 have no usable present term; 10,345 cases remain. Split by disease id (sha256 of the id, first 8 hex digits,
modulo 10 below 3 = calibration): 3,619 calibration cases, 6,726 test cases from 537 diseases. These are solved
phenopacket cases used as a retrospective proxy for undiagnosed cases; no open cohort of truly undiagnosed patients
is available to us.

## Known biases

* Annotation depth varies by disease and source (median 12 annotations for OMIM entries, 22 for Orphanet).
* Phenopacket Store over-represents some genes (the largest cohort has 462 cases) and holds published, solved
  cases.
* Source-publication overlap: for 5,346 of the 6,726 test cases (79.5%) and 2,368 of the 3,619 calibration cases (65.4%)
  the case's own source paper is cited by the annotation rows of the case's own disease in the index. The split by disease
  does not remove these rows, so accuracy measured against the full index is inflated. These are lower bounds, because
  46,985 OMIM rows cite no PMID and 115,745 Orphanet rows cite only ORPHA ids. Figures with the case's own paper withheld
  and the list of what was not tested: [EVALUATION.md](EVALUATION.md); see also the Evaluation section of the
  [Model card](MODEL_CARD.md).
* Excluded findings in case reports are often pertinent negatives for the true disease; this is why the fitted
  absent-term weight is 0.

## Licenses and attribution

* HPO: free to use under the terms on https://hpo.jax.org/license (cite the HPO,
  display file versions, do not alter content or relationships; products should state that they use the HPO).
  Genoarch shows the versions in the page footer, on the Method page and in `GET /health`.
* OMIM and Orphanet: identifiers, names and annotations arrive through the HPO files. Their own terms of use
  were not checked for this build (UNVERIFIED); check them before commercial use.
* Phenopacket Store: used for calibration and evaluation only; the repository stores no case records. The
  parity patients list Phenopacket ids and HPO term ids for 16 test cases. Its license was not checked for
  this build (UNVERIFIED).
