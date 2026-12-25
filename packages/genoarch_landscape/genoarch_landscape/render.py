"""Rendering for the dossier (spec section 1 and 5; task B13): a section dictionary and Markdown, from validated outputs only.

Every sentence is a fixed template from `templates` or a closed-vocabulary word; every number is printed with its source, version, retrieval time and
as-of date (a
number without them raises `UndatedKnowledgeError`, so nothing undated can be printed). The renderer reads outputs only, never an input, so a case id
or a local variant
cannot reach it. The section is shaped like the Step 17 dossier sections (status, evidence rows with source and as-of date, limits text) but is not wired into
`genoarch_dossier`, whose section registry covers S01 to S16 (integration shim: proposed in PATCH_NOTES).
"""

from __future__ import annotations

from typing import Any, Optional

from .dated import dated_numbers
from .engine import LandscapeRun, PopulationRun
from .models import LandscapeOutput, PopulationOutput
from .templates import fill
from .vocab import RUO

TITLE = "Indication and unmet-need landscape (S21)"


def _esc(text: Any) -> str:
    """Escape Markdown so that a label cannot make a link, emphasis, a table break or HTML."""
    out = str(text)
    for char in ("\\", "`", "*", "_", "[", "]", "<", ">", "|", "#"):
        out = out.replace(char, "\\" + char)
    return out


def _numbers(output: Any) -> list[dict[str, Any]]:
    return [
        {
            "label": n.label,
            "value": n.value,
            "qualifier": n.qualifier,
            "source": n.resource,
            "version": n.version,
            "retrieved_utc": n.retrieved_utc,
            "as_of": n.as_of,
        }
        for n in dated_numbers(output)
    ]


def _candidate(output: LandscapeOutput) -> dict[str, Any]:
    item: dict[str, Any] = {
        "rank": output.candidate.rank,
        "disease_id": output.candidate.disease.id,
        "label": output.candidate.disease.label,
        "status": output.status,
        "mapping": output.mapping.to_plain(),
        "stop_rule": output.stop_rule.to_plain(),
        "coverage": [c.to_plain() for c in output.coverage],
        "abstentions": [a.to_plain() for a in output.abstentions],
        "numbers": _numbers(output),
    }
    if output.status == "SUCCEEDED":
        assert output.maturity is not None and output.epidemiology is not None and output.therapy_triage is not None
        item["maturity"] = output.maturity.to_plain()
        item["statement"] = output.unmet_need_statement
        item["therapy_status"] = output.therapy_triage.status
        item["therapy_rows"] = [row.to_plain() for row in output.therapy_triage.rows]
        item["epidemiology_rows"] = [row.to_plain() for row in output.epidemiology.rows]
    return item


def _target(output: PopulationOutput) -> dict[str, Any]:
    return {
        "gene": output.target.gene,
        "disease": output.target.disease,
        "group_definition": output.group_definition,
        "frame": output.frame.to_plain(),
        "message": output.message,
        "hints": [h.to_plain() for h in output.hints or []],
        "coverage": [c.to_plain() for c in output.coverage],
        "numbers": _numbers(output),
    }


def section(landscape: Optional[LandscapeRun], population: Optional[PopulationRun] = None) -> dict[str, Any]:
    """The dossier section as plain data. Status: REPORTED when any output has a result, ABSTAINED when every candidate abstained, NOT_RUN when nothing ran."""
    outputs = landscape.outputs if landscape is not None else ()
    targets = population.outputs if population is not None else ()
    if not outputs and not targets:
        status = "NOT_RUN"
    elif outputs and not targets and all(o.status == "ABSTAINED" for o in outputs):
        status = "ABSTAINED"
    else:
        status = "REPORTED"
    as_of = sorted({o.as_of for o in outputs} | {t.as_of for t in targets})
    used = {r.name for o in list(outputs) + list(targets) for r in o.resources}
    notices = [RUO]
    if "orphadata_science" in used:
        notices.append(fill("orphadata_statement"))
    ctgov = next((r for o in outputs for r in o.resources if r.name == "clinicaltrials_gov_api_v2"), None)
    if ctgov is not None:
        notices.append(fill("ctgov_statement", date=ctgov.retrieved_utc[:10]))
    return {
        "title": TITLE,
        "status": status,
        "as_of": as_of,
        "banners": list(landscape.banners) if landscape is not None else [],
        "candidates": [_candidate(o) for o in outputs],
        "targets": [_target(t) for t in targets],
        "notices": notices,
        "limits": [fill("stratum_limit"), fill("counts_limit")],
        "human_queue_size": len(landscape.human_queue) if landscape is not None else 0,
    }


