# Hugging Face: compute, model and data layer (plan)

Status: plan, not built. Written 2026-12-23. The facts about Hugging Face come from the project's planning review of that date
(Hub metadata and documentation as read then; limits and prices change, so re-read them before building). Nothing described in
sections 2 to 5 is running. The only thing that exists on Hugging Face today is the older static copy of the website described
in section 1. Research use only.

## 1. What the Space is today and what changes

The Hugging Face Space `ilkimaydar/genoarch` holds a static copy of the website. At the planning review its SDK was `static` and
it had last been updated on 29 November 2026, so it can show older text and figures than this repository. How it was published,
and whether its files match `dist/hf-space/`, was not checked (section 6, step 1 does that comparison).

A second copy of the site on another host doubles the maintenance, splits links and citations across two addresses, and returns
nothing that GitHub Pages does not. It also cannot use ZeroGPU, which needs the Gradio SDK.

Decision recorded by this change:

* GitHub Pages is the one front end (`.github/workflows/pages.yml`).
* Hugging Face is the compute, model and data layer. It does not host a second front end.
* `.github/workflows/hf-space.yml` no longer builds or uploads anything. It is manual only and stops with a pointer to this file.
  It reads no secret, so no workflow uses the repository secret `HF_TOKEN` any more (section 8 asks whether to delete it).
* `scripts/build_static.py` still writes `dist/hf-space/`, but only as a legacy artifact. It is not published by any workflow.

The Space was not edited by this change. Rebuilding or reconfiguring it needs the owner's action in Hugging Face (section 6).

## 2. Principle and call graph

Hugging Face supplies compute, model weights and versioned data. The browser keeps the stage that is fast, private and needs no
server: the ranking engine (`web/js/engine.js`). No phenotype terms leave the page unless the user switches on an opt-in call.

```
browser: GitHub Pages front end, ranking engine in JavaScript, index fetched once, analysis stays local
   |
   |  opt-in, default off                          read-only, revision-pinned
   v                                                v
Space (Gradio, ZeroGPU)                        dataset repositories (viewer and row API)
   endpoints: /normalize_terms, /embed_literature, later /variant_tracks
   |  loads weights (read-only)                      ^
   v                                                 | publishes tagged revisions
model repositories ................................. Jobs (cron and webhooks): index build, calibration, parity,
   (calibrator, encoders)                             evaluation, sweeps  -->  bucket for scratch and run logs
```

Everything outside Hugging Face that a Job needs (HPO releases, Phenopacket Store releases, PubMed E-utilities) is fetched inside
the Job, never by the browser.

## 3. Components and the stage each serves

Repository names are proposals from the planning review. This change creates none of them.

| Component | Role | Serves |
| --- | --- | --- |
| Space with ZeroGPU (`genoarch-infer`, or the existing Space converted in place) | Short GPU calls behind a Gradio app that also exposes REST endpoints | Free text to HPO term normalization; embeddings for literature search; later variant-effect tracks |
| Jobs | Batch compute on a schedule or on a webhook | Index builds, calibration, JS-versus-Python parity, the 6,726-case evaluation, benchmark sweeps, release watchers |
| Dataset repositories (`genoarch-index`, `genoarch-literature`) | Versioned data with a row and filter API | The HPO-derived index and the literature records, with the NOTICE and attribution text |
| Model repositories (`genoarch-calibrator`) | Weights and fitted parameters with immutable tags | The temperature, weights and error figures; any later trained component |
| Bucket (`genoarch-runs`) | Scratch space and run logs too large for git | Job intermediates and evaluation logs |

Only the Space and the Jobs are compute; the rest is storage. Each endpoint has a typed contract: the Space publishes its own
OpenAPI document, and the FastAPI service in this repository already publishes one at `/docs`. The front end depends on those
contracts, not on the host, so the Space can be replaced by another provider by changing a base URL.

## 4. Rules that carry over from the website

* The research-use-only statement and the source attribution (HPO and the other third-party terms in `NOTICE`) must be in the
  README of every Hugging Face repository this project publishes.
* Any front-end call to Hugging Face is opt-in, off by default, and the page says that switching it on sends the typed text to
  Hugging Face. Ranking must keep working with the Space down.
* No patient data, names, dates of birth or other identifiers are sent or stored. Free text can contain identifiers, so until the
  case-intake, governance and de-identification foundations (F1 to F3) are built, the text-normalization call stays off by
  default, says that the typed text is sent to Hugging Face, and is described as unsuitable for patient data.
* Tokens never appear in `web/`, in `dist/` or in any Pages artifact. A token used by a Job or a Space is stored as a secret of
  that repository on Hugging Face.

## 5. Limits that matter once there is more than one user

* ZeroGPU time is charged to the caller, not to the Space owner. A shared owner token would make every user one caller, and the
  daily included quota (40 minutes for a Pro account at the planning review) would run out for everybody at once.
* Hub rate limits are per account, so a server-side proxy that carries every user's traffic through one token concentrates them.
* With no per-user identity there is no per-user accounting, throttling or audit.

The planning review's answer is not more ZeroGPU: put the inference function behind a dedicated inference endpoint with
scale-to-zero and a thin authenticating proxy, and keep the Space as the public demo and the API reference. Budget that as a
monthly bill. The ranking engine stays in the browser either way.

## 6. Migration of the existing Space (owner actions)

These steps need the owner's Hugging Face login or a token with repository-settings scope. Nothing in this repository can do them.

1. Snapshot the Space (`hf download --repo-type space ilkimaydar/genoarch` into a dated folder) and compare each file's hash with
   this repository. A mismatch is a finding, and the snapshot is the rollback.
2. Publish the data first, so that nothing depends on the Space: the dataset repositories, with the NOTICE text, the source
   hashes, the HPO citation and the research-use-only statement in their READMEs.
3. Convert the Space in place from `sdk: static` to `sdk: gradio` and change its hardware (web settings or a write-scoped token).
   Do not delete the repository: its address and inbound links are worth more than its files.
4. Add the endpoints, record their names beside the FastAPI table in `docs/ARCHITECTURE.md`, and add the opt-in call to
   `web/js/app.js`.
5. Make its README point to the website as the platform. Keep the existing `license` and the research-use-only text.
6. Move the batch pipeline to Jobs and retire the manual upload path.

## 7. Moving the website: custom domain and other hosts

Everything in `web/` uses relative links, so the site works under any path. The public address appears in the places listed in
`docs/RELEASING.md` (section "Moving to a custom domain"); a test fails if a new file starts to contain it without being listed.
Set a custom domain only after it resolves (docs/DEPLOY.md explains why).

GitHub's Pages terms, as read on 2026-10-27 and not re-read since, say that Pages is not meant to host an online business, an
e-commerce site or commercial software as a service, and should not be used for sensitive transactions such as sending
passwords. The free research front end can stay on Pages. A signed-in or paid product cannot, so the plan puts an authenticated
front end on a separate static host and keeps Pages as the public demo. The accounts, subscription and payment features are
specified, not built; a simulation of them (no real payments) is being prepared separately.

## 8. Decisions for the owner

1. Convert the existing Space in place (keeps its address), or create a new Space and leave the old one as it is?
2. Delete the repository secret `HF_TOKEN`, or keep it for a future promotion job?
3. Delete `.github/workflows/hf-space.yml` and the `dist/hf-space/` build, or keep them as the legacy path until the new Space exists?
4. Publish the dataset and model repositories under the personal account, or create an organization first?
