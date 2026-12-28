"""Canary audit of rows, logs, traces, caches, reports and exports (SF3 task F3-12, acceptance test AT-5; risk "the platform as leak path", section 12).

SF3 AT-5: 1,000 seeded canary strings in text, label, comments and Phenopacket fields; 0 occurrences afterwards in rows, logs, traces, caches, reports and
exports. This module plants them and scans the six sinks.

What is and is not audited. The sinks are filled by `run_reference_pipeline`, which is this package's own model of the writers that SF3 section 12 names
(A10's `case_record`, `audit_entry`, `api_cache` and `prov_event`; no A10 code exists, so this is an `integration shim`): the reports come from the real
`genoarch_privacy.assess`, the log lines from its `log_view`, the trace from a real `genoarch_prov.ProvenanceLog`, the exports from `egress_send`. A real
writer would be audited by passing its own sinks to `scan_sinks`. A clean result proves nothing unless the scanner can fail, so `leak=` seeds one
deliberate leak into a chosen sink and the tests require the scan to find it in every sink kind.

A canary is `zqc` plus ten characters of [0-9a-z], drawn from a seeded generator, so it is unique and cannot be a hexadecimal digest fragment. The scan is
case-insensitive and also looks for the hexadecimal encoding of each canary. It reports counts and canary numbers, never the canary text.
"""

from __future__ import annotations

import json
import random
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

from genoarch_privacy import assess, load_fixture_corpus, log_view, make_context, scoped_hmac, synthetic_label_table
from genoarch_privacy.assess import AssessContext
from genoarch_privacy.corpus import CorpusIndex
from genoarch_prov import ProvenanceLog

from ._common import HASH_SCOPE_ASSUMED, assumption_stamp
from .egress import EgressDeps, GateDecision, RecordingSender, egress_send

SEED = 20261225
CANARY_LENGTH = 10
PER_REQUEST = 10  # canaries planted in one request
SINK_KINDS = ("rows", "logs", "traces", "caches", "reports", "exports")
LOCATIONS = (
    "text_email",
    "text_name",
    "text_url",
    "text_mrn",
    "field_subject_id",
    "field_alternate_id",
    "field_created_by",
    "field_reference",
    "field_file_uri",
    "label",
)
_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"
_LETTERS = "abcdefghijklmnopqrstuvwxy"  # no z: a name canary stays one capitalised word of letters
_SCAN = re.compile(r"zqc[0-9a-z]{10}", re.IGNORECASE)
_HEX_SCAN = re.compile(r"7a7163(?:[0-9a-f]{2}){10}", re.IGNORECASE)
KEY = bytes(range(32))  # a fixed, public test key: it protects nothing
AT = chr(64)


def make_canaries(n: int, seed: int = SEED) -> tuple[str, ...]:
    """`n` unique canary strings, the same for the same seed. Every fifth one is letters only (a name canary needs a single capitalised word of
    letters); every other
    one holds at least one digit, because the ID rule of `genoarch_privacy` reads an MRN-like token only when it does (the first run of this audit found that:
    four of 1,000 digit-free MRN canaries stayed in the redacted text)."""
    rng = random.Random(seed)
    seen: set[str] = set()
    out: list[str] = []
    while len(out) < n:
        letters_only = len(out) % 5 == 1
        body = [rng.choice(_LETTERS if letters_only else _ALPHABET) for _ in range(CANARY_LENGTH)]
        if not letters_only and not any(ch.isdigit() for ch in body):  # the ID rule of genoarch_privacy reads an MRN-like token only when it holds a digit
            body[rng.randrange(CANARY_LENGTH)] = rng.choice("0123456789")
        token = "zqc" + "".join(body)
        if token not in seen:
            seen.add(token)
            out.append(token)
    return tuple(out)