def _table(rows: list[dict[str, Any]]) -> list[str]:
    if not rows:
        return []
    lines = ["| Item | Value | Source | Version | Retrieved | As of |", "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        value = "none" if r["value"] is None else f"{r['value']:g}" if isinstance(r["value"], float) else str(r["value"])
        lines.append(
            f"| {_esc(r['label'])} | {value}{(' ' + r['qualifier']) if r['qualifier'] else ''} | {_esc(r['source'])} | {_esc(r['version'])} "
            f"| {r['retrieved_utc']} | {r['as_of']} |"
        )
    return lines + [""]


def render_markdown(landscape: Optional[LandscapeRun], population: Optional[PopulationRun] = None) -> str:
    """Markdown of the section: banner, then one block per candidate and per target, then the fixed limits. Byte-stable for equal input."""
    data = section(landscape, population)
    out = [f"> **RESEARCH USE ONLY**: {RUO}", "", f"## {TITLE}", "", f"Status: {data['status']}.", ""]
    if data["as_of"]:
        out += [f"Knowledge as of: {', '.join(data['as_of'])}.", ""]
    out += [f"**{_esc(b)}**" for b in data["banners"]] + ([""] if data["banners"] else [])
    for c in data["candidates"]:
        out += [
            f"### Candidate {c['rank']}: {_esc(c['label'])} ({_esc(c['disease_id'])})",
            "",
            f"Status: {c['status']}. Mapping: {c['mapping']['status']}"
            f" ({_esc(', '.join(c['mapping'].get('orpha', []) + c['mapping'].get('mondo', [])) or 'no identifier')}). "
            f"Stop rule: {c['stop_rule']['outcome']}{(' (' + ', '.join(c['stop_rule']['reasons']) + ')') if c['stop_rule']['reasons'] else ''}.",
            "",
        ]
        if c["status"] == "SUCCEEDED":
            m = c["maturity"]
            out += [
                f"Knowledge-maturity stratum: {m['stratum']} (rule {m['rule_id']}); off sequence: {'yes' if m['off_sequence'] else 'no'}; "
                f"floor only: {'yes' if m['floor_only'] else 'no'}.",
                "",
            ]
            if m["off_sequence"]:
                out += [fill("off_sequence"), ""]
            if m["floor_only"]:
                out += [fill("floor"), ""]
            out += _table(c["numbers"])
            if c["therapy_rows"]:
                out += ["| Therapy record | Match level | Kind | Source | Level as stored | Date |", "| --- | --- | --- | --- | --- | --- |"]
                out += [
                    f"| {_esc(r['pointer'])} | {r['match_level']} | {r['kind']} | {_esc(r['source'])} "
                    f"| {_esc(r.get('source_level', ''))} | {_esc(r.get('source_date', ''))} |"
                    for r in c["therapy_rows"]
                ] + [""]
            if c["statement"]:
                out += [c["statement"], ""]
        for a in c["abstentions"]:
            out += [a["message"], "", "What would resolve this: " + "; ".join(_esc(r["action"]) for r in a["resolves_with"]) + ".", ""]
        out += ["Coverage: " + "; ".join(f"{_esc(x['component'])} {x['status']}" for x in c["coverage"]) + ".", ""]
    for t in data["targets"]:
        out += [f"### Target {_esc(t['gene'])} ({_esc(t['disease'])})", "", t["message"], ""]
        out += _table(t["numbers"])
        out += [f"Hint: {h['code']} (references {', '.join(h['refs'])})." for h in t["hints"]] + ([""] if t["hints"] else [])
    out += data["limits"] + [""] + [n for n in data["notices"][1:]] + ([""] if len(data["notices"]) > 1 else [])
    out += [f"> **RESEARCH USE ONLY**: {RUO}", ""]
    return "\n".join(out).replace("\n\n\n", "\n\n")
