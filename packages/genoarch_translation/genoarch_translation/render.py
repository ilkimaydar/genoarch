"""Deterministic rendering of a dossier to JSON and Markdown (S15 section 4.11).

Same dossier, same bytes: keys sorted, two-space indent, UTF-8, a final newline, no clock. The one-line research-use-only banner opens the document
and follows every section heading. The abstention ledger comes first, then the case, the hypotheses with their gate state, the evidence and the
blocks; the questions for partners come last. Every source gets one credit line, with grouping and truncation noted (L02A-45). The renderer adds only
fixed labels; every sentence of substance is copied from the dossier.

Not built: a print layout, a PDF and an RO-Crate package (S15 task 15 stays PARTIAL).
"""

from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from . import texts
from .dossier import Dossier

BANNER_LINE = f"> **{texts.BANNER}**"


def render_json(dossier: Dossier) -> str:
    """The dossier as canonical JSON text: sorted keys, indent 2, non-ASCII kept, final newline."""
    return json.dumps(dossier.model_dump(mode="json"), sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def _cell(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (list, tuple)):
        return ", ".join(_cell(v) for v in value) or "-"
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> List[str]:
    rows = list(rows)
    if not rows:
        return ["_none_", ""]
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    out += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return out + [""]


def _m(m: Optional[Mapping[str, Any]]) -> str:
    """A measured value as text: value, unit, label and where it comes from."""
    if not m:
        return "-"
    return f"{m['value']} {m['unit']} ({m['label']}; {', '.join(m['prov'])})"


def _q(q: Optional[Mapping[str, Any]]) -> str:
    """Quoted source text, marked as quoted and as cut when it was."""
    if not q:
        return "-"
    return f'"{q["text"]}"' + (" [text cut]" if q.get("truncated") else "")


def _section(title: str, body: Iterable[str]) -> List[str]:
    return [f"## {title}", "", BANNER_LINE, "", *body]


def _block_head(block: Mapping[str, Any]) -> List[str]:
    lines = [
        f"Status {block['status']}. Profile {block['profile']}. Knowledge as of {block['knowledge_asof']}. Pins: {_cell(block['pins'])}. "
        f"Guarantee: {block['risk_ledger']['guarantee']}.",
        "",
    ]
    for ab in block["abstentions"]:
        lines.append(f"- Abstained ({ab['code']}): {ab['message']}")
    for flag in block["unverified"]:
        lines.append(f"- {flag}")
    for fixed in block["fixed"]:
        lines.append(f"- {texts.SB12_FIXED[fixed]}")
    for out in block["outbound_queries"]:
        lines.append(f"- Outbound query to {out['dest']} with keys {_cell(out['keys'])} (digest {out['query_sha256']})")
    return lines + [""]


def _render_endpoints(b: Mapping[str, Any]) -> List[str]:
    lines = _block_head(b)
    lines += [
        f"Trials searched {_m(b['n_trials_searched'])}; with outcomes {_m(b['n_trials_with_outcomes'])}; without {_m(b['n_trials_without_outcomes'])}; "
        f"excluded by as-of {_m(b['excluded_by_asof'])}; as-of exactness {b['as_of_exactness']}.",
        "",
    ]
    lines += _table(
        ["Registry id", "Role", "Measure (quoted)", "Time frame (quoted)", "Classified by"],
        [(r["nct_id"], r["role"], _q(r["measure"]), _q(r.get("time_frame")), r["classification"]["classified_by"]) for r in b["rows"]],
    )
    lines += _table(
        ["Group", "Label (quoted)", "Trials (lower bound)", "Registry ids"],
        [(g["group_key"], _q(g["label"]), _m(g["n_trials"]), g["nct_ids"]) for g in b["groups"]],
    )
    lines += _table(["Link", "Page", "Read on", "State"], [(x["id"], x.get("url") or "not stored", x.get("read_on"), x["state"]) for x in b["links"]])
    return lines


def _render_registries(b: Mapping[str, Any]) -> List[str]:
    lines = _block_head(b)
    lines += [f"Candidates {_m(b['n_candidates'])}; excluded by as-of {_m(b['excluded_by_asof'])}; as-of exactness {b['as_of_exactness']}.", ""]
    lines += _table(
        ["Kind", "Name (quoted)", "Disease match", "State", "Access", "Fields unknown"],
        [(r["kind"], _q(r["name"]), r["disease_match"], r["state"], r["access"]["mode"], r["fields_unknown"]) for r in b["rows"]],
    )
    if b.get("checklist"):
        lines += _table(["Checklist item", "State", "Source"], [(i["item"], i["state"], i.get("source")) for i in b["checklist"]["items"]])
    return lines


def _render_programmes(b: Mapping[str, Any]) -> List[str]:
    lines = _block_head(b)
    band = b.get("prevalence_band")
    lines += [f"Prevalence band: {_m(band['low'])} to {_m(band['high'])}." if band else "Prevalence band: not available.", ""]
    for p in b["programmes"]:
        lines += [
            f"### {p['reg_id']}",
            "",
            f"{p['instrument']} ({p['reg_status']}). {p['summary']}",
            "",
            f"Read on {p['read_on']}, recorded {p['recorded_at']}, table {p['table_version']}, checked {_cell(p['verified'])}, "
            f"signed off {_cell(p['signed_off'])}, stale {_cell(p['stale'])}. Sources: {_cell(p['source_urls'])}",
            "",
        ]
        lines += _table(["Criterion", "Kind", "Result", "Reason"], [(c["criterion_id"], c["kind"], c["status"], c.get("reason")) for c in p["criteria"]])
    return lines


def _render_patents(b: Mapping[str, Any]) -> List[str]:
    lines = _block_head(b)
    lines += _table(
        ["Family", "Title (quoted)", "Jurisdictions", "First publication", "Claims read"],
        [(f["family_id"], _q(f["title"]), f["jurisdictions"], f.get("first_publication"), f["claims_read"]) for f in b["families"]],
    )
    lines += _table(["Candidate source", "Terms"], [(r["source"], r["terms_state"]) for r in b["rights"]])
    return lines


def _render_funding(b: Mapping[str, Any]) -> List[str]:
    lines = _block_head(b)
    lines += [f"Returned {_m(b['n_returned'])}; dropped as unrelated {_m(b['n_dropped_unrelated'])}.", ""]
    lines += _table(
        ["Number", "Title (quoted)", "Status", "Flags", "Close date"],
        [(r["number"], _q(r["title"]), r["opp_status"], r["flags"], r.get("close_date")) for r in b["rows"]],
    )
    return lines


def _render_plan(b: Mapping[str, Any]) -> List[str]:
    lines = _block_head(b)
    lines += _table(
        ["Model class", "Organism", "Resources", "Existing alleles", "Limits"],
        [(m["model_class"], m["organism"], [f"{r['db']}:{r['id']}" for r in m["resources"]], _m(m["n_existing_alleles"]), m["limits"]) for m in b["models"]],
    )
    lines += _table(
        ["Assay class", "Mechanism", "Model classes", "Table row"],
        [(a["assay_class"], a["applies_to_mechanism"], a["model_classes"], a["basis"]["row_id"]) for a in b["assays"]],
    )
    lines += [f"Reporting links: {_cell(b['reporting_links'])}", ""]
    return lines


BLOCK_RENDERERS = {
    "endpoints": ("Outcome-measure precedent (15b)", _render_endpoints),
    "registries": ("Registries and natural history (15c)", _render_registries),
    "programmes": ("Programme criteria (15d)", _render_programmes),
    "patents": ("Patent families (15e)", _render_patents),
    "funding": ("Funding opportunities (15f)", _render_funding),
    "validation_plan": ("Functional-validation plan card (15g)", _render_plan),
}


def _credit_lines(doc: Mapping[str, Any]) -> List[str]:
    """One credit line per source (pin, registry, regulatory table), with the note that rows are grouped and text may be cut (L02A-45)."""
    lines = []
    for p in doc["snapshot"]["pins"]:
        lines.append(
            f"- {p['resource']} {p['version_label']} (pin {p['pin_id']}, licence class {p['licence_class']}, "
            f"published {p['published_at'] or 'date not established'}, retrieved {p['retrieved_at']})."
        )
    cut = sum(1 for _, node in _quoted_nodes(doc) if node.get("truncated"))
    lines.append(
        f"- Regulatory table {doc['regulatory_map']['table_version']}: {len(doc['regulatory_map']['rows'])} rows, each with its read-on and recorded-at dates."
    )
    lines.append(f"- Registry text is shown as quoted; {cut} quoted text(s) were cut at the length limit. Rows are grouped; counts are lower bounds.")
    return lines + [""]


def _quoted_nodes(node: Any, pointer: str = "") -> Iterable[tuple]:
    if isinstance(node, dict):
        if set(node) == {"text", "source", "retrieved_at", "truncated"}:
            yield pointer, node
        for k, v in node.items():
            yield from _quoted_nodes(v, f"{pointer}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _quoted_nodes(v, f"{pointer}/{i}")


def render_markdown(dossier: Dossier) -> str:
    """The dossier as Markdown, in the order the ledger, the case, the hypotheses, the evidence, the blocks and the questions for partners."""
    d: Dict[str, Any] = dossier.model_dump(mode="json")
    h = d["header"]
    out: List[str] = [BANNER_LINE, "", f"# Research dossier {h['dossier_id']}", "", BANNER_LINE, ""]
    out += _table(
        ["Field", "Value"],
        [
            ("Case", h["case_id"]),
            ("Run", h["run_id"]),
            ("Profile", h["profile"]),
            ("Knowledge as of", h["knowledge_asof"]),
            ("Assembled at", h["assembled_at"]),
            ("Assembler version", h["assembler_version"]),
            ("Jurisdictions", h["jurisdictions"]),
            ("Content digest", h["content_sha256"]),
        ],
    )
    out += ["```text", h["ruo_notice"], "```", ""]
    out += [f"- {f['text']}" for f in h["fixed"]] + [""]

    ledger_rows = [(e["ledger_id"], e["stage"], e["kind"], e.get("code"), e["subject"], e["source_pointer"], e["message"]) for e in d["abstention_ledger"]]
    out += _section(
        "Abstention ledger",
        [
            "Everything the stages withheld or could not assess. Nothing is left out.",
            "",
            *_table(["Id", "Stage", "Kind", "Code", "Subject", "Source", "Message"], ledger_rows),
        ],
    )
    out += _section(
        "Coverage",
        _table(
            ["Subject", *d["coverage"]["stages"]], [(r["subject"], *[r["cells"][s]["state"] for s in d["coverage"]["stages"]]) for r in d["coverage"]["rows"]]
        ),
    )
    cs = d["case_summary"]
    out += _section(
        "Case summary",
        [
            f"Present terms ({_m(cs['n_present'])}): " + ", ".join(f"{t['id']} {t.get('label') or ''}".strip() for t in cs["present_terms"]),
            "",
            f"Absent terms ({_m(cs['n_absent'])}): " + ", ".join(f"{t['id']} {t.get('label') or ''}".strip() for t in cs["absent_terms"]),
            "",
            f"Quality tier: {cs.get('qc_tier') or '-'}",
            "",
            *_table(
                ["Variant", "Gene", "Frequency state", "Points", "Call status", "Tier"],
                [(v["id"], v["gene"], v["freq_state"], _m(v.get("points_total")), v["call_status"], v.get("call_tier")) for v in cs["variants"]],
            ),
        ],
    )
    out += _section(
        "Hypotheses",
        _table(
            ["Rank", "Disease", "Gene", "Variants", "Posterior", "Gate", "Reason", "Carried forward"],
            [
                (x["rank"], x["disease_id"], x["gene"], x["variants"], _m(x["posterior"]), x["gate_state"], x.get("withheld_because"), x["carried_forward"])
                for x in d["hypotheses"]
            ],
        ),
    )
    c = d["cascade"]
    out += _section(
        "Cascade and risk ledger",
        [
            f"Gate answered: {_cell(c['gate_answered'])}. Confidence {_m(c['gate_confidence'])}; threshold {_m(c['gate_threshold'])}; "
            f"target risk {_m(c['target_risk'])}; no-answer mass {_m(c['nota_mass'])}. End-to-end guarantee: {c['end_to_end_guarantee']}.",
            "",
            *_table(
                ["Stage", "Guarantee", "Stratum", "Calibration size", "Error budget", "Calibration as of"],
                [
                    (r["stage"], r["guarantee"], r.get("stratum"), _m(r.get("n_cal")), _m(r.get("alpha_spent")), r.get("calibration_asof"))
                    for r in c["stage_ledger"]
                ],
            ),
        ],
    )
    out += _section(
        "Evidence",
        _table(
            ["Id", "Stage", "Subject", "Claim", "Value", "Licence", "Pin", "Date"],
            [
                (
                    e["evidence_id"],
                    e["stage"],
                    e["subject"],
                    e["claim"],
                    _m(e.get("value")) if e.get("value") else "not stored (class D)",
                    e["licence_class"] + (f" ({e['taint']})" if e.get("taint") else ""),
                    e["pin_id"],
                    e.get("date") or e["date_kind"],
                )
                for e in d["evidence"]
            ],
        ),
    )
    out += _section(
        "Targets",
        _table(
            ["Gene", "Disease", "Decision", "Direction", "Mechanism", "Supported", "Blocked", "Conditional"],
            [
                (
                    t["gene"],
                    t["disease_id"],
                    t["decision"],
                    t["direction"],
                    t["mechanism_set"],
                    t["modalities_supported"],
                    t["modalities_blocked"],
                    t["modalities_conditional"],
                )
                for t in d["targets"]
            ],
        ),
    )
    out += _section(
        "Retrieval",
        _table(
            ["Gene", "Entity", "Relation", "Tier", "Evidence level", "Direction match", "Source", "Limitations"],
            [
                (r["gene"], r["entity_id"], r["relation"], r.get("tier"), r["evidence_level"], r.get("direction_match"), r["source"], r["limitations"])
                for r in d["retrieval"]
            ],
        ),
    )
    tl = d["trial_landscape"]
    out += _section(
        "Trial landscape",
        [
            f"Registry {tl['registry']}, mode {tl['mode']}, status {tl['status']}, exactness {tl['as_of_exactness']}. "
            f"Total {_m(tl.get('n_total'))}; returned {_m(tl.get('n_returned'))}; excluded by as-of {_m(tl.get('excluded_by_asof'))}.",
            "",
            *_table(
                ["Id", "Title (quoted)", "Status", "Phase", "Mechanism relation", "First posted"],
                [(s["id"], _q(s["title"]), s["status"], s["phase"], s["mechanism_relation"], s["first_posted"]) for s in tl["studies"]],
            ),
        ],
    )
    out += _section("Orphan designations", [f"Status: {d['orphan_designations']['status']}.", ""])
    out += _section(
        "Matchmaking",
        _table(["Kind", "Artefact", "Status", "Requires"], [(m["kind"], m.get("artefact_id"), m["status"], m["requires"]) for m in d["matchmaking"]]),
    )
    rm = d["regulatory_map"]
    out += _section(
        "Regulatory map",
        [
            f"Table version {rm['table_version']}. Information only; each row is a reading of a public page on the date shown.",
            "",
            *_table(
                ["Id", "Jurisdiction", "Instrument", "Status", "Read on", "Recorded", "Age (days)", "Checked", "Signed off", "Sources"],
                [
                    (
                        r["id"],
                        r["jurisdiction"],
                        r["instrument"],
                        r["status"],
                        r["read_on"],
                        r["recorded_at"],
                        r["age_days"]["value"],
                        r["verified"],
                        r["signed_off"],
                        r["source_urls"],
                    )
                    for r in rm["rows"]
                ],
            ),
        ],
    )
    for key, (title, fn) in BLOCK_RENDERERS.items():
        if d.get(key) is not None:
            out += _section(title, fn(d[key]))
    out += _section(
        "Unverified register",
        _table(["Id", "Pointer", "Stage", "Reason"], [(u["unverified_id"], u["pointer"], u["stage"], u["reason"]) for u in d["unverified_register"]]),
    )
    out += _section("Sources", _credit_lines(d))
    out += _section("Provenance", _table(["Stage", "Input digest", "Status"], [(i["stage"], i["digest"], i["status"]) for i in d["provenance"]["inputs"]]))
    out += _section(
        "Questions for partners",
        _table(
            ["Id", "Partner", "Template", "Question", "Derived from"],
            [(q["qid"], q["partner_type"], q["template_id"], q["text"], q["derived_from"]) for q in d["partner_questions"]],
        ),
    )
    out += [BANNER_LINE, ""]
    return "\n".join(out)


__all__ = ["BANNER_LINE", "render_json", "render_markdown"]
