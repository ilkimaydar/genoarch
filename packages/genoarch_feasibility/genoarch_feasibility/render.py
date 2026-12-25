"""Deterministic rendering of a note to JSON and Markdown (backlog task S18-13, the renderer part; the S15, S17 and SI1 hooks are not built).

The same note always gives the same bytes: JSON has sorted keys, two-space indent, ASCII only and a final newline; Markdown is composed only from state
tokens, counts, identifiers and the fixed texts of `vocab.TEXTS`, never from record text, so a note cannot leak a title or a summary through its
rendering. Both renderings carry the fixed ending, and the Markdown of every note passes the wording lint (tests check both).
Research use only.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from .engine import dump
from .models import Note, RunResult
from .vocab import TEXTS


def render_json(note: Note) -> str:
    """One note as JSON: sorted keys, two-space indent, ASCII, final newline."""
    return json.dumps(dump(note), sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def render_run_json(result: RunResult, label: Optional[str] = None) -> str:
    """A whole run (notes in request order, then audit events) as JSON, with an optional `_label` header line such as the SYNTHETIC notice."""
    payload: dict[str, Any] = dump(result)
    if label is not None:
        payload["_label"] = label
    return json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def _count(value: Optional[int]) -> str:
    return "not assessed" if value is None else str(value)


def _cell(value: Any) -> str:
    return "none" if value in (None, "", []) else str(value)


def _table(header: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines.extend("| " + " | ".join(_cell(item) for item in row) + " |" for row in rows)
    return lines


def _evidence_lines(row: dict[str, Any]) -> list[str]:
    evidence = row["evidence"]
    lines = [f"### {row['modality']} ({row['s09_state']})", ""]
    sensitivity = evidence["sensitivity"]
    lines.append("- Sensitivity warnings (9a): " + ("not run" if sensitivity == "not_run" else _cell(", ".join(sensitivity))))
    if evidence["reach"] == "not_run":
        lines.append("- Reach (9b): not run")
    elif not evidence["reach"]:
        lines.append("- Reach (9b): no cell for this row")
    for cell in [] if evidence["reach"] == "not_run" else evidence["reach"]:
        conditions = ", ".join(f"{item['id']} {item['state']}" + (f" ({item['strength']})" if item["strength"] else "") for item in cell["conditions"])
        lines.append(f"- Reach (9b), tissue {cell['tissue']}: {cell['reach_state']}; conditions: {_cell(conditions)}; flags: {_cell(', '.join(cell['flags']))}")
    criteria = evidence["criteria"]
    if criteria in ("not_run", "not_applicable_family"):
        lines.append("- Criteria (9c): " + criteria.replace("_", " "))
    else:
        lines.append("- Criteria (9c): " + _cell(", ".join(f"{item['approach']} {item['category']}" for item in criteria)))
    precedent = evidence["precedent"]
    if precedent["status"] == "not_assessable":
        lines.append("- Precedent: not assessable for this row")
    else:
        registered = precedent["registered"]
        registered_text = (
            "not assessed" if registered is None else f"interventional {registered['interventional']}, observational {registered['observational']}"
        )
        lines.append(
            f"- Precedent (counts per rung, never summed): literature {_count(precedent['literature'])}; individual-patient reports "
            f"{_count(precedent['individual_patient'])}; registered {registered_text}; status {precedent['status']}"
        )
        if precedent.get("text_id"):
            lines.append("  - " + TEXTS[precedent["text_id"]])
    lines.append("")
    return lines


def render_markdown(note: Note) -> str:
    """One note as Markdown. States and counts are copied from the note; the only prose is the fixed texts."""
    data = dump(note)
    state = data["screen_state"]
    lines = [
        f"# S18 feasibility note: {data.get('gene_symbol') or 'not shown'} / {data.get('disease_id') or 'not shown'}",
        "",
        f"Research use only. Internal profile. Target {data['target_id']}. Knowledge as of {data['knowledge_asof']}.",
        "",
        f"State: {state}",
        "",
    ]
    if state == "SKIPPED":
        lines += [
            f"Upstream ({data['upstream']['stage']}) code: {data['upstream']['code']}",
            "",
            data["text"],
            "",
            "Resolves with: " + ", ".join(data["resolves_with"]),
            "",
        ]
    if state == "REFUSED":
        lines += [f"Refusal code: {data['refusal']['code']} (rule {data['refusal']['rule_id']})", "", data["refusal"]["text"], ""]
    for abstention in data["abstentions"]:
        lines += [f"Abstention code: {abstention['code']}", "", abstention["message"], "", "Resolves with: " + ", ".join(abstention["resolves_with"]), ""]
    if data.get("gene_facts"):
        facts = data["gene_facts"]
        lines += [
            "## Gene facts",
            "",
            f"- MANE Select: {facts['mane_select']}; CDS length {facts['cds_length_nt']} nt; coding exons {facts['n_coding_exons']}; "
            f"genomic span {facts['genomic_span_nt']} nt; isoform scope {facts['isoform_scope']}",
            "",
        ]
    if data.get("rows"):
        lines += ["## Rows (S09 states, copied unchanged)", ""]
        lines += _table(
            ["Row", "Family", "S09 state", "Unmet conditions"], [[r["modality"], r["family"], r["s09_state"], ", ".join(r["unmet"])] for r in data["rows"]]
        )
        lines.append("")
        if data.get("mechanism"):
            mechanism = data["mechanism"]
            lines += [
                f"Mechanism assumed by the rows (S09's own): set {', '.join(mechanism['set'])}; "
                f"tier {_cell(mechanism['tier'])}; inheritance {_cell(mechanism['moi'])}",
                "",
            ]
    if data.get("text") and state == "NOT_OFFERED":
        lines += [data["text"], ""]
    if state in ("NOTE_ISSUED", "NOTE_WITH_GAPS"):
        lines += ["## Public evidence by row", ""]
        for row in data["rows"]:
            if row.get("evidence") is not None:
                lines += _evidence_lines(row)
    flagged = [row for row in data.get("rows") or [] if row.get("relation_to_s09")]
    if flagged:
        lines += ["## Records that match a row the table does not offer", ""]
        for row in flagged:
            lines.append(f"- {row['modality']} ({row['s09_state']}): relation to S09 {row['relation_to_s09']}; records {', '.join(row['flag']['record_ids'])}")
            lines.append("  - " + row["flag"]["text"])
        lines.append("")
    if data.get("population") or data.get("therapy_on_record"):
        lines += ["## Population frame and therapy on record (echoed from S21, unchanged)", ""]
        for key in ("population", "therapy_on_record"):
            if data.get(key):
                lines.append(f"- {key}: {json.dumps(data[key], sort_keys=True, ensure_ascii=True)}")
        lines.append("")
    if state in ("NOTE_ISSUED", "NOTE_WITH_GAPS"):
        lines += ["## Pointers to regulatory documents", ""]
        pointers = data.get("documents") or []
        lines += [
            f"- {p['reg_id']}: table {p['table_version']}; verified {'yes' if p['verified'] else 'no'}; signed off {'yes' if p['signed_off'] else 'no'}"
            for p in pointers
        ]
        lines += [] if pointers else ["- none shown"]
        lines.append("")
        counts = data["excluded"]
        lines += [
            "## Retrieval bookkeeping",
            "",
            f"- Egress ceiling {data['egress_ceiling']}; sources {json.dumps(data['precedent_sources'], sort_keys=True)}; "
            f"linked paper and registry pairs {data['linked_pairs']}",
            f"- Excluded: after the as-of date {counts['after_asof']}; undated {counts['undated']}",
            "- Unattributed: " + ", ".join(f"{key} {value}" for key, value in sorted(data["unattributed"].items())),
            "",
        ]
    if data.get("gaps"):
        lines += ["## Gaps (typed, never zero)", ""]
        lines += [f"- {gap['item']}: {gap['state']}; resolves with {', '.join(gap['resolves_with'])}" for gap in data["gaps"]]
        lines.append("")
    if data.get("evidence_rows"):
        lines += ["## Evidence register (source, version, date)", ""]
        lines += _table(
            ["Id", "Kind", "Source", "Version", "Date", "As-of precision", "State"],
            [[e["evidence_id"], e["kind"], e["source"], e.get("version"), e.get("date"), e["asof_precision"], e["state"]] for e in data["evidence_rows"]],
        )
        lines.append("")
    if data["deferred_slots"]:
        lines += ["## Not assessed in this version", ""]
        lines += [f"- {slot['id']} ({slot['register_ref']}): {TEXTS[slot['text_id']]}" for slot in data["deferred_slots"]]
        lines.append("")
    if data["unverified"]:
        lines += ["## Standing lines", ""] + [f"- {line}" for line in data["unverified"]] + [""]
    lines += ["## Fixed lines", ""]
    if "genome_editing_not_assessed" in data["fixed"]:
        lines += [TEXTS["genome_editing_not_assessed"], ""]
    if "handoff" in data["fixed"]:
        lines += [data["handoff"], ""]
    lines.append(TEXTS["ending"])
    return "\n".join(lines) + "\n"
