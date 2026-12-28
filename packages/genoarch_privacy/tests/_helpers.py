"""Shared builders for the tests: requests, the example fixtures and small corpora. All content is SYNTHETIC."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Optional

from genoarch_privacy.corpus import CorpusRecord, SliceOntology, make_corpus

AT = chr(64)
FIXTURES = Path(__file__).resolve().parent / "fixtures"
GOV_HASH = "6099c482dca0341ea442cd68ce0a256734a5781ade727fe8c587bbdf3ec7b207"
EXAMPLE_NAMES = ("a_pass_reduced", "b_abstain_profile_uncovered", "c_abstain_class_contradiction", "d_abstain_identifiers_remain")
NOTE_A = (
    "Pat Testcase (MRN SYN-0000), seen 2026-03-14 at Example Children's Hospital, Exampleville; mother 555-0100, pat.testcase" + AT + "example.org. "
    "Age 7 y. Global developmental delay, seizures and microcephaly since infancy; features overlap Cornelia de Lange syndrome."
)
TERMS_A = ("HP:0001263", "HP:0001250", "HP:0000252")


def _untemplate(node: Any) -> Any:
    if isinstance(node, str):
        return node.replace("{AT}", AT)
    if isinstance(node, list):
        return [_untemplate(x) for x in node]
    if isinstance(node, dict):
        return {k: _untemplate(v) for k, v in node.items()}
    return node


def load_example(name: str) -> dict[str, Any]:
    """`{"request": ..., "spec_report": ...}` of one SF3 worked example, with the address put back."""
    return _untemplate(json.loads((FIXTURES / "examples" / f"sf3_{name}.json").read_text(encoding="utf-8")))


def gov(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "governance_id": "gov_synth00201", "record_version": 1, "governance_hash": GOV_HASH, "data_class": "C2", "deid_method": "limited_data_set",
        "deployment_kind": "institution_hosted", "egress_ceiling": "E3", "processors_allowed": [], "generative_model_use": "none",
        "contains": {
            "genotype_data": False, "phenotype_terms": True, "free_text": True, "dates": True, "images": False, "family_members": True, "includes_minors": True,
        },
        "reid_tau": 0.05,
    }
    for key, value in overrides.items():
        if key == "contains":
            base["contains"] = {**base["contains"], **value}
        else:
            base[key] = value
    return base


def request(
    text: Optional[str] = None, *, step: str = "E3", payload: str = "text", fields: Optional[dict] = None, texts: Optional[list] = None, **gov_overrides: Any,
) -> dict[str, Any]:
    """A valid request mapping. `text` becomes one text with id note_1; `texts` replaces the list."""
    items = texts if texts is not None else ([{"id": "note_1", "lang": "en", "text": text}] if text is not None else [])
    dest = {"step": step, "service": "platform_worker", "payload": payload}
    out: dict[str, Any] = {"case_id": "case_synth00201", "texts": items, "dest": dest, "gov": gov(**gov_overrides)}
    if fields is not None:
        out["fields"] = fields
    return out


def phenopacket_fields(terms: tuple = TERMS_A, *, genes: tuple = (), extra: Optional[dict] = None, sex: Optional[str] = "FEMALE") -> dict[str, Any]:
    """A small Phenopacket v2 `fields` mapping. `sex=None` leaves the sex out, which matters: a stated sex only matches corpus records that record one."""
    subject: dict[str, Any] = {"id": "SYN-SUBJ-0001", "timeAtLastEncounter": {"age": {"iso8601duration": "P7Y"}}}
    if sex is not None:
        subject["sex"] = sex
    pp: dict[str, Any] = {
        "id": "PP-SYNTH-0001",
        "subject": subject,
        "phenotypicFeatures": [{"type": {"id": t, "label": "x"}} for t in terms],
        "metaData": {"created": "2026-03-14T10:00:00Z", "phenopacketSchemaVersion": "2.0"},
    }
    if genes:
        pp["interpretations"] = [{"diagnosis": {"genomicInterpretations": [{"gene": {"symbol": g}} for g in genes]}}]
    if extra:
        pp.update(extra)
    return {"phenopacket": pp}


def deep(obj: Any) -> Any:
    return copy.deepcopy(obj)


def small_corpus(records: list[tuple], *, corpus_id: str = "TEST-CORPUS", date: str = "2026-01-01"):
    """A corpus of `(own terms, genes, sex)` triples over a toy ontology: HP:0000001 is the root and HP:1000001..HP:1000009 are leaves under it."""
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


def detections(ctx, text: str) -> list[tuple[str, str, str, str]]:
    """`(surface, class, action, rule)` of every resolved detection in one text."""
    from genoarch_privacy.detect import detect_text

    return [(text[h.start:h.end], h.cls, h.action, h.rule) for h in detect_text(text, ctx.detect)]


def redacted_at_e0(ctx, text: str, **kwargs) -> str:
    """The redacted text of one note assessed at step E0, where no abstention applies."""
    from genoarch_privacy.assess import assess

    report = assess(request(text, step="E0", **kwargs), context=ctx)
    return report.redacted[0].text
