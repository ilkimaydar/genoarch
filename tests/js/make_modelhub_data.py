"""Builds web/data/model_hub.json and web/js/modelhub_data.js (IMP21, the model and service hub, release R1 preview).

All content of the hub page lives here. Every field is an object {text, source, status}:
  source  the plan file (and row or section) the text comes from; the files are listed in `source_files`.
  status  VERIFIED_PRIMARY  a register row records that the provider's own page was read (an agent read it; not legal advice)
          SECONDARY         a plan document (A2, UX02, TERMS01 proposals not applied, COMPUTE_PLAN) or interface wording; no primary page read for it
          UNVERIFIED        not read, unreadable, conflicting or unknown. The page prints the word.
Where the plan files give no value the text is the word "unknown". No price, quota or limit appears unless a plan row has it.

Run `python tests/js/make_modelhub_data.py` to rewrite both files (deterministic: sorted keys are not used, the order below is kept).
A test regenerates both into a temporary folder and compares the bytes.
"""
# ruff: noqa: E501  (the page's text is long literal strings; one field per line keeps each source and status beside its text)
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

A2 = "plan/A2_model_api_inventory.md"
L02B = "plan/licences/L02B_models_services.tsv"
T01 = "plan/licences/TERMS01_register_updates.tsv"
UX = "plan/ux/UX02_model_service_panels.md"
WF = "plan/ux/UX02_wireframes.md"
M01 = "plan/impl/MODEL01/MODEL01_report.md"
CP = "plan/eng/COMPUTE_PLAN_steps.tsv"
SIM = "plan/ops/SIM01_report.md"
BUILD = "plan/impl/IMP21/IMP21_report.md"

VP, SE, UV = "VERIFIED_PRIMARY", "SECONDARY", "UNVERIFIED"


def F(text: str, source: str, status: str) -> dict:
    return {"text": text, "source": source, "status": status}


def L(*fields: dict) -> list:
    return list(fields)


def link(label: str, url: str, source: str, status: str) -> dict:
    return {"label": label, "url": url, "source": source, "status": status}


RUO = "Research use only. These models are not clinically validated and give no diagnosis or advice."
NC = F("NOT CONNECTED in this release. This page is a preview: it calls no provider, and nothing on it can run this model or service.", BUILD, SE)
ONLY_RESEARCHER = "Only you can do this, in your own account. Nothing on this page does it for you."

