"""The abstention ledger in two passes, the coverage matrix and the UNVERIFIED register (S15 sections 4.2 and 4.3).

Stages keep abstentions in different places: a list, a gate, a verdict, a decision, a state flag, a single object or typed coverage rows. The
``scan`` pass is stage-blind: it finds anything shaped like an abstention in an envelope. The ``adapt`` pass reads only the documented locations of each
stage (``DOCUMENTED``, a table of pointer patterns). ``check_ledger`` requires equal pointer sets, so a stage that adds a location the table does not
know, a deleted upstream abstention or an invented ledger entry stops assembly with the ``LEDGER`` refusal until the table is updated (S15 section 7).

The table below is written from the shapes found in the SYNTHETIC example envelopes of the specification, not from the stage specifications:
production adapters for S01 to S14 (S15 task 2) are not built, and a real stage may keep an abstention where this table does not look. That is exactly
what the scan is for.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

from .dossier import Cell, Coverage, CoverageRow, LedgerEntry, Pin, Resolves, StageEnvelope, UnverifiedEntry
from .models import Measured
from .vocab import S15_STAGES

ABSTENTION_KEYS = ("abstentions", "abstention", "abstain")
VERDICTS = ("abstain", "unassessable")
DECISIONS = ("abstain", "abstained")
FLAG_RE = re.compile(r"^(?:UNRESOLVED_ANCESTRY|NOT_ASSESSABLE|NOT_ASSESSED(?:_[A-Z]+)?|ASOF_APPROXIMATE|OFF_LICENCE)$")
KEYED_FLAGS = {("asof_exactness", "approximate"): "ASOF_APPROXIMATE"}  # a lower-case state that stands for a flag
STATE_KEYS = ("state", "status")  # a flag held under one of these keys is reported at its parent (the thing that carries the state)
STAGE_STATUS_HITS = ("SKIPPED", "FAILED", "BLOCKED", "DENIED")

# Documented locations per stage (pointer patterns, "*" is one path segment). Every stage keeps its list at /abstentions.
DOCUMENTED: Dict[str, Tuple[str, ...]] = {
    "S01": (),
    "S02": (),
    "S03": ("/payload/variants/*/freq",),
    "S04": (),
    "S05": ("/payload/gate",),
    "S06": ("/payload/verdicts/*/abstentions/*",),
    "S07": (),
    "S08": (),
    "S09": ("/payload/outputs/*/abstentions/*", "/payload/outputs/*/negative_evidence/*", "/payload/outputs/*/decision"),
    "S10": ("/payload/gate",),
    "S11": (
        "/payload/outputs/*/abstentions/*",
        "/payload/outputs/*/negative_evidence/*",
        "/payload/outputs/*/run_flags/asof_exactness",
        "/payload/outputs/*/decision",
    ),
    "S12": ("/payload/abstentions/*",),
    "S13": ("/payload/abstention",),
    "S14": ("/payload/outputs/*/coverage/*",),
}
ENVELOPE_LIST = "/abstentions/*"


def _walk(node: Any, pointer: str = "") -> Iterator[Tuple[str, Any]]:
    """Every node of a JSON-like tree with its pointer, parents first."""
    yield pointer, node
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _walk(value, f"{pointer}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk(value, f"{pointer}/{index}")


def _matches(pointer: str, pattern: str) -> bool:
    p, q = pointer.strip("/").split("/"), pattern.strip("/").split("/")
    return len(p) == len(q) and all(b == "*" or a == b for a, b in zip(p, q))


def scan(envelope: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """The stage-blind pass: ``{pointer: info}`` for everything in the envelope that is shaped like an abstention, a gate that withheld, a flagged state
    or a stage that did not run. A hit that a descendant hit explains is dropped (a verdict that holds its own abstention list, a decision that has one)."""
    hits: Dict[str, Dict[str, Any]] = {}
    for pointer, node in _walk(dict(envelope)):
        if isinstance(node, dict):
            for name in ABSTENTION_KEYS:
                value = node.get(name)
                if isinstance(value, list):
                    for i, item in enumerate(value):
                        hits[f"{pointer}/{name}/{i}"] = {"kind": "abstention", "node": item}
                elif isinstance(value, dict) and value:
                    hits[f"{pointer}/{name}"] = {"kind": "abstention", "node": value}
            has_list = any(node.get(name) for name in ABSTENTION_KEYS)
            if node.get("answered") is False:
                hits[pointer] = {"kind": "gate_withheld", "node": node}
            elif node.get("verdict") in VERDICTS and not has_list:
                hits[pointer] = {"kind": "abstention", "node": node}
            elif node.get("decision") in DECISIONS and not has_list:
                hits[f"{pointer}/decision"] = {"kind": "abstention", "node": node}
        elif isinstance(node, str) and pointer:
            parent, _, leaf = pointer.rpartition("/")
            code = KEYED_FLAGS.get((leaf, node)) or (node if FLAG_RE.match(node) else None)
            if code:
                where = parent if leaf in STATE_KEYS and (leaf, node) not in KEYED_FLAGS else pointer
                hits[where] = {"kind": "state_flag", "node": code}
    pointers = sorted(hits)
    for p in pointers:
        if any(q != p and q.startswith(p + "/") for q in pointers) and hits[p]["kind"] != "gate_withheld":
            hits.pop(p, None)
    status = envelope.get("status")
    if status in STAGE_STATUS_HITS + ("ABSTAINED",) and not hits:
        hits["/status"] = {"kind": "skip", "node": status}  # a stage that did not run must leave an entry
    return hits


def _resolves(items: Any, stage: str) -> List[Resolves]:
    out: List[Resolves] = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        quantity = item.get("quantity")
        measured = None
        if isinstance(quantity, (int, float)) and not isinstance(quantity, bool):
            measured = Measured(value=quantity, unit="as_stated", prov=[f"ledger:{stage}"], label="reported_by_source")
        out.append(
            Resolves(action=str(item.get("action") or item.get("detail") or item.get("kind") or "unspecified"), kind=item.get("kind"), quantity=measured)
        )
    return out


def _at(envelope: Any, parts: Sequence[str]) -> Any:
    node = envelope
    for part in parts:
        if isinstance(node, dict):
            node = node.get(part)
        elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        else:
            return None
    return node


def _name_of(node: Any) -> Optional[str]:
    """The gene symbol or compound name a dict stands for, by the shapes the example envelopes use."""
    if not isinstance(node, dict):
        return None
    if isinstance(node.get("gene"), str):
        return node["gene"]
    target = node.get("target")
    if isinstance(target, dict) and isinstance(target.get("gene"), dict) and isinstance(target["gene"].get("symbol"), str):
        return target["gene"]["symbol"]
    subject = node.get("subject")
    if isinstance(subject, dict):
        compound = subject.get("compound")
        if isinstance(compound, dict) and compound.get("names"):
            return str(compound["names"][0])
        if isinstance(subject.get("gene"), dict) and isinstance(subject["gene"].get("symbol"), str):
            return subject["gene"]["symbol"]
    return None


def _subject(envelope: Mapping[str, Any], pointer: str) -> str:
    """The nearest enclosing gene or compound of a pointer, else ``case``."""
    parts = [p for p in pointer.strip("/").split("/") if p]
    for cut in range(len(parts), -1, -1):
        name = _name_of(_at(envelope, parts[:cut]))
        if name:
            return name
    return "case"


def _entry_fields(stage: str, pointer: str, info: Mapping[str, Any], envelope: Mapping[str, Any]) -> Dict[str, Any]:
    node = info["node"]
    kind = info["kind"]
    subject = _subject(envelope, pointer)
    if isinstance(node, dict):
        code = node.get("code") or node.get("detail_code") or node.get("withheld_because") or node.get("reason") or node.get("decision") or node.get("verdict")
        message = node.get("message")
        if message is None:
            message = f"Upstream {kind.replace('_', ' ')} at {pointer}: {code}." if code else f"Upstream {kind.replace('_', ' ')} at {pointer}."
        resolves = _resolves(node.get("resolves_with") or node.get("next_evidence"), stage)
        if kind == "gate_withheld":
            code = node.get("detail_code") or node.get("reason") or code
    elif kind == "state_flag":
        code, message, resolves = str(node), f"Upstream flag {node} at {pointer}.", []
    else:
        code, message, resolves = str(node), f"The stage status is {node}.", []
    return {
        "stage": stage,
        "kind": kind,
        "code": str(code) if code is not None else None,
        "message": str(message),
        "resolves_with": resolves,
        "subject": subject,
    }


def adapt(envelopes: Sequence[StageEnvelope]) -> List[LedgerEntry]:
    """The adapter pass: entries for the documented locations of each stage, in stage order then pointer order, ids ``L001`` upward."""
    entries: List[LedgerEntry] = []
    for env in sorted(envelopes, key=lambda e: e.stage):
        raw = env.model_dump(mode="json")
        hits = scan(raw)
        patterns = (ENVELOPE_LIST,) + DOCUMENTED.get(env.stage, ())
        for pointer in sorted(hits, key=_pointer_order):
            if any(_matches(pointer, pat) for pat in patterns) or (pointer == "/status" and "/status" in patterns):
                fields = _entry_fields(env.stage, pointer, hits[pointer], raw)
                entries.append(LedgerEntry(ledger_id=f"L{len(entries) + 1:03d}", source_pointer=f"{env.stage}:{pointer}", **fields))
    return entries


def _pointer_order(pointer: str) -> Tuple[Any, ...]:
    return tuple((0, int(part), "") if part.isdigit() else (1, 0, part) for part in pointer.strip("/").split("/"))


def scan_pointers(envelopes: Sequence[StageEnvelope]) -> List[str]:
    """Pointers of every abstention-shaped node, as ``stage:/pointer``, for the equality check."""
    out: List[str] = []
    for env in envelopes:
        for pointer in scan(env.model_dump(mode="json")):
            out.append(f"{env.stage}:{pointer}")
    return sorted(out)


def check_ledger(envelopes: Sequence[StageEnvelope], ledger: Sequence[LedgerEntry]) -> Optional[Tuple[int, int, str]]:
    """``None`` when the ledger pointer set equals the scan set; else ``(n missing from the ledger, m with no upstream source, first pointer)``."""
    seen = set(scan_pointers(envelopes))
    listed = {e.source_pointer for e in ledger}
    missing, invented = sorted(seen - listed), sorted(listed - seen)
    if not missing and not invented:
        return None
    return len(missing), len(invented), (missing or invented)[0]


GENE_NODES = {"S06": "/payload/verdicts/*", "S09": "/payload/outputs/*", "S10": "/payload", "S11": "/payload/outputs/*", "S14": "/payload/outputs/*"}
STATUS_STATE = {"SUCCEEDED": "answered", "ABSTAINED": "abstained", "SKIPPED": "skipped", "FAILED": "failed", "DENIED": "failed", "BLOCKED": "failed"}


def _nodes(envelope: Mapping[str, Any], pattern: str) -> List[Tuple[str, Any]]:
    return [(pointer, node) for pointer, node in _walk(dict(envelope)) if pointer and _matches(pointer, pattern)]


def _gene_state(stage: str, node: Mapping[str, Any], default: str) -> str:
    """The state a per-gene node reports, by the shapes of the example envelopes (verdict, decision or gate)."""
    if stage == "S06":
        return "abstained" if node.get("verdict") in VERDICTS else "answered"
    if stage == "S09":
        return "abstained" if node.get("decision") in DECISIONS else "answered"
    if stage == "S10":
        return "answered" if (node.get("gate") or {}).get("answered") else "abstained"
    if stage == "S11":
        return {"abstain": "abstained", "not_applicable": "not_applicable"}.get(str(node.get("decision")), "answered")
    return default


def build_coverage(envelopes: Sequence[StageEnvelope], ledger: Sequence[LedgerEntry], genes: Sequence[str]) -> Coverage:
    """The coverage matrix of the case and each gene by S01 to S14. A cell links to its ledger entries. Stages S06, S09, S10, S11 and S14 report per
    gene (the gene's own node), S12 and S13 per gene they ran for, the other stages once for the case (S15 section 4.2)."""
    envs = {e.stage: e for e in envelopes}
    raw = {stage: env.model_dump(mode="json") for stage, env in envs.items()}
    rows = []
    for subject in ["case", *dict.fromkeys(genes)]:
        cells: Dict[str, Cell] = {}
        for stage in S15_STAGES:
            env = envs[stage]
            base = STATUS_STATE[env.status]
            stage_ids = [e.ledger_id for e in ledger if e.stage == stage]
            if stage in ("S12", "S13"):
                if subject == "case":
                    cells[stage] = Cell(state="not_applicable", ledger_ids=[])
                elif env.status == "SKIPPED" or subject in (env.ran_for or []):
                    cells[stage] = Cell(state=base, ledger_ids=stage_ids)  # type: ignore[arg-type]
                else:
                    cells[stage] = Cell(state="not_run", ledger_ids=[])
            elif stage in GENE_NODES:
                if subject == "case":
                    cells[stage] = Cell(state="not_applicable", ledger_ids=[])
                    continue
                hit = next((p for p, _ in _nodes(raw[stage], GENE_NODES[stage]) if _subject(raw[stage], p) == subject), None)
                if hit is None:
                    cells[stage] = Cell(
                        state="skipped" if env.status == "SKIPPED" else "not_run",
                        ledger_ids=[e.ledger_id for e in ledger if e.stage == stage and e.subject == "case"],
                    )
                    continue
                prefix = f"{stage}:{hit}"
                ids = [e.ledger_id for e in ledger if e.stage == stage and (e.source_pointer == prefix or e.source_pointer.startswith(prefix + "/"))]
                state = _gene_state(stage, _at(raw[stage], [p for p in hit.split("/") if p]), base)
                cells[stage] = Cell(state="answered_with_flags" if state == "answered" and ids else state, ledger_ids=ids)  # type: ignore[arg-type]
            else:
                if subject != "case":
                    cells[stage] = Cell(state="not_applicable", ledger_ids=[])
                    continue
                cells[stage] = Cell(state="answered_with_flags" if base == "answered" and stage_ids else base, ledger_ids=stage_ids)  # type: ignore[arg-type]
        rows.append(CoverageRow(subject=subject, cells=cells))  # type: ignore[arg-type]
    return Coverage(stages=list(S15_STAGES), rows=rows)  # type: ignore[arg-type]


def build_unverified_register(
    pins: Sequence[Pin], envelopes: Sequence[StageEnvelope], blocks: Sequence[Any], regulatory_rows: Sequence[Any]
) -> List[UnverifiedEntry]:
    """Everything marked UNVERIFIED, with pointer and reason (S15 section 4.3): the token in a stage string, a pin that is not verified or whose date
    is only observed or unknown, a block's ``UNVERIFIED:<scope>:<reason>`` flags, and regulatory rows not checked against a primary source."""
    items: List[Tuple[str, str, str]] = []
    for pin in sorted(pins, key=lambda p: p.pin_id):
        if pin.date_quality != "release":
            items.append((f"pin:{pin.pin_id}/date_quality", "S15", f"release date not established ({pin.date_quality})"))
        if not pin.verified:
            items.append((f"pin:{pin.pin_id}/verified", "S15", "pin not verified"))
        if not pin.licence_verified:
            items.append((f"pin:{pin.pin_id}/licence_verified", "S15", "licence not verified"))
    for env in envelopes:
        for pointer, node in _walk(env.model_dump(mode="json")):
            if isinstance(node, str) and "UNVERIFIED" in node:
                items.append((f"{env.stage}:{pointer}", env.stage, "UNVERIFIED stated in a stage string"))
    for block in blocks:
        for index, flag in enumerate(block.unverified):
            items.append((f"{block.stage}:/unverified/{index}", block.stage, flag))
    for row in regulatory_rows:
        if not row.verified:
            items.append((f"reg:{row.id}/verified", "S15", "regulatory row not checked against a primary source"))
        if not row.signed_off:
            items.append((f"reg:{row.id}/signed_off", "S15", "regulatory row has no reviewer sign-off"))
    return [UnverifiedEntry(unverified_id=f"U{i + 1:03d}", pointer=p, stage=s, reason=r) for i, (p, s, r) in enumerate(items)]
