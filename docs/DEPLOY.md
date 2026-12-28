# Deploying Genoarch

Three targets share one build. The static build needs no server; the Docker image adds the API.

| Target | What runs | Build |
| --- | --- | --- |
| Single file | `dist/genoarch.html` with the index, the literature records and typefaces embedded | `make static` |
| Static host (GitHub Pages, Cloudflare Pages) | `dist/site/` | `make static` |
| Container (Hugging Face Docker Space, any container host) | FastAPI + `web/` | `docker build .` |

## Known behaviour by target (re-read 2026-12-23 against the integration branch `integration-r2-2026-12-23`; sizes measured 2026-11-30 at commit 8da7b0a)

* Server detection is opt-in (UX01 F22). The shipped page never asks for the optional API: it requests `health` only when the host
  puts `<meta name="genoarch-server" content="detect">` into the page (the `<head>` of `index.html`). Static hosts (Pages, the single file) ship without the tag, so they see no request for a file that does not exist and the
  browser console shows no failed request. A host that serves the API (the container image, or a `GENOARCH_WEB_DIR` folder you
  copy `web/` into) adds the tag to its copy of `index.html`; the page then requests `health` after the first analysis and shows
  the "Compute with" switch when the reply says `status: ok`. A file opened from disk and the single file with its index inside
  never ask, tag or not. The old guess by host name (github.io, hf.space) was removed: a Docker Space also ends in hf.space.
  Measured earlier with a headless render of the `web/` folder (before this change, with the request): 14 requests and 1.70 MB
  per load, all to the page's own origin. Since then the page also loads `js/progress.js`, `js/a11y.js`, `js/firstuse.js`, `js/worker.js` (when the
  browser starts a worker) and `data/build-info.json`; those were not counted again.
* Build identifier: the footer shows the first 7 characters of the commit the site was built from, read from `data/build-info.json`
  (`{"format": "genoarch-build", "commit": "<hex>"}`) or from an embedded `ga-build` element, and `unknown` when neither exists. The repository
  ships a placeholder, `web/data/build-info.json`, whose commit is `unknown`: a committed file cannot name its own commit, and with it a first load
  draws no 404 (UX04-08; before, every first load logged one HTTP 404 and one console error). The deploy workflow has to write the real identifier over
  the placeholder (proposed in `docs/impl/IMP19/PATCH_NOTES.md`); until it does, the footer says `unknown` and nothing else changes. The static build copies
  the placeholder with the rest of `web/`, so `dist/site` gains one file, `data/build-info.json`, and nothing else in the build output changes.
* Analysis thread: the page runs the index build and the analysis in `js/worker.js` (a Web Worker of the same origin) and falls back to
  the page's own thread when no worker can start. The single-file build does not contain `js/worker.js`, so it runs on the page's own thread
  as before. `scripts/build_static.py` inlines `js/progress.js`, `js/a11y.js` and `js/firstuse.js` into the single file.
* GitHub Pages: `pages.yml` runs on every push to `main` and has no dependency on `ci.yml`, so a push that fails the tests is
  still deployed. A workflow that makes the deploy wait for the CI check is drafted in `docs/impl/IMP19/PATCH_NOTES.md`; copying it
  to `.github/workflows/` is the owner's step. The DOM tests need `jsdom`, which CI does not install, so they are skipped there (see the draft).
* `dist/` is git-ignored and not tracked. Each release build is made with `make static`. `dist/hf-space/` is a legacy artifact: no
  workflow and no step of this guide publishes it (see the Hugging Face section).
* Container: `Dockerfile` uses the tag `python:3.12-slim` and `requirements.txt` uses minimum versions, so two builds on
  different days can differ. No workflow publishes an image; the repository has no tag or release yet (docs/RELEASING.md).
* API service: CORS allows any origin; the application has no authentication and no rate limit (use the edge rules below
  if the service is reachable from outside a trusted network).

## GitHub Pages

1. Repository Settings, Pages: set Source to "GitHub Actions".
2. Push to `main` (or run the workflow by hand). `.github/workflows/pages.yml` runs `scripts/build_static.py`
   on the committed index and calibration and deploys `dist/site`.
3. The site appears at `https://ilkimaydar.github.io/genoarch/`.

## Hugging Face Space `ilkimaydar/genoarch`