def canary_request(group: tuple[str, ...], index: int) -> tuple[dict[str, Any], str]:
    """A request with ten canaries planted (text, Phenopacket fields) and the free-text label that stays on the device (a tenth). Returns `(request, label)`.

    The destination is an institution-hosted E3 export, the one place where nearly every checked path can be reached.
    """
    if len(group) != PER_REQUEST:
        raise ValueError(f"a group holds {PER_REQUEST} canaries")
    email, name, url, mrn, subject, alternate, creator, reference, file_uri, label = group
    text = (
        f"The child was seen with the mother. Dr {name.capitalize()} saw the child; contact {email}{AT}example.org, "
        f"see https://example.org/{url} or MRN {mrn}. "
        "Global developmental delay and seizures since infancy."
    )
    fields = {
        "phenopacket": {
            "id": f"PP-{subject}",
            "subject": {"id": subject, "alternateIds": [alternate], "timeAtLastEncounter": {"age": {"iso8601duration": "P7Y"}}},
            "phenotypicFeatures": [{"type": {"id": "HP:0001263"}}, {"type": {"id": "HP:0001250"}}],
            "metaData": {
                "created": "2026-03-14T10:00:00Z",
                "createdBy": creator,
                "phenopacketSchemaVersion": "2.0",
                "externalReferences": [{"id": "PMID:0000000", "description": reference}],
            },
            "files": [{"uri": f"file:///data/{file_uri}.cram", "individualToFileIdentifiers": {subject: file_uri}}],
        }
    }
    request = {
        "case_id": f"case_synth{index:05d}",
        "texts": [{"id": "note_1", "lang": "en", "text": text}],
        "fields": fields,
        "dest": {"step": "E3", "service": "platform_worker", "payload": "export"},
        "gov": {
            "governance_id": f"gov_synth{index:05d}",
            "record_version": 1,
            "data_class": "C2",
            "deid_method": "limited_data_set",
            "governance_hash": "6099c482dca0341ea442cd68ce0a256734a5781ade727fe8c587bbdf3ec7b207",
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
        },
    }
    return request, label


@dataclass
class Sinks:
    """Everything the pipeline wrote, as text. Each list holds one entry per write."""

    rows: list[str] = field(default_factory=list)
    logs: list[str] = field(default_factory=list)
    traces: list[str] = field(default_factory=list)
    caches: list[str] = field(default_factory=list)
    reports: list[str] = field(default_factory=list)
    exports: list[str] = field(default_factory=list)

    def texts(self) -> dict[str, str]:
        return {kind: "\n".join(getattr(self, kind)) for kind in SINK_KINDS}


@dataclass(frozen=True)
class AuditResult:
    canaries: int
    found: int  # distinct canaries found anywhere
    by_sink: Mapping[str, int]  # distinct canaries found per sink
    numbers: tuple[int, ...]  # canary numbers (positions) found, at most 20, never the text
    clean: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "canaries": self.canaries,
            "found": self.found,
            "by_sink": dict(self.by_sink),
            "numbers": list(self.numbers),
            "clean": self.clean,
            "assumed": assumption_stamp("D-SF3-1", "D-SF3-6"),
        }


def _decode_hex(token: str) -> str:
    try:
        return bytes.fromhex(token).decode("ascii")
    except (ValueError, UnicodeDecodeError):
        return ""


def scan_sinks(sinks: Sinks, canaries: tuple[str, ...]) -> AuditResult:
    """Count the canaries that appear in each sink: raw (any letter case) or hexadecimal-encoded. One pass per sink, so 1,000 canaries cost no more than 10."""
    index = {c.lower(): i for i, c in enumerate(canaries)}
    by_sink: dict[str, int] = {}
    found: set[int] = set()
    for kind, text in sinks.texts().items():
        hits = {index[m.group(0).lower()] for m in _SCAN.finditer(text) if m.group(0).lower() in index}
        hits |= {index[d] for m in _HEX_SCAN.finditer(text) if (d := _decode_hex(m.group(0)).lower()) in index}
        by_sink[kind] = len(hits)
        found |= hits
    return AuditResult(len(canaries), len(found), by_sink, tuple(sorted(found))[:20], not found)


