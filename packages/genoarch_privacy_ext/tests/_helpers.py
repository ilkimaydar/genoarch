"""Shared builders for the tests. Every value here is SYNTHETIC (no real person, record or corpus)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from genoarch_privacy.corpus import CorpusRecord, SliceOntology, make_corpus

AT = chr(64)
FIXTURES = Path(__file__).resolve().parent / "fixtures"
GOLDEN = Path(__file__).resolve().parent / "golden"
GOV_HASH = "6099c482dca0341ea442cd68ce0a256734a5781ade727fe8c587bbdf3ec7b207"
KEY = bytes(range(32))  # a fixed public test key: it protects nothing
OTHER_KEY = bytes(range(1, 33))
TERMS_A = ("HP:0001263", "HP:0001250", "HP:0000252")


def untemplate(node: Any) -> Any:
    """Put the at-sign back where a fixture holds the placeholder `{AT}`, so that no fixture file carries an address."""
    if isinstance(node, str):
        return node.replace("{AT}", AT)
    if isinstance(node, list):
        return [untemplate(x) for x in node]
    if isinstance(node, dict):
        return {k: untemplate(v) for k, v in node.items()}
    return node


def load_fixture(name: str) -> dict[str, Any]:
    doc = json.loads((FIXTURES / f"{name}.synthetic.json").read_text(encoding="utf-8"))
    assert doc["synthetic_notice"] == "SYNTHETIC, not a real person"
    return untemplate(doc)


def gov(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "governance_id": "gov_synth00201",
        "record_version": 1,
        "governance_hash": GOV_HASH,
        "data_class": "C2",
        "deid_method": "limited_data_set",
        "deployment_kind": "institution_hosted",
        "egress_ceiling": "E3",
        "processors_allowed": ["platform_worker"],
        "generative_model_use": "none",
        "contains": {
            "genotype_data": False,
            "phenotype_terms": True,
            "free_text": True,
            "dates": True,
            "images": False,
            "family_members": True,
            "includes_minors": True,
        },
        "reid_tau": 0.05,
    }
    for key, value in overrides.items():
        base[key] = {**base["contains"], **value} if key == "contains" else value
    return base


def request(
    text: Optional[str] = None,
    *,
    step: str = "E3",
    payload: str = "hpo",
    service: str = "platform_worker",
    fields: Optional[dict] = None,
    **gov_overrides: Any,
) -> dict[str, Any]:
    items = [{"id": "note_1", "lang": "en", "text": text}] if text is not None else []
    out: dict[str, Any] = {
        "case_id": "case_synth00201",
        "texts": items,
        "dest": {"step": step, "service": service, "payload": payload},
        "gov": gov(**gov_overrides),
    }
    if fields is not None:
        out["fields"] = fields
    return out


def phenopacket_fields(terms: tuple = TERMS_A, *, genes: tuple = (), variants: tuple = (), sex: Optional[str] = None) -> dict[str, Any]:
    subject: dict[str, Any] = {"id": "SYN-SUBJ-0001", "timeAtLastEncounter": {"age": {"iso8601duration": "P7Y"}}}
    if sex is not None:
        subject["sex"] = sex
    pp: dict[str, Any] = {"id": "PP-SYNTH-0001", "subject": subject, "phenotypicFeatures": [{"type": {"id": t}} for t in terms]}
    if genes:
        pp["interpretations"] = [{"diagnosis": {"genomicInterpretations": [{"gene": {"symbol": g}} for g in genes]}}]
    out: dict[str, Any] = {"phenopacket": pp}
    if variants:
        out["variants"] = [{"gene": g, "hgvs": h} for g, h in variants]
    return out


def toy_corpus(records: list[tuple], *, corpus_id: str = "TEST-CORPUS", date: str = "2026-01-01"):
    """A corpus of `(own terms, genes, sex)` triples over a toy ontology: HP:0000001 is the root and HP:1000001 to HP:1000009 are leaves under it.

    Leaves 1 to 4 sit under the root only; the organ-system class of leaf i is the root for i below 5 and the leaf itself otherwise.
    """
    closure = {"HP:0000001": [], **{f"HP:100000{i}": ["HP:0000001"] for i in range(1, 10)}}
    organs = {f"HP:100000{i}": ["HP:0000001"] if i < 5 else [f"HP:100000{i}"] for i in range(1, 10)}
    ontology = SliceOntology(closure, organs, {"kind": "toy"})
    recs = []
    for i, (own, genes, sex) in enumerate(records):
        closed = set(own)
        for term in own:
            closed |= ontology.closure_of(term) or set()
        recs.append(CorpusRecord(f"R{i + 1:06d}", frozenset(closed), frozenset(own), frozenset(genes), sex))
    return make_corpus(corpus_id, date, "toy", recs, ontology)