The Space is no longer a deployment target for the website. GitHub Pages is the one front end; Hugging Face is to become the
compute, model and data layer (docs/ARCHITECTURE-HF.md). The workflow `.github/workflows/hf-space.yml` is manual only, uploads
nothing and stops with an explanation. Do not upload `dist/hf-space/` again. The older static copy that is in the Space stays
as it is until the owner converts or replaces it (docs/ARCHITECTURE-HF.md, section 6); that needs the owner's login on Hugging
Face, not this repository.

Container option, for testing the API and not for publishing a second copy of the website: create a Docker Space and push this
repository; the `Dockerfile` listens on port 7860, which is the Spaces default, and its image also serves `web/`, so a public
Docker Space made from it would again duplicate the website. Hugging Face configures a Docker Space through a YAML block at the
top of the `README.md` in the Space repository: `sdk: docker`, and `app_port` for the exposed port (default 7860). The `README.md`
of this repository has no such block, so the Space repository needs its own, for example:

```yaml
---
title: Genoarch
sdk: docker
app_port: 7860
---
```

## Docker

```sh
docker build -t genoarch:0.1.0 .
docker run --rm -p 8000:7860 genoarch:0.1.0     # http://127.0.0.1:8000, docs at /docs
```

Environment: `PORT` (default 7860), `GENOARCH_INDEX`, `GENOARCH_CALIBRATION`, `GENOARCH_WEB_DIR`.

Owner step, one line (SEC02-002, CLOSE11B N3; UNVERIFIED, not run here because no registry can be reached from this workspace): on a machine with Docker and registry access run `docker buildx imagetools inspect python:3.12-slim`, copy the top-level `Digest: sha256:...` it prints into the first `FROM` line of the root `Dockerfile` as `FROM python:3.12-slim@sha256:<that digest>` (keep the tag in a comment), and do the same in `infra/drafts/Dockerfile`; no digest is recorded in this repository, because none was read.

## Cloudflare in front of genoarch.ai

Prerequisite: register `genoarch.ai` and add it to a Cloudflare account (free plan is enough), then change the
registrar's nameservers to the two Cloudflare nameservers shown in the dashboard.

### DNS

Static site on GitHub Pages:

| Type | Name | Content | Proxy |
| --- | --- | --- | --- |
| CNAME | `www` | `ilkimaydar.github.io` | Proxied |
| CNAME | `@` (flattened at the apex) | `ilkimaydar.github.io` | Proxied |

Then add `genoarch.ai` as the custom domain in the repository's Pages settings (this writes a `CNAME` file into
the Pages deployment) and enable "Enforce HTTPS" once the certificate is issued. GitHub also documents apex A
records; check its current list in the GitHub Pages documentation before using them (not verified here).

Do not set the custom domain before `genoarch.ai` is registered and its DNS records point at GitHub Pages. While a
custom domain is set, `https://ilkimaydar.github.io/genoarch/` redirects to it, so a domain that does not resolve
makes the free address unusable. That happened from 2026-11-19 to 2026-11-28: the domain was entered in
Settings > Pages before registration and the free address redirected to an unreachable host until the field was
cleared. To return to the free address at any time, open Settings > Pages and remove the custom domain; the next
deployment then reports `https://ilkimaydar.github.io/genoarch/` as its environment URL.