ENTRIES: list[dict] = [
    # ------------------------------------------------------------------------------------------------ runs here
    {
        "id": "alphamissense_v3", "door": "runs_here", "matrix": False,
        "name": F("AlphaMissense v3", L02B + "#L02B-001", VP),
        "job": F("Missense score table lookup", A2 + " section 2.1", SE),
        "gate_state": F("Available once connected", UX + " section 3", SE),
        "licence_short": F("Open, cite the source", L02B + "#L02B-001", VP),
        "who_pays": F("Nobody: a local table with no key and no quota", A2 + " section 2.1", SE),
        "whose_terms": F("The data licence only; there is no account", L02B + "#L02B-001", VP),
        "who_may_use": F("Anyone who cites the source. The v3 predictions allow commercial use; the older v1 record does not, so record which version was downloaded.", L02B + "#L02B-001", VP),
        "for_use": F("Looking up a stored score for a missense change in a human transcript.", A2 + " section 2.1", SE),
        "not_for": F("Clinical use: the provider's README says it is not validated or approved for any clinical use.", L02B + "#L02B-001", VP),
        "licence_text": F("Predictions CC BY 4.0 (v3); code Apache-2.0; the v1 record is CC BY-NC-SA 4.0.", L02B + "#L02B-001", VP),
        "registry": F("alphamissense_v3 (MODEL01 name, provisional); L02B-001", M01, SE),
        "date_read": F("2026-12-23 (Zenodo v3 page copy dated 2026-12-19)", L02B + "#L02B-001", VP),
        "rules": L(F("Cite the source: attribution is required.", L02B + "#L02B-001", VP),
                   F("Not clinically validated.", L02B + "#L02B-001", VP)),
        "sent": F("Nothing is sent anywhere: the table is a local file. In this release no table is loaded either.", A2 + " section 2.1", SE),
        "never_sent": F("Names, dates of birth, case identifiers and free text are never sent to any provider.", UX + " section 3", SE),
        "researcher_steps": L(), "owner_only": L(), "gated_weights": None, "no_pooling": None,
        "provider_limits": F("None: no API, no key, no quota.", A2 + " section 2.1", SE),
        "release_note": F("Release placement follows the owning specs: UNVERIFIED.", UX + " section 2", UV),
        "links": [link("Open the data record (opens another site)", "https://zenodo.org/records/10813168", L02B + "#L02B-001", VP)],
        "no_proxy_rule": None,
    },
    {
        "id": "cellgemma_e4b", "door": "runs_here", "matrix": True,
        "name": F("CellGemma E4B", L02B + "#L02B-031", VP),
        "job": F("Cell response to a chosen perturbation: a ranked gene list, exploratory", A2 + " section 2.2", SE),
        "gate_state": F("Available after the baseline gate, once connected", UX + " section 3", SE),
        "licence_short": F("Open (Apache-2.0), research only", L02B + "#L02B-031", VP),
        "who_pays": F("Platform credits for this site's own GPU compute (planned). Planning range about 126 to 161 credits a condition; hardware UNVERIFIED; not measured.", CP + " step 13", UV),
        "whose_terms": F("The model licence and model card; this site runs it on its own compute.", L02B + "#L02B-031", VP),
        "who_may_use": F("Anyone. The licence is Apache-2.0 and allows commercial use; this site offers it for research only, and the model card bars clinical use.", L02B + "#L02B-031", VP),
        "for_use": F("Exploratory ranking of genes whose expression may shift after a perturbation chosen from a catalogue. No dose, no patient, no free text.", WF + " WF10", SE),
        "not_for": F("Clinical diagnosis, patient care or medical decisions (the model card's words). Needs experimental validation.", L02B + "#L02B-031", VP),
        "licence_text": F("Apache-2.0 (Hub tag). Base model Gemma 4 E4B, Apache-2.0 per the provider's blog.", L02B + "#L02B-031", VP),
        "registry": F("cellgemma_e4b (MODEL01 name, provisional); L02B-031", M01, SE),
        "date_read": F("2026-12-23 (model page copy dated 2026-12-22)", L02B + "#L02B-031", VP),
        "rules": L(F("EXPLORATORY: a hypothesis, not a measurement. Needs experimental validation.", A2 + " section 2.2", SE),
                   F("Research use only; not for clinical diagnosis, patient care or medical decisions.", L02B + "#L02B-031", VP),
                   F("An expression decoder must match the assay it was built for; a mismatch means the model is not run.", A2 + " section 2.2", SE),
                   F("No method paper exists, so the method citation is UNVERIFIED.", A2 + " section 2.2", UV)),
        "sent": F("Nothing in this release. When connected it runs on this site's own compute, so nothing goes to a provider.", CP + " step 13", SE),
        "never_sent": F("Names, dates of birth, case identifiers and free text are never sent to any provider.", UX + " section 3", SE),
        "researcher_steps": L(), "owner_only": L(),
        "gated_weights": F("The sources disagree on whether the weights need a Hub account to download: one says an account is needed, the register says not gated. UNVERIFIED.", A2 + " section 1; " + L02B + "#L02B-031", UV),
        "no_pooling": None,
        "provider_limits": F("None stated: it runs on this site's own compute.", A2 + " section 1", SE),
        "release_note": F("Planned for release R2, not R1 (the compute plan marks step 13 as R2).", CP + " step 13", SE),
        "links": [link("Open the model page (opens another site)", "https://huggingface.co/google/cellgemma-e4b", L02B + "#L02B-031", VP)],
        "no_proxy_rule": None,
    },
    {
        "id": "medgemma2", "door": "runs_here", "matrix": True,
        "name": F("MedGemma 2", L02B + "#L02B-035", VP),
        "job": F("Optional clinical-text support: suggest phenotype terms from text for a person to confirm", UX + " section 2", SE),
        "gate_state": F("Not offered yet (owner decision OD-039); if enabled: Needs your acceptance", UX + " section 3", SE),
        "licence_short": F("Restricted: Health AI Developer Foundations terms", L02B + "#L02B-035", VP),
        "who_pays": F("Platform credits, if it is ever enabled. Amount: unknown.", UX + " section 3", UV),
        "whose_terms": F("The provider's Health AI Developer Foundations (HAI-DEF) terms. A hosted service counts as distribution, so this site would pass the restrictions on to you.", L02B + "#L02B-034", VP),
        "who_may_use": F("Anyone who accepts the passed-on terms. Not Apache-2.0 and not the Gemma terms. The provider says it is not clinical-grade.", A2 + " section 1", SE),
        "for_use": F("Suggesting phenotype terms from text you wrote, with the source span for each, for you to confirm one by one. Generated text is a labelled draft.", WF + " WF11", SE),
        "not_for": F("Clinical use. No use that frames it as a medical device. The provider says it is not clinical-grade.", L02B + "#L02B-035", VP),
        "licence_text": F("HAI-DEF Terms of Use (last modified 2024-11-15) and Prohibited Use Policy; the Hub licence tag says other.", L02B + "#L02B-034", VP),
        "registry": F("medgemma2 (MODEL01 name, provisional); L02B-035, L02B-034", M01, SE),
        "date_read": F("2026-12-23 (provider page copy dated 2026-12-21)", L02B + "#L02B-035", VP),
        "rules": L(F("Hosting for others is distribution: the use restrictions and a copy of the agreement pass on to the user.", L02B + "#L02B-034", VP),
                   F("The operator indemnifies the provider for claims from its own breach or use.", A2 + " section 2.2", SE),
                   F("Not clinical-grade; no medical-device framing; a person must review every generated draft.", L02B + "#L02B-035", VP)),
        "sent": F("Nothing in this release. A text step would send case text to a worker only after an identifier check that does not exist yet.", WF + " WF11", UV),
        "never_sent": F("Names, dates of birth, case identifiers and free text outside a text step are never sent.", UX + " section 3", SE),
        "researcher_steps": L(F("Read the pass-on notice and accept it yourself: a separate box and a separate click, never preset.", UX + " section 3", SE)),
        "owner_only": L(F("The site owner's acceptance of the provider's gate on the Hub: not recorded in this release. Only the site owner can do this. Nothing you can click here does it.", UX + " section 3; " + WF + " WF03", SE)),
        "gated_weights": F("The weights are gated per account on the Hub: each downloader accepts the provider's terms for their own account. Accepting the gate for your own copy is your act, in your own account. This site never asks for your Hub token.", L02B + "#L02B-034", VP),
        "no_pooling": None,
        "provider_limits": F("None stated for self-hosted weights.", A2 + " section 1", SE),
        "release_note": F("Off in release R1 unless the owner chooses option (b) of OD-039. Placement: UNVERIFIED.", UX + " section 2", UV),
        "links": [link("Open the model page (opens another site)", "https://huggingface.co/google/medgemma-2-26B-A4B-it", L02B + "#L02B-035", VP),
                  link("Read the provider's terms (opens another site)", "https://developers.google.com/health-ai-developer-foundations/terms", L02B + "#L02B-034", VP)],
        "no_proxy_rule": None,
    },
    # ------------------------------------------------------------------------------------------------ your key
    {
        "id": "alphagenome2_api", "door": "your_key", "matrix": True,
        "name": F("AlphaGenome 2 (API)", L02B + "#L02B-008", VP),
        "job": F("Predicted regulatory effect of one variant in a chosen tissue and cell type. Display only, uncalibrated, adds no points.", UX + " section 2", SE),
        "gate_state": F("Needs your key, once connected", UX + " section 3", SE),
        "licence_short": F("Non-commercial research use only", L02B + "#L02B-008", VP),
        "who_pays": F("Your quota at the provider. Platform credits only for this site's own work.", UX + " section 3", SE),
        "whose_terms": F("The provider's, between you and the provider. This site does not pay for or pool these calls.", UX + " section 4", SE),
        "who_may_use": F("People at non-commercial organisations (universities, non-profits, research institutes, educational bodies, government; journalism). A company is excluded even for unpaid research.", A2 + " section 2.1 and blocker B4", SE),
        "for_use": F("Scores for the predicted regulatory effect of one variant in a chosen tissue and cell type, shown for context.", WF + " WF02", SE),
        "not_for": F("Clinical decisions or training other models. Not a diagnosis.", L02B + "#L02B-008", VP),
        "licence_text": F("Non-commercial research use only (the provider's FAQ summary). The API terms returned no text to the reading tool, so clause-level wording is UNVERIFIED.", L02B + "#L02B-008", VP),
        "registry": F("alphagenome2_api (MODEL01 name, provisional); L02B-008", M01, SE),
        "date_read": F("2026-12-23, from the provider's FAQ summary only", L02B + "#L02B-008", VP),
        "rules": L(F("Non-commercial research use only.", L02B + "#L02B-008", VP),
                   F("Do not use outputs to train other models.", L02B + "#L02B-008", VP),
                   F("Not for clinical decisions.", L02B + "#L02B-008", VP),
                   F("Outputs may be published; flag any modification and say the outputs remain subject to the Output Terms.", A2 + " section 2.1", SE)),
        "sent": F("Nothing in this release. When connected it would send: chromosome, position, reference and alternate bases, assembly, a window of up to 1 Mb, one tissue term and one cell-type term. The assembly is never defaulted. Wire format UNVERIFIED.", UX + " section 3; " + M01, UV),
        "never_sent": F("Names, dates of birth, case identifiers and free text are never sent.", UX + " section 3", SE),
        "researcher_steps": L(F("Say what kind of organisation you work for. This is your own statement and this site cannot check it.", WF + " WF02", SE),
                              F("Read the provider's terms yourself.", WF + " WF02", SE),
                              F("Create a key in your own provider account.", WF + " WF02", SE),
                              F("Read and accept this site's notice for this model, as a separate click.", WF + " WF02", SE)),
        "owner_only": L(),
        "gated_weights": F("The weights are a separate gated download at a hub; for your own copy, accept the provider's gate yourself. This site never asks for your Hub token.", L02B + "#L02B-007", VP),
        "no_pooling": F("Keys are personal. Sharing one may breach the provider's terms; read them first. The provider's key-sharing rules are not stated on the FAQ and the terms text was unreadable: UNVERIFIED. This site holds no shared or lab key.", UX + " section 4; " + L02B + "#L02B-008", UV),
        "provider_limits": F("Query rates vary with demand and no numbers are published; not seen on the FAQ page read. UNVERIFIED. A client should back off, not budget.", A2 + " section 2.1; " + L02B + "#L02B-008", UV),
        "release_note": F("Assumed for release R1 as a key-in-this-tab model: UNVERIFIED.", UX + " section 2", UV),
        "links": [link("Read the provider's FAQ (opens another site)", "https://www.alphagenomedocs.com/faqs.html", L02B + "#L02B-008", VP),
                  link("Where do I get a key? (opens another site)", "https://alphagenome.google/api", A2 + " section 1", SE)],
        "no_proxy_rule": F("This site never signs in to the provider for you and never routes your calls through a shared account.", A2 + " blocker B1", SE),
    },
    {
        "id": "gemini_api", "door": "your_key", "matrix": False,
        "name": F("Gemini API", L02B + "#L02B-060", VP),
        "job": F("Text steps, if ever enabled", UX + " section 3", SE),
        "gate_state": F("Not offered yet (off in release R1)", UX + " section 3", SE),
        "licence_short": F("Restricted: provider API terms", L02B + "#L02B-060", VP),
        "who_pays": F("Your own paid project, if ever enabled. Prices: unknown.", UX + " section 3", UV),
        "whose_terms": F("The provider's Gemini API Additional Terms, between you and the provider.", L02B + "#L02B-060", VP),
        "who_may_use": F("People aged 18 or over, for professional or business use. Users in the EEA, Switzerland and the UK need a paid project.", A2 + " section 2.3", SE),
        "for_use": F("Not offered in this release. This site sends no case free text to a Gemini key in the first release.", WF + " WF03", SE),
        "not_for": F("Clinical practice or medical advice; automatically skipping a human confirmation step.", L02B + "#L02B-060", VP),
        "licence_text": F("Gemini API Additional Terms of Service. Unpaid prompts are used to improve products and may be read by human reviewers.", L02B + "#L02B-060", VP),
        "registry": F("gemini_api (MODEL01 name, provisional); L02B-060", M01, SE),
        "date_read": F("2026-12-23", L02B + "#L02B-060", VP),
        "rules": L(F("A paid project is needed for patient-derived text and for users in the EEA, Switzerland and the UK.", A2 + " blocker B8", SE),
                   F("No medical advice. No skipping of human confirmation.", L02B + "#L02B-060", VP)),
        "sent": F("Nothing in this release.", UX + " section 3", SE),
        "never_sent": F("Case free text is not sent to a Gemini key in the first release.", WF + " WF03", SE),
        "researcher_steps": L(F("Create a key and confirm a paid project in your own account, if it is ever enabled.", UX + " section 3", SE)),
        "owner_only": L(), "gated_weights": None,
        "no_pooling": F("One key, one person: no lab key and no pooling. One personal account serving all users is a blocker.", A2 + " blocker B1", SE),
        "provider_limits": F("Free-tier limits: UNVERIFIED (the provider's page does not tabulate them).", A2 + " section 2.3", UV),
        "release_note": F("Revisit with OD-039; off in release R1.", UX + " section 3", SE),
        "links": [link("Read the provider's terms (opens another site)", "https://ai.google.dev/gemini-api/terms", L02B + "#L02B-060", VP)],
        "no_proxy_rule": F("This site would never serve other people through one person's key.", A2 + " blocker B1", SE),
    },
    # ------------------------------------------------------------------------------------------------ elsewhere
    {
        "id": "alphafold_server", "door": "elsewhere", "matrix": True,
        "name": F("AlphaFold Server", T01 + " T01-U058", SE),
        "job": F("Complex structure prediction on the provider's web service. You run it yourself.", A2 + " section 1", SE),
        "gate_state": F("Link-out only", UX + " section 3", SE),
        "licence_short": F("Non-commercial use only", T01 + " T01-U064", SE),
        "who_pays": F("Nobody on this site: it runs nothing. Whatever the provider charges is between you and the provider (the provider describes the service as free of charge).", T01 + " T01-U061", SE),
        "whose_terms": F("The provider's Server Additional Terms and Output Terms (both last modified 2024-05-08), between you and the provider.", T01 + " T01-U060, T01-U063", SE),
        "who_may_use": F("Individuals and non-commercial organisations, or journalism, for non-commercial use. No use for a commercial organisation.", T01 + " T01-U064", SE),
        "for_use": F("Preparing plain input text for you to paste into the provider's page yourself.", WF + " WF08", SE),
        "not_for": F("Docking or screening, training similar models, healthcare decisions, or sharing with commercial organisations.", T01 + " T01-U065", SE),
        "licence_text": F("AlphaFold Server Additional Terms of Service on top of the Google Terms of Service, plus separate Output Terms of Use. The licence register row still reads UNVERIFIED; the wording here follows the TERMS01 proposals, which are not applied.", T01 + " T01-U063, T01-U067", SE),
        "registry": F("alphafold_server (MODEL01 name, provisional; its row predates TERMS01); L02B-018", M01, UV),
        "date_read": F("2026-12-23 by TERMS01, in a browser, no sign-in", T01 + " T01-U058, T01-U059", SE),
        "rules": L(F("Output is for non-commercial use only; no use or sharing on behalf of a commercial organisation, except through publication, open source or journalism.", T01 + " T01-U065", SE),
                   F("No use in automated systems that predict protein binding with ligands or peptides (docking, screening).", T01 + " T01-U065", SE),
                   F("No training of similar structure-prediction models.", T01 + " T01-U065", SE),
                   F("When sharing output: show the provider's notice and cite Abramson et al. 2024.", T01 + " T01-U065; " + A2 + " section 2.1", SE)),
        "sent": F("Nothing is sent. The prepared text stays in this tab. The link to the provider carries no case data.", WF + " WF08", SE),
        "never_sent": F("This site never signs in, submits, polls, caches or shows the result, and never accepts a terms screen for you.", WF + " WF08", SE),
        "researcher_steps": L(F("Read the provider's terms yourself before submitting.", WF + " WF08", SE),
                              F("Use your own account, for non-commercial work at an eligible body.", WF + " WF08", SE),
                              F("Compare the prepared text with a request file the provider's page gives you. Whether the provider accepts this text is UNVERIFIED.", WF + " WF08", UV),
                              F("Submit the job yourself.", WF + " WF08", SE)),
        "owner_only": L(), "gated_weights": None,
        "no_pooling": F("Sharing of accounts or credentials is not stated on the three pages TERMS01 read; absence of text is not proof. No automation or shared-account design should rely on these terms.", T01 + " T01-U066, T01-U069", SE),
        "provider_limits": F("30 jobs a day and 5,000 tokens a job (the provider's FAQ; one token per residue, base, ligand atom or ion).", T01 + " T01-U068, T01-U069", SE),
        "release_note": F("The hand-off card is not marked release R1 by its spec; this page is a preview.", WF + " WF08", UV),
        "links": [link("Read the provider's terms (opens another site)", "https://alphafoldserver.com/terms", T01 + " T01-U058", SE),
                  link("Read the provider's output terms (opens another site)", "https://alphafoldserver.com/output-terms", T01 + " T01-U058", SE),
                  link("Open AlphaFold Server yourself (opens another site; nothing is sent)", "https://alphafoldserver.com/", L02B + "#L02B-018", UV)],
        "no_proxy_rule": F("This site does not drive the provider's web page with anyone's credentials.", A2 + " blocker B5", SE),
    },
    # ------------------------------------------------------------------------------------------------ not offered
    {
        "id": "alphagenome_weights_cloud", "door": "not_offered", "matrix": False,
        "name": F("AlphaGenome weights and Cloud route", L02B + "#L02B-007", VP),
        "job": F("Self-hosted weights, or the provider's paid cloud route", A2 + " section 2.1", SE),
        "gate_state": F("Not offered here (cloud route: Not yet reviewed)", UX + " section 3", SE),
        "licence_short": F("Non-commercial model terms; cloud route unread", L02B + "#L02B-007", VP),
        "who_pays": F("Not applicable: not offered here.", UX + " section 3", SE),
        "whose_terms": F("The provider's model terms, accepted by you for your own copy.", L02B + "#L02B-007", VP),
        "who_may_use": F("Non-commercial organisations only; derivatives inherit the terms.", L02B + "#L02B-007", VP),
        "for_use": F("Outside this site. Not offered here: the weights are a download you accept yourself; the paid cloud route is a preview product of the provider.", A2 + " section 2.1", SE),
        "not_for": F("Commercial use, and shortcuts around the provider's terms.", L02B + "#L02B-007", VP),
        "licence_text": F("Weights under the provider's model terms (non-commercial); software Apache-2.0; documentation CC-BY-4.0; other materials CC-BY-NC-4.0. Clause-level wording of the model terms: UNVERIFIED (the page returned no text).", L02B + "#L02B-007", VP),
        "registry": F("alphagenome2_weights, alphagenome2_maas (MODEL01 names, provisional); L02B-007", M01, SE),
        "date_read": F("2026-12-23 (public landing text only; the gate was not accepted)", L02B + "#L02B-007", VP),
        "rules": L(F("Training on outputs and derivatives are governed by the model terms.", L02B + "#L02B-007", VP),
                   F("The cloud route's terms have not been read by a person for this site: UNVERIFIED.", A2 + " section 2.1", UV)),
        "sent": F("Nothing: not offered here.", UX + " section 3", SE),
        "never_sent": F("This site never asks for your Hub token.", UX + " section 3", SE),
        "researcher_steps": L(F("For your own copy, accept the provider's gate yourself, at the hub, in your own account.", UX + " section 3", SE)),
        "owner_only": L(),
        "gated_weights": F("Download is from a hub after YOU accept the non-commercial model terms (an organisation field is required). This site never does this for you.", L02B + "#L02B-007; " + A2 + " section 2.1", VP),
        "no_pooling": None,
        "provider_limits": F("unknown", A2 + " section 2.1", UV),
        "release_note": F("Not offered here.", UX + " section 3", SE),
        "links": [link("Open the provider's research code (opens another site)", "https://github.com/google-deepmind/alphagenome_research", L02B + "#L02B-007", VP)],
        "no_proxy_rule": None,
    },
    {
        "id": "alphafold3_weights", "door": "not_offered", "matrix": False,
        "name": F("AlphaFold 3 weights and outputs", L02B + "#L02B-016", VP),
        "job": F("Structure prediction with the provider's weights, run by you", A2 + " section 2.1", SE),
        "gate_state": F("Not offered here", UX + " section 3", SE),
        "licence_short": F("Non-commercial organisations only", L02B + "#L02B-016", VP),
        "who_pays": F("Not applicable: not offered here.", UX + " section 3", SE),
        "whose_terms": F("The provider's Model Parameters Terms of Use and Output Terms of Use (both last modified 2024-11-09).", L02B + "#L02B-016", VP),
        "who_may_use": F("Non-commercial organisations only. Parameters may be shared only inside the requesting organisation.", L02B + "#L02B-016", VP),
        "for_use": F("Not run and not stored by this site. What you can do instead: use AlphaFold Server yourself (see its card).", UX + " section 3", SE),
        "not_for": F("Sharing parameters outside your organisation; sharing outputs with commercial organisations; training similar models; decisions about healthcare.", L02B + "#L02B-016, #L02B-017", VP),
        "licence_text": F("Source code Apache-2.0. Weights and outputs are under separate non-commercial terms.", L02B + "#L02B-015, #L02B-016, #L02B-017", VP),
        "registry": F("alphafold3_weights (MODEL01 name, provisional); L02B-015 to L02B-017", M01, SE),
        "date_read": F("2026-12-23", L02B + "#L02B-016", VP),
        "rules": L(F("Output carries a conspicuous notice of the Output Terms and a citation of Abramson et al. 2024.", L02B + "#L02B-017", VP),
                   F("The weights are Google Confidential Information.", L02B + "#L02B-016", VP)),
        "sent": F("Nothing: not offered here.", UX + " section 3", SE),
        "never_sent": F("Nothing is stored; this site holds no copy of the weights or their outputs.", UX + " section 3", SE),
        "researcher_steps": L(), "owner_only": L(),
        "gated_weights": F("Parameters count only if received directly from the provider; the access mechanism is a matter between your organisation and the provider.", L02B + "#L02B-016", VP),
        "no_pooling": None,
        "provider_limits": F("unknown", L02B + "#L02B-016", UV),
        "release_note": F("Not offered here.", UX + " section 3", SE),
        "links": [link("Read the provider's repository (opens another site)", "https://github.com/google-deepmind/alphafold3", L02B + "#L02B-015", VP)],
        "no_proxy_rule": None,
    },
    {
        "id": "txgemma", "door": "not_offered", "matrix": False,
        "name": F("TxGemma", L02B + "#L02B-036", VP),
        "job": F("Predicting properties of therapeutics and targets", A2 + " section 2.2", SE),
        "gate_state": F("Not offered here", UX + " section 3", SE),
        "licence_short": F("Restricted: Health AI Developer Foundations terms", L02B + "#L02B-036", VP),
        "who_pays": F("Not applicable: not offered here.", UX + " section 3", SE),
        "whose_terms": F("The provider's HAI-DEF terms.", L02B + "#L02B-036", VP),
        "who_may_use": F("Not applicable: not offered here.", UX + " section 3", SE),
        "for_use": F("Not offered here. It predicts therapeutic properties, including trial approval, which is outside this site's research scope (owner decision OD-076). Nothing on this site replaces it in this release.", WF + " WF03 B; " + UX + " section 3", SE),
        "not_for": F("This site does not predict therapeutic properties or trial outcomes.", UX + " section 3", SE),
        "licence_text": F("Hub licence tag other; gated; governed by HAI-DEF per the provider's FAQ.", L02B + "#L02B-036", VP),
        "registry": F("txgemma (MODEL01 name, provisional); L02B-036", M01, SE),
        "date_read": F("2026-12-23", L02B + "#L02B-036", VP),
        "rules": L(F("Out of scope: therapeutic-property and trial-approval prediction.", UX + " section 3", SE)),
        "sent": F("Nothing: not offered here.", UX + " section 3", SE),
        "never_sent": F("Nothing.", UX + " section 3", SE),
        "researcher_steps": L(), "owner_only": L(), "gated_weights": None, "no_pooling": None,
        "provider_limits": F("unknown", L02B + "#L02B-036", UV),
        "release_note": F("Not offered here.", UX + " section 3", SE),
        "links": [link("Open the model page (opens another site)", "https://huggingface.co/google/txgemma-9b-predict", L02B + "#L02B-036", VP)],
        "no_proxy_rule": None,
    },
    {
        "id": "antigravity_science", "door": "not_offered", "matrix": True,
        "name": F("Antigravity (Science skills)", L02B + "#L02B-062", VP),
        "job": F("An agentic coding tool. Its Science plugin wraps open skills for genomics, structural biology and literature search.", A2 + " section 2.4", SE),
        "gate_state": F("Not offered here", UX + " section 3", SE),
        "licence_short": F("Restricted terms; the skills pack is open (Apache-2.0)", L02B + "#L02B-062", VP),
        "who_pays": F("Not applicable: this site holds no Antigravity sign-in.", UX + " section 3", SE),
        "whose_terms": F("The provider's Antigravity Additional Terms, between you and the provider.", L02B + "#L02B-062", VP),
        "who_may_use": F("Not applicable here. No academic access programme was found.", A2 + " section 2.4", UV),
        "for_use": F("Not offered here as a back end. You can use the open science-skills pack in your own tools.", WF + " WF03 C", SE),
        "not_for": F("Routing model calls through it for other software or users, or pooling plans.", L02B + "#L02B-062", VP),
        "licence_text": F("Antigravity Additional Terms of Service. The science-skills pack: software Apache-2.0, other materials CC-BY-4.0, third-party data terms in its own file.", L02B + "#L02B-062; " + A2 + " section 2.4", VP),
        "registry": F("antigravity_runtime, antigravity_science_skills (MODEL01 names, provisional); L02B-062", M01, SE),
        "date_read": F("2026-12-23", L02B + "#L02B-062", VP),
        "rules": L(F("The terms bar using its credentials outside the official runtime and repurposing it as a raw model proxy.", L02B + "#L02B-062", VP)),
        "sent": F("Nothing: not offered here.", UX + " section 3", SE),
        "never_sent": F("Nothing is sent when you follow the link to the skills pack.", WF + " WF03 C", SE),
        "researcher_steps": L(), "owner_only": L(), "gated_weights": None,
        "no_pooling": F("The terms bar inference proxying and sharing, pooling or reselling entitlements across users. This site holds no Antigravity sign-in and offers none.", L02B + "#L02B-062; " + A2 + " blocker B2", VP),
        "provider_limits": F("No numbers are published.", A2 + " section 2.4", SE),
        "release_note": F("Not offered here.", UX + " section 3", SE),
        "links": [link("Read the provider's terms (opens another site)", "https://antigravity.google/terms", L02B + "#L02B-062", VP),
                  link("Open the science-skills pack (opens another site; nothing is sent)", "https://github.com/google-deepmind/science-skills", A2 + " section 2.4", SE)],
        "no_proxy_rule": F("This site routes no model call through any Antigravity account.", A2 + " blocker B2", SE),
    },
    {
        "id": "colab_zerogpu", "door": "not_offered", "matrix": False,
        "name": F("Google Colab and Hugging Face ZeroGPU", L02B + "#L02B-059", VP),
        "job": F("Notebook service and shared GPU quota", L02B + "#L02B-056, #L02B-059", VP),
        "gate_state": F("Not offered here", UX + " section 3", SE),
        "licence_short": F("Restricted terms; ZeroGPU: unknown", L02B + "#L02B-059", VP),
        "who_pays": F("Not applicable: not a back end. A ZeroGPU quota belongs to its caller.", L02B + "#L02B-056", VP),
        "whose_terms": F("The provider's terms, between you and the provider.", L02B + "#L02B-059", VP),
        "who_may_use": F("Not applicable here.", UX + " section 3", SE),
        "for_use": F("Not offered here. They are not a back end for this site.", UX + " section 3", SE),
        "not_for": F("Giving other people direct or indirect access to the service.", L02B + "#L02B-059", VP),
        "licence_text": F("Colab Additional Terms of Service (last modified 2024-05-14). ZeroGPU: no specific terms found beyond the platform terms and product pages.", L02B + "#L02B-059, #L02B-056", VP),
        "registry": F("google_colab, hf_zerogpu (MODEL01 names, provisional); L02B-059, L02B-056", M01, SE),
        "date_read": F("2026-12-23", L02B + "#L02B-059", VP),
        "rules": L(F("Colab bars sharing account access and giving third parties direct or indirect access, on any subscription.", L02B + "#L02B-059", VP)),
        "sent": F("Nothing: not offered here.", UX + " section 3", SE),
        "never_sent": F("Nothing.", UX + " section 3", SE),
        "researcher_steps": L(), "owner_only": L(), "gated_weights": None,
        "no_pooling": F("Colab terms bar sharing account access and giving third parties access; authenticated ZeroGPU calls consume the caller's own quota.", L02B + "#L02B-059, #L02B-056", VP),
        "provider_limits": F("Colab limits are not published. ZeroGPU daily quota in minutes, per the register: unauthenticated 2, free 5, PRO 40, Team 40, Enterprise 60.", L02B + "#L02B-056, #L02B-059", SE),
        "release_note": F("Not offered here.", UX + " section 3", SE),
        "links": [link("Read the Colab terms (opens another site)", "https://research.google.com/colaboratory/tos_v5.html", L02B + "#L02B-059", VP),
                  link("Read the ZeroGPU page (opens another site)", "https://huggingface.co/docs/hub/spaces-zerogpu", L02B + "#L02B-056", VP)],
        "no_proxy_rule": F("This site routes no call through anyone's notebook or personal quota.", A2 + " blockers B1, B3", SE),
    },
    {
        "id": "unreviewed_services", "door": "not_offered", "matrix": False,
        "name": F("NVIDIA-hosted and other services", UX + " section 3", SE),
        "job": F("Hosted structure and docking endpoints and inference providers", A2 + " section 2.5", SE),
        "gate_state": F("Not yet reviewed", UX + " section 3", SE),
        "licence_short": F("unknown", L02B + "#L02B-022", UV),
        "who_pays": F("unknown", UX + " section 3", UV),
        "whose_terms": F("unknown. No person has read this provider's terms for this site.", UX + " section 3", UV),
        "who_may_use": F("unknown", UX + " section 3", UV),
        "for_use": F("Not offered. No person has read this provider's terms for this site, so it is not offered.", WF + " WF03 E", SE),
        "not_for": F("unknown", UX + " section 3", UV),
        "licence_text": F("Hosted trial endpoints: terms for production or multi-user use are UNVERIFIED.", A2 + " section 2.5; " + L02B + "#L02B-022", UV),
        "registry": F("boltz2_nvidia_nim, hf_inference_providers (MODEL01 names, provisional); L02B-022", M01, SE),
        "date_read": F("unknown", L02B + "#L02B-022", UV),
        "rules": L(F("Hosted availability is in flux and UNVERIFIED for each model.", A2 + " section 2.5", UV)),
        "sent": F("Nothing: not offered here.", UX + " section 3", SE),
        "never_sent": F("Nothing.", UX + " section 3", SE),
        "researcher_steps": L(), "owner_only": L(), "gated_weights": None, "no_pooling": None,
        "provider_limits": F("unknown", UX + " section 3", UV),
        "release_note": F("Not offered here.", UX + " section 3", SE),
        "links": [],
        "no_proxy_rule": None,
    },
]

