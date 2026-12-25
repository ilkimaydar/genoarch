"""The abstention ledger: two independent passes that must agree (S17 section 4.1, after S15's two-pass design).

Pass one (`adapter_entries`) knows where each stage keeps its abstentions, verdicts and lanes. Pass two (`blind_pointers`) knows nothing about any
stage: it walks
every record and flags anything that looks like an abstention, a withheld gate, an abstaining verdict, a non-answer status or an untestable lane. Assembly stops
(`LEDGER`) if the two disagree, or if the ledger a report lists differs from either, so an adapter that misses a new nested shape cannot hide a limit.
Abstention shapes are told apart with `genoarch_interop.detect_shape` (the five shapes of V01 finding F15); a shape that fits none is refused, not guessed.
"""

from __future__ import annotations

from typing import Any, Iterator, Mapping, Optional

from genoarch_interop import detect_shape
from genoarch_interop.abstention import ConversionError

from .constants import ABSTAIN_VERDICTS, BAD_STATUS
from .inputs import Views
from .model import Envelope
from .templates import TemplateSet


def walk(node: Any, pointer: str = "") -> Iterator[tuple[str, Any]]:
    """Every node of a JSON-like tree with its pointer, parents first."""
    yield pointer, node
    if isinstance(node, dict):
        for field, value in node.items():
            yield from walk(value, f"{pointer}/{field}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from walk(value, f"{pointer}/{index}")


def _num(value: Any) -> str:
    return f"{value:g}" if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)


def abstention_fields(raw: Mapping[str, Any]) -> tuple[str, str, Optional[str]]:
    """(code, message, resolves_with) of an abstention in any of the five shapes. An unknown shape raises `ConversionError`."""
    shape = detect_shape(raw)
    if shape == "a10":
        return str(raw.get("reason")), str(raw.get("detail")), _first_action(raw.get("next_action"))
    if shape == "reason_detail_code":
        return str(raw.get("detail_code") or raw.get("reason")), str(raw.get("message")), _first_action(raw.get("resolves_with"))
    code = raw.get("code") if shape != "code_reason_message_resolves" else raw.get("code") or raw.get("reason")
    return str(code), str(raw.get("message")), _first_action(raw.get("resolves_with"))


def _first_action(value: Any) -> Optional[str]:
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value:
        first = value[0]
        if isinstance(first, str):
            return first
        if isinstance(first, Mapping) and isinstance(first.get("action"), str):
            return first["action"]
    return None


def adapter_entries(views: Views, templates: TemplateSet) -> dict[str, dict[str, Any]]:
    """Pass one: the ledger entries of the stages, keyed by source pointer."""
    out: dict[str, dict[str, Any]] = {}

    def add(stage: str, pointer: str, kind: str, code: Optional[str], message: str, resolves: Optional[str] = None, subject: Optional[str] = None) -> None:
        where = f"{stage}{pointer.rstrip('/')}"
        out[where] = {"stage": stage, "kind": kind, "code": code, "message": message, "resolves_with": resolves, "source_pointer": where, "subject": subject}

    def add_abstention(stage: str, pointer: str, raw: Mapping[str, Any], subject: Optional[str] = None) -> None:
        try:
            code, message, resolves = abstention_fields(raw)
        except ConversionError:
            code, message, resolves = None, "an abstention in a shape this report does not read", None
        add(stage, pointer, "abstention", code, message, resolves, subject)

    for stage, env in views.by.items():
        if env.status in BAD_STATUS:
            add(stage, "", "status", env.status, templates.render("limit.stage_status", stage=stage, status=env.status))
        for i, raw in enumerate(env.abstentions):
            add_abstention(stage, f"/abstentions/{i}", raw)
    gate = views.s05.gate
    if gate is not None and not gate.answered:
        add(
            "S05",
            "/payload/gate",
            "gate",
            gate.withheld_because,
            templates.render("limit.gate_withheld", confidence=_num(gate.confidence), threshold=_num(gate.threshold)),
        )
    for i, item in enumerate(views.s06.verdicts):
        if item.verdict in ABSTAIN_VERDICTS:
            add(
                "S06",
                f"/payload/verdicts/{i}",
                "verdict",
                item.verdict,
                templates.render("limit.verdict_abstained", stage="S06", verdict=item.verdict, subject=item.gene),
                None,
                item.gene,
            )
        for j, raw in enumerate(item.abstentions):
            add_abstention("S06", f"/payload/verdicts/{i}/abstentions/{j}", raw, item.gene)
    if views.s07.verdict in ABSTAIN_VERDICTS:
        add("S07", "/payload", "verdict", views.s07.verdict, templates.render("limit.verdict_abstained_stage", stage="S07"))
    for k, raw in enumerate(views.s07.abstentions):
        add_abstention("S07", f"/payload/abstentions/{k}", raw)
    for i, cand in enumerate(views.s07.candidates):
        for j, lane in enumerate(cand.lanes):
            if lane.get("outcome") == "not_testable":
                add(
                    "S07",
                    f"/payload/candidates/{i}/lanes/{j}",
                    "lane",
                    "not_testable",
                    templates.render("limit.lane_not_testable", stage="S07", lane=str(lane.get("lane")), reason=str(lane.get("reason"))),
                    None,
                    cand.id,
                )
    if views.s08.abstention:
        add_abstention("S08", "/payload/abstention", views.s08.abstention)
    if views.s08.status in BAD_STATUS or views.s08.cascade_status in BAD_STATUS:
        add("S08", "/payload", "status", views.s08.status or views.s08.cascade_status, templates.render("limit.status_not_answer", stage="S08"))
    return out


def blind_pointers(by: Mapping[str, Envelope]) -> set[str]:
    """Pass two: pointers of everything that looks like an abstention or limit, found without knowing any stage's layout."""
    found: set[str] = set()
    for stage, env in by.items():
        for pointer, node in walk(env.model_dump(mode="json")):
            if not isinstance(node, dict):
                continue
            here = f"{stage}{pointer}"
            for field, value in node.items():
                if field == "abstentions" and isinstance(value, list):
                    found.update(f"{here}/abstentions/{i}" for i in range(len(value)))
                elif field == "abstention" and value:
                    found.add(f"{here}/abstention")
                elif (field == "answered" and value is False) or (field == "withheld_because" and value):
                    found.add(here)
                elif field == "verdict" and value in ABSTAIN_VERDICTS:
                    found.add(here)
                elif field.endswith("status") and value in BAD_STATUS:
                    found.add(here)
                elif field == "outcome" and value == "not_testable":
                    found.add(here)
    return found


def ledger_agrees(adapter: Mapping[str, Any], blind: set[str], listed: set[str]) -> tuple[list[str], list[str]]:
    """(missing, extra) pointers: what the blind pass found that the report does not list or the adapter missed, and what the report lists without a source."""
    missing = sorted((blind - listed) | (blind - set(adapter)))
    extra = sorted((listed - blind) | (set(adapter) - blind))
    return missing, extra