API on a container host (for example `api.genoarch.ai`): a proxied CNAME from `api` to the host name the
platform gives you. Hugging Face Space URLs (`https://ilkimaydar-genoarch.static.hf.space` for this static Space)
can be fronted the same way only if the platform accepts the custom host name; check Hugging Face's current
custom-domain support before relying on it (not verified here). A Docker Space uses the `.hf.space` form
(`https://<owner>-<space>.hf.space`, as in Hugging Face's page on embedding Spaces); the `static.hf.space` form for
static Spaces is not stated on a Hugging Face documentation page read for this change (not verified against
documentation).

### SSL / TLS

* Encryption mode: Full (strict). Both GitHub Pages and Hugging Face serve valid certificates.
* Edge Certificates: Always Use HTTPS on, Automatic HTTPS Rewrites on, minimum TLS 1.2, TLS 1.3 on.
* Enable HSTS only after HTTPS works on every subdomain you use.

### Caching rules

| Path | Rule | Reason |
| --- | --- | --- |
| `/data/index.json.gz` | Cache, edge TTL 1 day, browser TTL 1 hour | 1.45 MB, changes only with a new HPO release |
| `/js/*`, `/css/*` | Cache, edge TTL 1 day | change only on deploy; purge on deploy |
| `/fonts/*` | Cache, edge TTL 7 days | five woff2 files, 100,620 bytes together; change only when a typeface is replaced |
| `/` and `/index.html` | Cache with a short TTL (5 minutes) or respect origin headers | picks up new deploys quickly |
| `/analyze`, `/rank`, `/next-phenotypes`, `/hypotheses`, `/hpo/search`, `/health` | Bypass cache | per-request API responses |

Make sure Cloudflare does not re-compress or transform `index.json.gz`: the page reads the gzip bytes itself and
also accepts an already-decompressed body, so either behaviour works, but byte-for-byte caching is cheapest.
After each deploy, purge the cache for `/index.html`, `/js/*` and `/css/*` (or version the file names).

### Security

* WAF managed rules on; a rate-limiting rule on the API paths (for example 60 requests per minute per IP).
* No cookies or accounts exist in this version; the static app sends no phenotype data to any server.

## Browser support

The page needs the browser features below. The list comes from the code, not from a guess: `web/js/a11y.js` (`REQUIRED`) feature-detects each of them when the
page starts, and when one is missing the page says which, turns the phenotype controls off and prints the browsers that have all of them. The first versions come
from MDN browser-compat-data 8.1.14 (npm package, read on 2026-12-23); the data has no separate entry for the gzip format of `DecompressionStream`. A test
(`tests/js/test_browser_support.py`) keeps this table and `REQUIRED` in step.

| Feature | Used for | Chrome | Edge | Firefox | Safari |
|---|---|---|---|---|---|
| fetch | loads the index and the calibration file | 42 | 14 | 39 | 10.1 |
| DecompressionStream | reads the gzip-compressed index | 80 | 80 | 113 | 16.4 |
| Blob.prototype.stream | feeds the index to the decompressor | 76 | 79 | 69 | 14.1 |
| ReadableStream.prototype.pipeThrough | connects the stream to the decompressor | 59 | 79 | 102 | 10.1 |
| Response | collects the decompressed index | 42 | 14 | 39 | 10.1 |
| TextDecoder | reads the index text | 38 | 79 | 19 | 10.1 |
| TextEncoder | hashes text for the provenance block | 38 | 79 | 18 | 10.1 |
| Array.prototype.flatMap | draws the Method page | 69 | 79 | 62 | 12 |
| **Page as a whole** | the largest of the above | **80** | **80** | **113** | **16.4** |

Optional features (the page runs without them; the one function that needs each is off): `URL.createObjectURL` (Download JSON and CSV), `FileReader` (Load
saved results) and `navigator.clipboard.writeText` (the copy buttons).

What this does not say: these are the versions in which the features first exist, not versions on which Genoarch was run. It was run only in Chrome for Testing
159 (and in jsdom), with the keyboard; no run was made in Firefox, Safari or Edge. A browser older than the table fails the detection with a plain message; a
browser newer than the table may still have a layout or script problem that nobody has seen. To re-check the table, install `@mdn/browser-compat-data` outside the
repository and read `api.DecompressionStream`, `api.Blob.stream`, `api.ReadableStream.pipeThrough` and the other entries for the four browsers.

## Release checklist

1. `make data index calibrate parity static test lint`; also `node --check web/js/worker.js web/js/progress.js` (the `lint` target and CI check `engine.js`, `app.js` and `literature.js` only).
2. Check `dist/eval/parity/parity_report.json` (`all_pass: true`) and the evaluation summary.
3. Commit `web/data/{index.json.gz,calibration.json,method_card.json,eval_reliability.json,literature.json}` together with the code.
   `literature.json` and `docs/LITERATURE.md` are rebuilt from a record file as described in `docs/LITERATURE.md` (Maintenance).
   After a new evaluation run, build once with `python scripts/build_static.py --eval-summary <run>/summary.json`
   to refresh `eval_reliability.json`; builds without that option (CI) reuse the committed file.
4. Follow docs/RELEASING.md: push to `main` (Pages deploys automatically), tag, GitHub Release. Nothing is published to Hugging Face.
5. After the deploy, open the page and check that the footer shows a 7-character build id and not `unknown` (once the workflow writes
   `data/build-info.json`), and that the ranking appears with the note "Provisional ranking" for a moment before the abstention test finishes.
6. Tagging a release is a separate step for the owner: no tag exists (see `docs/RELEASING.md`).