DOORS = [
    {"id": "runs_here", "label": F("Runs here", UX + " section 1 rule 1", SE),
     "caption": F("Models that would run on this site's own compute. No key needed. Nothing is connected in this release.", WF + " WF01", SE)},
    {"id": "your_key", "label": F("Runs on your key", UX + " section 1 rule 1", SE),
     "caption": F("You would hold the key. Your quota and the provider's terms apply. Nothing is connected in this release.", WF + " WF01", SE)},
    {"id": "elsewhere", "label": F("You run it elsewhere", UX + " section 1 rule 1", SE),
     "caption": F("This site prepares input and links out. It runs nothing.", WF + " WF01", SE)},
    {"id": "not_offered", "label": F("Not offered here", UX + " section 1 rule 1", SE),
     "caption": F("Each row says why and what you can do instead.", WF + " WF01", SE)},
]

PAGE = {
    "title": F("Models and services", UX + " section 2", SE),
    "ruo": F(RUO, UX + " section 8", SE),
    "preview": F("PREVIEW for release R1. This page is connected to nothing: it calls no provider, makes no request, creates no account and asks for no real key. There is no back end in this release.", BUILD, SE),
    "snapshot": F("Registry snapshot 2026-12-23. Viewing this page calls no provider.", WF + " WF01", SE),
    "no_endorsement": F("Provider names identify services. No endorsement is implied. Counsel has not reviewed this line: UNVERIFIED.", UX + " section 2", UV),
    "link_out_rule": F("A link to a provider opens another site. Nothing from your case is sent. This site never signs in, submits, polls or accepts a terms screen for you, and it opens nothing by itself.", UX + " section 2; " + WF + " WF08", SE),
    "status_legend_intro": F("Each statement ends with a tag that says how well it is backed.", BUILD, SE),
    "status_meaning": {
        "VERIFIED_PRIMARY": F("A licence-register row records that the provider's own page was read. Not legal advice.", "plan/skills/udp-licence-register.md", SE),
        "SECONDARY": F("From a plan document or proposal, or interface wording. No provider page was read for it.", BUILD, SE),
        "UNVERIFIED": F("Not read, unreadable, in conflict between sources, or unknown. Do not rely on it.", "plan/skills/udp-evidence-honesty.md", SE),
    },
    "what_today": F("What you can do here today: read the cards, follow the links, type a placeholder key to see how a key is held in this tab, and prepare text for AlphaFold Server. Nothing here runs a model.", BUILD, SE),
    "known_gaps_title": F("What this preview does not settle", UX + " section 7; " + M01, SE),
    "known_gaps": L(
        F("The adapter's provenance stamp has no as_of field yet, so a live call cannot say how current its knowledge is (UX02-B08).", UX + " section 7 gap 1", SE),
        F("There are no reason codes yet for a rejected key or a provider limit; the wording below is proposed (UX02-B07).", UX + " section 6", SE),
        F("The CellGemma adapter takes a ChEMBL identifier (drug) or a gene symbol (knockdown, cytokine) and nothing else: it has no structure string, no concentration or other dose and no clinical-treatment kind, and an unknown key is refused (SCOPE02-002). It checks an identifier's shape only and looks nothing up. This page offers none of the refused inputs (UX02-B09).", UX + " section 7 gap 4; packages/genoarch_models/README.md (SCOPE02-002)", SE),
        F("The AlphaFold Server registry row predates the TERMS01 reading; the proposals are not applied. The AlphaFold Server card follows TERMS01 and says so (UX02-B15).", UX + " section 7 gap 3; " + T01, SE),
        F("Open decision: when a model cannot be reached, one spec says ABSTAINED and another says FAILED.", M01 + " risk 2", SE),
    ),
}