def _allow_all(step: str, service: Optional[str], model_kind: Optional[str] = None) -> GateDecision:
    """The gate of the audit: the audit checks storage and logging, not F1's decision, so every call is allowed. `GovRecordGate` is tested apart."""
    return GateDecision(True, None, "allowed")


def run_reference_pipeline(
    canaries: tuple[str, ...],
    corpus: CorpusIndex,
    context: AssessContext,
    *,
    leak: Optional[str] = None,
    gate: Callable[..., GateDecision] = _allow_all,
) -> Sinks:
    """Plant the canaries ten to a request, run each request through `assess`, `log_view` and `egress_send`, and write only what this package's model of the
    platform would write. `leak` names a sink (one of SINK_KINDS) that receives the device-only label, to prove the scanner can fail."""
    if leak is not None and leak not in SINK_KINDS:
        raise ValueError("leak is one of " + ", ".join(SINK_KINDS))
    if len(canaries) % PER_REQUEST:
        raise ValueError(f"the number of canaries is a multiple of {PER_REQUEST}")
    sinks = Sinks()
    sender = RecordingSender()
    with tempfile.TemporaryDirectory() as tmp:
        log = ProvenanceLog(Path(tmp) / "prov.jsonl")
        for number in range(len(canaries) // PER_REQUEST):
            group = canaries[number * PER_REQUEST : (number + 1) * PER_REQUEST]
            request, label = canary_request(group, number)
            report = assess(request, corpus=corpus, context=context)
            view = log_view(report, KEY)
            token = scoped_hmac({"case": request["case_id"], "n": number}, KEY, "params_hash", scope=HASH_SCOPE_ASSUMED)
            sinks.reports.append(report.model_dump_json())
            sinks.logs.append(json.dumps(view, sort_keys=True))
            sinks.rows.append(
                json.dumps(
                    {"table": "case_record", "case_id": request["case_id"], "data_class": report.effective_class, "verdict": report.verdict}, sort_keys=True
                )
            )
            sinks.rows.append(
                json.dumps({"table": "audit_entry", "case_id": request["case_id"], "action": "assess", "after": {"label": report.label}}, sort_keys=True)
            )
            sinks.caches.append(json.dumps({"table": "api_cache", "params_hash": token, "verdict": report.verdict}, sort_keys=True))
            log.append(
                "report_emitted",
                run_id=f"run_audit{number:05d}",
                at="2026-12-25T00:00:00.000Z",
                stage="privacy",
                params_hash=token.split(":", 1)[1],
                detail={"verdict": report.verdict, "label": report.label, "spans": len(report.spans)},
            )
            deps = EgressDeps(gate=gate, corpus=corpus, context=context, sender=sender)
            result = egress_send(request, kind="export", deps=deps, accept_diff=True)
            sinks.exports.append(json.dumps({"decision": result.decision, "stage": result.stage}, sort_keys=True))
            if leak is not None:
                getattr(sinks, leak).append(json.dumps({"label": label}))
        sinks.traces.extend(Path(tmp, "prov.jsonl").read_text(encoding="utf-8").splitlines())
    sinks.exports.extend(json.dumps(r, sort_keys=True) for r in sender.requests)
    return sinks


def run_canary_audit(
    n: int = 1000,
    *,
    seed: int = SEED,
    leak: Optional[str] = None,
    corpus: Optional[CorpusIndex] = None,
    context: Optional[AssessContext] = None,
) -> AuditResult:
    """AT-5 on the reference pipeline: `n` canaries (a multiple of ten), seeded, over the SYNTHETIC corpus and label table unless others are given."""
    canaries = make_canaries(n, seed)
    sinks = run_reference_pipeline(canaries, corpus or load_fixture_corpus(), context or make_context(table=synthetic_label_table()), leak=leak)
    return scan_sinks(sinks, canaries)
