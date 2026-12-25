"""Rendering of an S14 output for Step 15 (section 1: reasons not to proceed, each with source, version and date; coverage before flags).

`render_step15` returns plain data in the order a reader needs it: the notice, the headline, the coverage rows (what was and was not checked, with the next step
for each gap), then the flags. `render_text` writes the same content as text. Both pass every string they write through the never-imply lint and
refuse to return anything it rejects, so a rendering can never carry wording the output model would have refused.
"""

from __future__ import annotations

from typing import Any, Optional

from genoarch_schema import ResolveWith

from . import rules
from .models import Coverage, S14Output


class RenderRefused(ValueError):
    """A rendered string was rejected by the never-imply lint (a bug in a template, or a source term that the lint did not catch earlier)."""


def next_action(row: Coverage) -> Optional[str]:
    """The typed next step of a gap row (section 5, "Resolving gaps", feeds L4). Tokens in the SX1 list are reused; the others are this package's own
    (UNVERIFIED: the closed list of OD-044 was not read)."""
    if not row.is_gap:
        return None
    reason = row.reason or ""
    if row.status == "NOT_ASSESSED_ERROR":
        return "use_openfda_key" if reason == "quota" else "retry_later"
    if row.status == "NOT_ASSESSED_LICENCE":
        return "owner_decision_d1"
    if reason == "no_historical_release":
        return "choose_later_asof"
    if reason == "no_clingen_record":
        return "supply_carrier_evidence"
    if reason.startswith("Zero rows from a name-only join"):
        return "supply_exact_identifier"
    if reason.startswith("The trials module"):
        return "enable_trials_module"
    return None


def _next_text(row: Coverage) -> Optional[str]:
    if not row.is_gap:
        return None
    reason = row.reason or ""
    if reason in rules.NEXT_STEP_BY_REASON:
        return rules.NEXT_STEP_BY_REASON[reason]
    if reason.startswith("Zero rows from a name-only join"):
        return "Supply a UNII or an application number so the source can be joined by identifier."
    if reason.startswith("The trials module"):
        return "Switch the trials module on to read the registered trials."
    return rules.NEXT_STEP_BY_STATUS.get(row.status)


def resolves_with(output: S14Output) -> list[dict[str, str]]:
    """One `{source, action}` item per gap that has a typed next step. The action is validated as a `genoarch_schema.ResolveWith` token."""
    items: list[dict[str, str]] = []
    for row in output.coverage:
        action = next_action(row)
        if action is not None:
            ResolveWith(action=action)  # raises if the token is malformed
            items.append({"source": row.source, "action": action})
    return items


def _coverage_item(row: Coverage) -> dict[str, Any]:
    item: dict[str, Any] = {"source": row.source, "status": row.status}
    if row.status == "ASSESSED":
        item.update({"n_rows": row.n_rows, "pin": row.pin})
    else:
        item["message"] = row.message
        step = _next_text(row)
        if step:
            item["next_step"] = step
    return item


def render_step15(output: S14Output) -> dict[str, Any]:
    """The Step 15 block for one subject. Coverage comes first, and flags stay in the order of the output (level, then id), never by counts."""
    flags = [
        {
            "id": f.id,
            "kind": f.kind,
            "evidence_level": f.evidence_level,
            "applies_to": f.applies_to,
            "statement": f.statement,
            "source": f.source.name,
            "version": f.pin,
            "date": f.as_of_date,
            "licence_class": f.licence_class,
            "severity": f.severity.text or "not graded",
            **({"counts": f.counts} if f.counts else {}),
            **({"join": f.join} if f.join else {}),
        }
        for f in output.flags
    ]
    block: dict[str, Any] = {
        "research_use_only": True,
        "subject": {"kind": output.subject.kind, "name": output.subject.name, "direction": output.subject.direction},
        "notice": output.notice,
        "headline": output.summary.headline,
        "knowledge_asof": output.knowledge_asof,
        "coverage": [_coverage_item(c) for c in output.coverage],
        "flags": flags,
        "not_applicable_flags": [n.model_dump(mode="json") for n in output.not_applicable_flags],
        "resolves_with": resolves_with(output),
    }
    if output.direction_note:
        block["direction_note"] = output.direction_note
    if output.context_panel:
        block["context"] = [c.model_dump(mode="json") for c in output.context_panel]
    if output.share_alike_panel is not None:
        block["share_alike_panel"] = {
            **output.share_alike_panel.model_dump(mode="json"),
            "note": "Share-alike material; excluded from the headline and from every verdict.",
        }
    if output.regulatory_refs:
        block["regulatory_refs"] = [r.model_dump(mode="json") for r in output.regulatory_refs]
    _check_strings(block)
    return block


def render_text(output: S14Output) -> str:
    """The Step 15 block as text: notice, headline, coverage with next steps, flags, direction mismatches, context."""
    block = render_step15(output)
    lines = [block["notice"], "", block["headline"], ""]
    if "direction_note" in block:
        lines += [block["direction_note"], ""]
    n_ok = sum(1 for c in block["coverage"] if c["status"] == "ASSESSED")
    lines.append(f"Coverage ({n_ok} of {len(block['coverage'])} sources assessed):")
    for c in block["coverage"]:
        if c["status"] == "ASSESSED":
            lines.append(f"  assessed: {c['source']} ({c['n_rows']} {'row' if c['n_rows'] == 1 else 'rows'}; {c['pin']})")
        else:
            tail = f" Next step: {c['next_step']}" if "next_step" in c else ""
            lines.append(f"  {c['status'].lower().replace('_', ' ')}: {c['message']}{tail}")
    lines.append("")
    if block["flags"]:
        lines.append("Flags, in order of evidence level and then id (the level names where a record comes from, not how harmful it is):")
        for f in block["flags"]:
            lines.append(f"  {f['id']} [{f['evidence_level']}, applies to {f['applies_to']}] {f['statement']}")
            lines.append(
                f"      source: {f['source']}; version: {f['version']}; date: {f['date']}; licence class {f['licence_class']}; severity: {f['severity']}"
            )
    else:
        lines.append("Flags: none.")
    for n in block["not_applicable_flags"]:
        lines.append(
            f"  {n['id']} ({n['kind']}) applies to {n['applies_to']}, not to the subject's direction ({n['subject_direction']}); "
            "shown here only so it is not lost."
        )
    for c in block.get("context", []):
        lines.append(f"Context ({c['ref']}): {c['statement']}")
    text = "\n".join(lines).rstrip() + "\n"
    hits = rules.lint(text)
    if hits:
        raise RenderRefused(f"rendered text rejected by the never-imply lint: {', '.join(hits)}")
    return text


def _check_strings(node: Any) -> None:
    if isinstance(node, str):
        hits = rules.lint(node)
        if hits:
            raise RenderRefused(f"a rendered string was rejected by the never-imply lint: {', '.join(hits)}")
    elif isinstance(node, dict):
        for value in node.values():
            _check_strings(value)
    elif isinstance(node, list):
        for value in node:
            _check_strings(value)