BYOK = {
    "title": F("Hold a key in this tab (preview)", UX + " section 4", SE),
    "provider_model": "AlphaGenome 2",
    "lead": F("Your key, your quota, your terms. Your quota at the provider. The provider's terms, between you and the provider. This site does not pay for or pool these calls.", WF + " WF04", SE),
    "r1_truth": F("This release has no back end. The key stays in this tab and is sent nowhere. The run button stays off, and the reasons are listed in words below.", BUILD, SE),
    "bullets": L(
        F("It stays in this tab. Closing the tab, reloading, leaving the page or pressing Remove key removes it.", WF + " WF04", SE),
        F("It is never shown again, never saved, never put in a link, a log or an export.", WF + " WF04", SE),
        F("We do not test it now: entry makes no call. The first real run would test it.", WF + " WF04", SE)),
    "planned": F("Planned design, not built: a back end would see the key only while a request runs and would not keep it.", WF + " WF04", UV),
    "personal": F("Keys are personal. Sharing one may breach the provider's terms; read them first. Pasted a key somewhere by mistake? Revoke it at the provider first, then remove it here.", WF + " WF04", SE),
    "placeholder_note": F("In this preview, type only an obvious placeholder such as EXAMPLE-NOT-A-KEY. Do not paste a real key.", BUILD, SE),
    "label": F("Your AlphaGenome 2 key (preview: placeholder only)", WF + " WF04", SE),
    "help": F("Paste is allowed. Do not type a key into any other box.", WF + " WF04", SE),
    "empty_error": F("Enter a key first. Nothing was held.", BUILD, SE),
    "held_template": F("Key held in this tab for {model}. Added {time}. Used {n} times.", WF + " WF04", SE),
    "held_live": F("Key held in this tab for {model}.", UX + " section 10", SE),
    "removed_live": F("Key removed from this tab.", BUILD, SE),
    "left_notice": F("The key was removed because the page was left or reloaded.", WF + " WF04", SE),
    "idle_warning": F("The key will be removed in 5 minutes without use. Press Extend to keep it.", WF + " WF04", SE),
    "idle_expired": F("The key was removed after 60 minutes without use.", WF + " WF04", SE),
    "idle_minutes": 60,
    "idle_warn_minutes": 5,
    "idle_note": F("The 60-minute idle limit is a proposal (UX02-D03), not a decision.", UX + " section 11", UV),
    "redacted_token": "[key removed]",
}

RUN_PLAN = {
    "title": F("Plan the run (preview)", WF + " WF05", SE),
    "r1_reason": F("Off in this release: there is no back end, so nothing can be sent or run.", BUILD, SE),
    "reasons": {
        "no_case": F("No case is loaded, so there is no assembly to confirm. The assembly is never defaulted.", WF + " WF05", SE),
        "no_key": F("No key is held in this tab.", WF + " WF05", SE),
        "no_tissue": F("No tissue term is chosen.", WF + " WF05", SE),
        "no_cell": F("No cell-type term is chosen.", WF + " WF05", SE),
    },
    "button_label": "Start the run (off in this release)",
    "columns": ["Step", "Engine", "Paid by", "Credits per unit", "What leaves this site", "Provider limit"],
    "rows": [
        {"step": F("Missense table lookup", WF + " WF05", SE), "engine": F("AlphaMissense v3 (local table)", WF + " WF05", SE),
         "paid_by": F("Nobody (local table)", WF + " WF05", SE), "per_unit": F("unknown", WF + " WF05", UV),
         "leaves": F("Nothing: a local table", A2 + " section 2.1", SE), "limit": F("None", A2 + " section 2.1", SE)},
        {"step": F("Regulatory effect", WF + " WF05", SE), "engine": F("AlphaGenome 2 (API)", WF + " WF05", SE),
         "paid_by": F("Your key at the provider (your quota). Platform credits only for platform work.", UX + " section 5", SE),
         "per_unit": F("2 per variant in the simulation (an example price, not a real price)", SIM + " section 6; catalog step alphagenome_regulatory", UV),
         "leaves": F("Nothing in this release", BUILD, SE), "limit": F("not published", UX + " section 5", UV)},
        {"step": F("Cell response", WF + " WF05", SE), "engine": F("CellGemma E4B (tier P)", WF + " WF05", SE),
         "paid_by": F("Platform credits (planning)", WF + " WF05", SE), "per_unit": F("about 126 to 161 per condition (planning arithmetic; hardware UNVERIFIED; not measured)", CP + " step 13", UV),
         "leaves": F("Nothing in this release", BUILD, SE), "limit": F("None: own compute", A2 + " section 1", SE)},
        {"step": F("Structure", WF + " WF05", SE), "engine": F("AlphaFold Server", WF + " WF05", SE),
         "paid_by": F("Nothing (link-out)", WF + " WF05", SE), "per_unit": F("none: this site runs nothing", WF + " WF08", SE),
         "leaves": F("Nothing: you paste the text into the provider's page yourself", WF + " WF08", SE),
         "limit": F("30 jobs a day; 5,000 tokens a job", T01 + " T01-U068", SE)},
    ],
    "not_offered_row": F("Not offered: AlphaFold 3 weights, TxGemma (see the hub).", WF + " WF05", SE),
    "units_label": "Number of variants (synthetic example)",
    "tissue_label": "Tissue term (an ontology id; SYNTHETIC placeholder such as UBERON:9999999)",
    "cell_label": "Cell-type term (an ontology id; SYNTHETIC placeholder such as CL:9999999)",
}

CREDITS = {
    "title": F("Credits (simulation)", UX + " section 5; " + SIM, SE),
    "sim_key": "genoarch.sim.v1.state",
    "intro": F("This section reads the simulated credits that the simulation pages keep in this browser. It only reads them: it never changes them. It is hidden when those pages have left nothing here.", SIM + " section 3", SE),
    "banner": F("SIMULATION. These credits are example credits. No real account, no real payment.", SIM + " section 3", SE),
    "signed_out": F("The simulation has data in this browser, but nobody is signed in there. No balance is shown.", BUILD, SE),
    "billing_off": F("Billing is off. Credits are an allowance. Nothing is charged.", WF + " WF05", SE),
    "billing_on": F("In the simulation billing is switched on, with example credits. Nothing real is charged.", SIM + " section 3", SE),
    "funding_rule": F("Funding: free or promo credits only, because the step's terms are non-commercial.", WF + " WF05", SE),
    "insufficient": F("This run needs about {n} credits; your account has {m}. Nothing ran and nothing was charged.", UX + " section 6 W5", SE),
    "no_price": F("No price known; cannot estimate.", UX + " section 5", SE),
    "can_pay": {
        "promo": F("Anything.", UX + " section 6 W6; " + SIM + " section 3", SE),
        "free": F("Anything, including steps whose terms are non-commercial.", UX + " section 6 W6; " + SIM + " section 3", SE),
        "purchased": F("Not steps whose terms are non-commercial.", UX + " section 6 W6; " + SIM + " section 3", SE),
    },
    "example_price_per_variant": 2,
    "example_price_note": F("2 credits a variant is the simulation's example price, not a real price: UNVERIFIED.", SIM + " section 6 decision 5", UV),
    "hold_note": F("A hold is the most a run can cost. A rejection, outage or refusal releases it: Held 4. Charged 0. Released 4. Partial charges after a platform failure have no stated policy: UNVERIFIED.", UX + " section 5", UV),
    "default_units": 3,
    "max_units": 50,
}

STAMP = {
    "title": F("Provenance stamp (empty example)", UX + " section 7", SE),
    "intro": F("Every model-derived result would carry one visible line like this, with the full list in an evidence drawer and in every export. This is an empty example: no result exists, so no value is filled in.", UX + " section 7", SE),
    "empty_value": "(empty example: no result)",
    "rows": [
        {"field": F("Model, revision", UX + " section 7", SE), "adapter": "model_id, model_revision",
         "rule": F("Never a branch name such as main. If none is published: provider-served, revision not published. A hand-off: hand off, not executed.", UX + " section 7", SE)},
        {"field": F("Licence", UX + " section 7", SE), "adapter": "licence_class, licence_read_date",
         "rule": F("The class in words and the date a person read the terms.", UX + " section 7", SE)},
        {"field": F("Retrieved", UX + " section 7", SE), "adapter": "retrieval_date", "rule": F("Date of the call or the file.", UX + " section 7", SE)},
        {"field": F("Knowledge as of", UX + " section 7", SE), "adapter": "as_of (not in the adapter stamp yet: open gap UX02-B08)",
         "rule": F("A live keyed call reads: not applicable: live call, not replayable.", UX + " section 7", SE)},
        {"field": F("Who ran it", UX + " section 7", SE), "adapter": "call mode, credential reference",
         "rule": F("This site, on its own compute; You, on your key at the provider; You, elsewhere.", UX + " section 7", SE)},
        {"field": F("Rules that travel", UX + " section 7", SE), "adapter": "labels, taint, obligations",
         "rule": F("For example: cite the source, show the output-terms notice, no training of models, not for docking.", UX + " section 7", SE)},
        {"field": F("Ids", UX + " section 7", SE), "adapter": "adapter, adapter_version, registry_digest, input_hash, stamp",
         "rule": F("Behind a disclosure; the first 8 characters of the stamp sit in the line.", UX + " section 7", SE)},
        {"field": F("Synthetic", UX + " section 7", SE), "adapter": "synthetic", "rule": F("A SYNTHETIC banner when true.", UX + " section 7", SE)},
    ],
    "line_example": F("Model | revision | licence class, terms read on a date | retrieved on a date | knowledge as of, or not replayable | who ran it | stamp id (first 8 characters)", UX + " section 7", SE),
}

STATES = {
    "title": F("Abstained and unavailable states (example wording, nothing ran)", UX + " section 6", SE),
    "intro": F("Each message says what happened, whether anything was sent and whether anything was charged. Words in braces are slots that a connected release fills from the run. This is wording option A, the one UX02 recommends; option B is under test and is not shown.", UX + " section 6", SE),
    "items": [
        {"id": "W1", "code": "byok_missing", "label": "Not allowed", "text": F("{Model} was not run. It runs on your own key and none is held in this tab. Nothing was sent. Nothing was charged.", UX + " section 6 W1", SE)},
        {"id": "W2", "code": "key_rejected (proposed)", "label": "Not allowed", "text": F("{Provider} did not accept the key. It was removed from this tab. Nothing was charged. Check it in your own account, then add it again.", UX + " section 6 W2", SE)},
        {"id": "W3", "code": "nc_attestation_required; terms_required", "label": "Not allowed", "text": F("Before {Model} can run on your key, say what kind of organisation you work for. Nothing ran. You have not accepted version {v} of the notice for {Model}. Nothing ran.", UX + " section 6 W3", SE)},
        {"id": "W4", "code": "licence_forbids", "label": "Not allowed", "text": F("{predictor} was not used: its licence allows non-commercial use only and this run is {mode}.", UX + " section 6 W4", SE)},
        {"id": "W5", "code": "insufficient_credits", "label": "Not allowed", "text": F("This run needs about {n} credits; your account has {m}. Nothing ran and nothing was charged.", UX + " section 6 W5", SE)},
        {"id": "W6", "code": "purchased_funding", "label": "Not allowed", "text": F("This step can be paid only from free or promo credits. You have {n}. Nothing was charged.", UX + " section 6 W6 (proposed)", SE)},
        {"id": "W7", "code": "provider_limited (proposed)", "label": "Error (provider)", "text": F("Not retrieved: {Provider} is limiting requests on your key. Limits vary and are not published. Nothing was charged. Try this step again later.", UX + " section 6 W7", SE)},
        {"id": "W8", "code": "model_unavailable", "label": "Error (provider)", "text": F("Not retrieved: {Model} is not available right now. This card's other evidence is unchanged. Nothing was charged.", UX + " section 6 W8", SE)},
        {"id": "W9", "code": "NO_PREDICTOR_IN_DOMAIN", "label": "Declined to answer", "text": F("No calibrated predictor covers {consequence}; computational evidence (PP3/BP4) was not used. Shown for context only. Uncalibrated. Adds no points.", UX + " section 6 W9", SE),
         "does_not_mean": F("This does not mean the variant has no effect.", UX + " section 6 W9", SE), "would_change": L()},
        {"id": "W10", "code": "NO_GATED_EVIDENCE", "label": "Declined to answer", "text": F("Estimate withheld: no measured response exists and no model has been shown to beat a simple baseline for this kind of case.", UX + " section 6 W10", SE),
         "does_not_mean": F("It does not mean the cell state would not move.", WF + " WF07 e", SE),
         "would_change": L(F("A related-context screen.", WF + " WF07 e", SE), F("Calibration studies for this kind of case.", WF + " WF07 e", SE))},
        {"id": "W11", "code": "DECODER_MISMATCH (code only in the spec; wording proposed)", "label": "Declined to answer", "text": F("Not run: the expression decoder was built for a different measurement setup than your data, so its output would not be comparable.", UX + " section 6 W11", SE),
         "does_not_mean": F("unknown: UX02 gives no line for this state", UX + " section 6 W11", UV), "would_change": L()},
        {"id": "W12", "code": "hand-off, no file yet", "label": "Waiting", "text": F("Waiting for your file. This site did not run {Model} and cannot.", UX + " section 6 W12", SE)},
        {"id": "W13", "code": "no_docking_screening taint", "label": "Not allowed", "text": F("This file came from AlphaFold Server. Its terms bar use in docking or screening tools, so those steps will not take it. Nothing was sent anywhere.", UX + " section 6 W13", SE)},
        {"id": "W14", "code": "deny; needs_human", "label": "Not offered here; Not yet reviewed", "text": F("Not offered here. {One-sentence reason}. {What you can do instead}. Not yet reviewed. No person has read this provider's terms for this site, so it is not offered.", UX + " section 6 W14", SE)},
    ],
    "never": F("These messages never say invalid key, never lead with a status code, and never show the key. A rejected key is cleared at once and has no retry button; a provider limit keeps the key.", WF + " WF07", SE),
}

AFS = {
    "title": F("AlphaFold Server link-out: prepare text, then do it yourself", WF + " WF08", SE),
    "lead": F("This site prepares plain input text and instructions. It never signs in, submits, polls, or accepts a terms screen for you, and it opens nothing by itself.", WF + " WF08", SE),
    "banner": F("Non-commercial use only. Provider limits (its FAQ): 30 jobs a day; 5,000 tokens a job.", T01 + " T01-U064, T01-U068", SE),
    "format_note": F("The prepared text is this site's own plain text. It is not the provider's job-file format, and whether the provider accepts it is UNVERIFIED. Compare it with a request file the provider's page gives you.", WF + " WF08", UV),
    "sequence_label": "Protein sequence, one-letter codes (type or paste your own, or use the synthetic example)",
    "example_sequence": "ACDEFGHIKLMNPQRSTVWYACDE",
    "example_note": F("The example is SYNTHETIC: 24 residues in an invented order. It is not a real protein.", BUILD, SE),
    "token_limit": 5000,
    "size_note": F("Estimated size is a lower bound: one token per residue (the provider counts one per residue, base, ligand atom or ion).", T01 + " T01-U069", SE),
    "over_limit": F("This job may be larger than the provider's per-job limit.", WF + " WF08", SE),
    "after": F("Afterwards: this site does not accept, store or show the result. Keep it with you. Where you share it, show the provider's output-terms notice and cite Abramson et al. 2024. It must not feed docking or screening.", WF + " WF08", SE),
    "abramson": F("Abramson et al., Nature 630, 493-500 (2024), doi:10.1038/s41586-024-07487-w", A2 + " section 2.1", SE),
    "steps": L(F("Read the provider's terms yourself before submitting.", WF + " WF08", SE),
               F("Use your own account, for non-commercial work at an eligible body.", WF + " WF08", SE),
               F("Compare the file with a request file the provider's page gives you.", WF + " WF08", UV),
               F("Submit the job yourself.", WF + " WF08", SE)),
    "sheet_header": "Genoarch hand-off sheet. Plain text, not the provider's job-file format. Research use only. Prepared in your browser; nothing was sent.",
}

SOURCE_FILES = [A2, L02B, T01, UX, WF, M01, CP, SIM, BUILD, "plan/skills/udp-licence-register.md", "plan/skills/udp-evidence-honesty.md"]


def build() -> dict:
    return {
        "schema": "genoarch-model-hub",
        "schema_version": "1.0",
        "release": "R1 preview",
        "snapshot_date": "2026-12-23",
        "note": "Content of the Models and services page. Every field is {text, source, status}; the schema is stated in docs/impl/IMP21/README.md and checked by GenoarchModelHub.validateData. All example data is SYNTHETIC. No real key, account or price appears.",
        "statuses": ["VERIFIED_PRIMARY", "SECONDARY", "UNVERIFIED"],
        "source_files": SOURCE_FILES,
        "page": PAGE,
        "doors": DOORS,
        "entries": [dict(e, connected=False, status_line=NC) for e in ENTRIES],
        "byok": BYOK,
        "run_plan": RUN_PLAN,
        "credits": CREDITS,
        "stamp": STAMP,
        "states": STATES,
        "afs": AFS,
    }


def render_json(data: dict) -> str:
    return json.dumps(data, indent=1, ensure_ascii=True) + "\n"


def render_js(data: dict) -> str:
    body = json.dumps(data, separators=(",", ":"), ensure_ascii=True).replace("</", "<\\/")
    return ("/* Generated by tests/js/make_modelhub_data.py from web/data/model_hub.json. Do not edit by hand: a test regenerates it.\n"
            " * Content of the Models and services page, release R1 preview. No network, no key, no account. */\n"
            "(function (root) {\n  \"use strict\";\n  root.GenoarchModelHubData = " + body + ";\n"
            "  if (typeof module === \"object\" && module.exports) module.exports = root.GenoarchModelHubData;\n"
            "})(typeof globalThis !== \"undefined\" ? globalThis : this);\n")


def main(out_root: Path) -> None:
    data = build()
    (out_root / "web" / "data").mkdir(parents=True, exist_ok=True)
    (out_root / "web" / "js").mkdir(parents=True, exist_ok=True)
    (out_root / "web" / "data" / "model_hub.json").write_text(render_json(data))
    (out_root / "web" / "js" / "modelhub_data.js").write_text(render_js(data))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT)
