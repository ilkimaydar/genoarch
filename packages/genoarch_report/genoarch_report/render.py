"""Deterministic rendering: canonical JSON, Markdown and a self-contained HTML page, all built from the same eight sections.

* One structure (`build_sections`) feeds both document renderers, so Markdown and HTML say the same thing.
* Markdown escapes every dynamic string so stage text cannot make links, emphasis, headings or HTML. HTML escapes every dynamic string with
`html.escape`; it has
  no script, no remote resource, no image and no web font, a Content-Security-Policy meta tag pinned to the hash of its one inline stylesheet, a skip
  link, landmarks,
  tables with captions and header cells, and a print stylesheet that repeats the research-use-only banner on every printed page.
* The research-use-only notice opens and closes every document (S17 section 5). Section titles are the eight of S17 section 4.1.
* Labels come from the template set the report names (`methods.template_set`), so a stored report renders with the wording it was built with.
* No clock, network or random value is used: the same report always gives the same bytes. The assembly time printed is the input's, not a reading.
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Sequence, Union

from .cards import BLOCK_CLOSE, BLOCK_OPEN, MethodCard
from .constants import ASSEMBLER_NAME, RUO_NOTICE, SECTION_ORDER
from .model import Report
from .templates import TemplateSet, get_template_set


@dataclass(frozen=True)
class P:
    """A paragraph."""

    text: str


@dataclass(frozen=True)
class UL:
    """A bullet list."""

    items: tuple[str, ...]


@dataclass(frozen=True)
class Table:
    """A table with a caption and a header row."""

    caption: str
    header: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class CardBlock:
    """A method card: heading, the exact card text and its hash."""

    heading: str
    text: str
    digest: str


Block = Union[P, UL, Table, CardBlock]


@dataclass(frozen=True)
class Section:
    """One of the eight sections."""

    title: str
    blocks: tuple[Block, ...]


def as_dict(report: Union[Report, Mapping[str, Any]]) -> dict[str, Any]:
    """The plain dictionary form of a report."""
    return report.model_dump(mode="json") if isinstance(report, Report) else dict(report)


def number(value: Any) -> str:
    """A number as text: integers as written, floats in the shortest `g` form, null as `none`."""
    if value is None:
        return "none"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def measured_text(item: Mapping[str, Any], show_label: bool = False) -> str:
    """A `Measured` value as text; the label is added when it says something about calibration."""
    text = number(item["value"])
    return f"{text} ({item['label']})" if show_label else text


def template_set_of(report: Mapping[str, Any]) -> TemplateSet:
    """The template set a report names (the released set of that version)."""
    return get_template_set(str(report["methods"]["template_set"]["version"]))


def check_cards(rep: Mapping[str, Any], cards: Sequence[MethodCard]) -> None:
    """The cards shown must be exactly the cards the report names in `methods.method_cards`, each with an intact hash; otherwise the display and the
    report would disagree. Raises `ValueError`."""
    named = {(c["card_id"], c["card_sha256"]) for c in rep["methods"].get("method_cards", [])}
    given = {(c.card_id, c.card_sha256) for c in cards}
    if named != given or not all(c.hash_ok() for c in cards):
        raise ValueError("the method cards given are not the cards the report names, or a card hash does not match its content")


def build_sections(report: Union[Report, Mapping[str, Any]], cards: Sequence[MethodCard] = ()) -> list[Section]:
    """The eight sections of S17 section 4.1, each with its blocks."""
    rep = as_dict(report)
    check_cards(rep, cards)
    tpl = template_set_of(rep)
    t = tpl.get
    header, verdict = rep["header"], rep["verdict"]
    fixed = {item["id"]: item["text"] for item in header["fixed"]}
    yes_no = t("render.yes") if verdict["answer_withheld"] else t("render.no")

    status: list[Block] = [
        UL(
            (
                f"{t('render.case')}: {header['case_id']}",
                f"{t('render.run')}: {header['run_id']}",
                f"{t('render.knowledge_asof')}: {header['knowledge_asof']}",
                f"{t('render.assembled_at')}: {header['assembled_at']}",
                f"{t('render.status')}: {verdict['status']}",
                f"{t('render.withheld')}: {yes_no}",
                f"{t('render.rule')}: {verdict['rule']}",
                f"{t('render.composed_guarantee')}: {t('render.none_claimed')}",
                f"{t('render.s08_status')}: {verdict['s08_routing_status'] or t('render.none')}",
            )
        ),
        P(verdict["message"]),
    ]
    if verdict["downgraded_by"]:
        status.append(P(f"{t('render.downgraded_by')}: {verdict['downgraded_by']['stage']} ({verdict['downgraded_by']['label']})"))
    for group, key in (("supports", "render.supports"), ("caveats", "render.caveats")):
        if verdict[group]:
            status.append(UL(tuple(f"{t(key)}: {x['stage']} ({x['label']})" for x in verdict[group])))
    status.extend(P(fixed[k]) for k in ("research_report", "no_dx", "no_e2e", "fewer3") if k in fixed)
    if rep["hypotheses"]:
        status.append(
            Table(
                t("render.hypotheses"),
                tuple(
                    t(k)
                    for k in (
                        "render.col.rank",
                        "render.col.disease",
                        "render.col.gene",
                        "render.col.variants",
                        "render.col.posterior",
                        "render.col.s06",
                        "render.col.s07",
                    )
                ),
                tuple(
                    (
                        str(h["rank"]),
                        h["disease_id"],
                        h["gene_symbol"],
                        ", ".join(h["variants"]) or t("render.none"),
                        measured_text(h["posterior"], True),
                        h["s06"] or t("render.none"),
                        h["s07"] or t("render.none"),
                    )
                    for h in rep["hypotheses"]
                ),
            )
        )
    else:
        status.append(P(t("render.no_hypotheses")))
    items = tuple(f"{x.get('kind')} ({x.get('source')}): {x.get('detail')}" for x in verdict["resolving_evidence"])
    if items:
        status.extend([P(t("render.resolving")), UL(items)])

    limits: list[Block] = [P(fixed["reading_abstain"]), P(t("render.ledger_intro"))]
    if rep["abstention_ledger"]:
        limits.append(
            Table(
                t("render.ledger_caption"),
                tuple(
                    t(k)
                    for k in ("render.col.stage", "render.col.kind", "render.col.code", "render.col.message", "render.col.resolves_with", "render.col.source")
                ),
                tuple((e["stage"], e["kind"], e["code"] or "", e["message"], e["resolves_with"] or "", e["source_pointer"]) for e in rep["abstention_ledger"]),
            )
        )
    else:
        limits.append(P(t("render.limits_none")))
    if rep["unverified_register"]:
        limits.append(
            Table(
                t("render.unverified"),
                (t("render.col.pointer_short"), t("render.col.reason_short")),
                tuple((u["pointer"], u["reason"]) for u in rep["unverified_register"]),
            )
        )
    else:
        limits.append(P(t("render.unverified_none")))

    cov = rep["coverage"]
    coverage: list[Block] = [
        P(fixed["reading_negative"]),
        Table(
            t("render.coverage_genes"),
            (t("render.col.gene"), t("render.col.state"), t("render.col.source"), t("render.col.detail")),
            tuple((g["gene"], g["state"], g["ref"] or "", g["detail"] or "") for g in cov["genes"]),
        ),
    ]
    statements = tuple(g["statement"] for g in cov["genes"] if g["statement"])
    if statements:
        coverage.append(UL(statements))
    coverage.append(P(t("render.coverage_default")))
    coverage.append(
        Table(
            t("render.coverage_modalities"),
            (t("render.col.kind"), t("render.col.state"), t("render.col.owner_stages")),
            tuple((m["modality"], m["state"], ", ".join(m["owner_stages"]) or t("render.none")) for m in cov["modalities"]),
        )
    )

    variants: list[Block] = [P(fixed["reading_positive"])]
    if rep["variants"]:
        variants.append(
            Table(
                t("render.col.variant"),
                tuple(t(k) for k in ("render.col.variant", "render.col.gene", "render.col.names", "render.col.tier", "render.col.points", "render.col.review")),
                tuple(
                    (
                        v["coordinates"],
                        v["gene"],
                        ", ".join(v["nomenclature"]["printed"]) or v["nomenclature"]["status"],
                        v["platform_assessment"]["points_tier"],
                        measured_text(v["platform_assessment"]["points_total"]),
                        v["investigator_review"]["state"],
                    )
                    for v in rep["variants"]
                ),
            )
        )
        variants.append(P(rep["variants"][0]["platform_assessment"]["label"]))
    else:
        variants.append(P(t("render.variants_none")))

    summary = rep["investigator_review_summary"]
    review: list[Block] = [P(fixed["signoff_note"]), P(tpl.render("render.review_summary", **{k: summary[k] for k in tpl.slots("render.review_summary")}))]
    live = [v for v in rep["variants"] if v["investigator_review"]["state"] == "live"]
    if live:
        review.append(
            Table(
                t("render.col.review"),
                tuple(
                    t(k)
                    for k in ("render.col.variant", "render.col.decision", "render.col.class", "render.col.reason", "render.col.reviewer", "render.col.decided")
                ),
                tuple(
                    (v["coordinates"], r["decision"], r["acmg_class"], r["reason_code"], r["reviewer_display"] or "", r["decided_at"])
                    for v in live
                    for r in [v["investigator_review"]]
                ),
            )
        )
    if rep["signoff_log"]:
        review.append(
            Table(
                t("render.signoff_log"),
                tuple(
                    t(k)
                    for k in (
                        "render.col.signoff",
                        "render.col.variant",
                        "render.col.state",
                        "render.col.decision",
                        "render.col.class",
                        "render.col.reason",
                        "render.col.reviewer",
                        "render.col.decided",
                    )
                ),
                tuple(
                    (
                        s["signoff_id"],
                        s["subject"]["id"],
                        s["state"],
                        s["decision"],
                        s["acmg_class"],
                        s["reason_code"],
                        s["reviewer"]["display_name"] or "",
                        s["decided_at"],
                    )
                    for s in rep["signoff_log"]
                ),
            )
        )
    else:
        review.append(P(t("render.signoff_log_none")))

    reading: list[Block] = [
        UL(tuple(item["text"] for item in header["fixed"])),
        P(tpl.render("render.generated_by", name=ASSEMBLER_NAME, version=header["assembler_version"])),
    ]

    methods = rep["methods"]
    versions: list[Block] = [
        Table(
            t("render.versions_stages"),
            (t("render.col.stage"), t("render.col.state"), t("render.col.version")),
            tuple((s["stage"], s["status"], s["model_version"] or t("render.none")) for s in methods["stages"]),
        ),
        Table(
            t("render.cascade"),
            (t("render.col.stage"), t("render.col.guarantee"), t("render.col.stratum"), t("render.col.n_cal")),
            tuple(
                (g["stage"], g["guarantee"] or t("render.none"), g["stratum"] or t("render.none"), number(g["n_cal"])) for g in rep["cascade"]["stage_ledger"]
            ),
        ),
        P(f"{t('render.end_to_end')}: {t('render.none_claimed')}"),
    ]
    if rep["pins"]:
        versions.append(
            Table(
                t("render.versions_pins"),
                tuple(
                    t(k)
                    for k in (
                        "render.col.resource",
                        "render.col.version",
                        "render.col.published",
                        "render.col.age",
                        "render.col.licence",
                        "render.col.attribution",
                    )
                ),
                tuple(
                    (p["resource"], p["version_label"], p["published_at"], measured_text(p["age_days_at_asof"]), p["licence_class"], p["attribution"])
                    for p in rep["pins"]
                ),
            )
        )
    if methods.get("validators"):
        versions.append(
            Table(
                t("render.versions_validators"),
                (t("render.col.id"), t("render.col.version"), t("render.col.run_on")),
                tuple((v["name"], v["version"], v["run_on"]) for v in methods["validators"]),
            )
        )
    ts = methods["template_set"]
    versions.append(P(f"{t('render.template_set')}: {ts['id']} {ts['version']} {ts['digest']}"))
    versions.append(P(t("render.author_only")))
    versions.append(UL(tuple(methods["author_only_items"])))
    for card in cards:
        versions.append(CardBlock(f"{t('render.card_heading')}: {card.card_id}", card.text, f"sha256:{card.card_sha256}"))

    trace = rep["trace"]
    provenance: list[Block] = [
        P(t("render.trace_intro")),
        Table(
            t("render.trace_claims"),
            (t("render.col.id"), t("render.col.kind"), t("render.col.pointer"), t("render.col.evidence")),
            tuple((c["claim_id"], c["kind"], c["pointer"], ", ".join(c["evidence_ids"])) for c in trace["claims"]),
        ),
        Table(
            t("render.trace_index"),
            (t("render.col.id"), t("render.col.kind"), t("render.col.stage"), t("render.col.source"), t("render.col.digest")),
            tuple((e["evidence_id"], e["kind"], e["stage"] or t("render.none"), e["source"], e["digest"] or t("render.none")) for e in trace["evidence_index"]),
        ),
        P(f"{t('render.content_hash')}: {header['content_sha256']}"),
    ]
    sections = [status, limits, coverage, variants, review, reading, versions, provenance]
    return [Section(title, tuple(blocks)) for title, blocks in zip(SECTION_ORDER, sections)]


# ---------------------------------------------------------------------------------------------------------------------------------------- JSON
def render_json(report: Union[Report, Mapping[str, Any]], note: Optional[str] = None) -> str:
    """Canonical JSON: sorted keys, two-space indent, UTF-8 characters kept, LF line ends, one final newline.

    `note` (for example the `_label` of a synthetic input) is written as the top-level key `_label`. It is not part of the report and not part of its content
    hash; `verify_report` ignores top-level keys that start with an underscore, as the input does.
    """
    document = as_dict(report)
    if note:
        document["_label"] = note
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"


# ------------------------------------------------------------------------------------------------------------------------------------ Markdown
_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]<>|#!~&])")
_MD_LEAD = re.compile(r"^(\s*)([-+]|\d+[.)])(\s)")


def _escape_lead(match: "re.Match[str]") -> str:
    """A leading list marker is escaped: the dash or plus itself, the full stop or bracket after the digits of a numbered marker."""
    marker = match.group(2)
    if marker[0].isdigit():
        return f"{match.group(1)}{marker[:-1]}\\{marker[-1]}{match.group(3)}"
    return f"{match.group(1)}\\{marker}{match.group(3)}"


def md_escape(text: str) -> str:
    """Escape Markdown syntax in a dynamic string so it cannot make links, emphasis, headings, tables, HTML or lists."""
    flat = " ".join(str(text).split("\n"))
    escaped = _MD_SPECIAL.sub(r"\\\1", flat)
    return _MD_LEAD.sub(_escape_lead, escaped)


def _notice_paragraphs() -> list[str]:
    return RUO_NOTICE.split("\n\n")


def _md_banner() -> list[str]:
    paragraphs = _notice_paragraphs()
    out = [f"> **{paragraphs[0]}**"]
    for para in paragraphs[1:]:
        out.extend([">", f"> {md_escape(para)}"])
    return out


def _fence(text: str) -> str:
    longest = max((len(m.group(0)) for m in re.finditer(r"`+", text)), default=0)
    return "`" * max(3, longest + 1)


def render_markdown(report: Union[Report, Mapping[str, Any]], cards: Sequence[MethodCard] = (), note: Optional[str] = None) -> str:
    """Markdown: the notice, one title, an optional note, eight `##` sections, tables with header rows, the notice again. Every dynamic string is escaped."""
    rep = as_dict(report)
    tpl = template_set_of(rep)
    lines: list[str] = _md_banner() + ["", f"# {tpl.get('render.title')}", ""]
    if note:
        lines.extend([f"*{md_escape(note)}*", ""])
    for section in build_sections(rep, cards):
        lines.extend([f"## {section.title}", ""])
        for block in section.blocks:
            if isinstance(block, P):
                lines.extend([md_escape(block.text), ""])
            elif isinstance(block, UL):
                lines.extend([f"- {md_escape(item)}" for item in block.items] + [""])
            elif isinstance(block, Table):
                lines.extend(
                    [f"*{md_escape(block.caption)}*", "", "| " + " | ".join(md_escape(h) for h in block.header) + " |", "|" + " --- |" * len(block.header)]
                )
                lines.extend("| " + " | ".join(md_escape(c) for c in row) + " |" for row in block.rows)
                lines.append("")
            else:
                shown = f"{BLOCK_OPEN}{block.text}{BLOCK_CLOSE}"
                fence = _fence(shown)
                lines.extend([f"### {md_escape(block.heading)}", "", f"{fence}text", shown, fence, "", md_escape(block.digest), ""])
    lines.extend(_md_banner())
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------------------------------------------------------------------- HTML
CSS = (
    "body{font-family:system-ui,sans-serif;line-height:1.45;margin:0;color:#111;background:#fff}"
    "main,header,footer{max-width:60rem;margin:0 auto;padding:0 1rem}"
    ".notice{border:2px solid #111;padding:.5rem 1rem;margin:1rem 0}"
    ".notice p:first-child{font-weight:700}"
    ".skip{position:absolute;left:-999px}.skip:focus{left:1rem;top:1rem;background:#fff;padding:.25rem}"
    "table{border-collapse:collapse;width:100%;margin:1rem 0;font-size:.9rem}"
    "caption{text-align:left;font-weight:700;padding:.25rem 0}"
    "th,td{border:1px solid #444;padding:.25rem .5rem;text-align:left;vertical-align:top;overflow-wrap:anywhere}"
    "pre{white-space:pre-wrap;border:1px solid #444;padding:.5rem}"
    ".print-banner{display:none}"
    "@media "
    "print{.print-banner{display:block;position:fixed;top:0;left:0;right:0;text-align:center;font-weight:700;border-bottom:1px solid #111;background:#fff}"
    "body{padding-top:2rem}footer .notice{position:fixed;bottom:0;left:0;right:0;background:#fff;margin:0}"
    ".skip{display:none}h2{break-after:avoid}table,pre{break-inside:auto}tr{break-inside:avoid}}"
)


def h(text: Any) -> str:
    """HTML-escape a dynamic string (text nodes and attribute values both)."""
    return html.escape(str(text), quote=True)


def csp_for_style(css: str) -> str:
    """The Content-Security-Policy value that allows nothing except the one inline stylesheet, pinned by its hash."""
    digest = base64.b64encode(hashlib.sha256(css.encode("utf-8")).digest()).decode("ascii")
    return f"default-src 'none'; style-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'"


def _html_banner() -> str:
    paragraphs = _notice_paragraphs()
    return '<div class="notice" role="note">' + "".join(f"<p>{h(p)}</p>" for p in paragraphs) + "</div>"


def render_html(report: Union[Report, Mapping[str, Any]], cards: Sequence[MethodCard] = (), note: Optional[str] = None) -> str:
    """One self-contained HTML file. Every dynamic string is escaped; there is no script, remote resource, image or web font."""
    rep = as_dict(report)
    tpl = template_set_of(rep)
    title = tpl.get("render.title")
    out: list[str] = [
        "<!DOCTYPE html>",
        f'<html lang="{h(tpl.get("render.html_lang"))}">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<meta http-equiv="Content-Security-Policy" content="{h(csp_for_style(CSS))}">',
        '<meta name="robots" content="noindex">',
        f"<title>{h(title)} - {h(tpl.get('render.print_banner'))}</title>",
        f"<style>{CSS}</style>",
        "</head>",
        "<body>",
        f'<div class="print-banner" role="note">{h(tpl.get("render.print_banner"))}</div>',
        f'<a class="skip" href="#report">{h(tpl.get("render.skip_link"))}</a>',
        f'<header role="banner">{_html_banner()}</header>',
        '<main id="report">',
        f"<h1>{h(title)}</h1>",
    ]
    if note:
        out.append(f'<p class="note"><em>{h(note)}</em></p>')
    for number_, section in enumerate(build_sections(rep, cards), start=1):
        out.append(f'<section aria-labelledby="sec{number_}"><h2 id="sec{number_}">{h(section.title)}</h2>')
        for block in section.blocks:
            if isinstance(block, P):
                out.append(f"<p>{h(block.text)}</p>")
            elif isinstance(block, UL):
                out.append("<ul>" + "".join(f"<li>{h(item)}</li>" for item in block.items) + "</ul>")
            elif isinstance(block, Table):
                head = "".join(f'<th scope="col">{h(c)}</th>' for c in block.header)
                body = "".join("<tr>" + "".join(f"<td>{h(c)}</td>" for c in row) + "</tr>" for row in block.rows)
                out.append(f"<table><caption>{h(block.caption)}</caption><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
            else:
                out.append(
                    "<section "
                    f'class="method-card"><h3>{h(block.heading)}</h3><pre>{h(BLOCK_OPEN + block.text + BLOCK_CLOSE)}</pre><p>{h(block.digest)}</p></section>'
                )
        out.append("</section>")
    out.extend(["</main>", f'<footer role="contentinfo">{_html_banner()}</footer>', "</body>", "</html>"])
    return "\n".join(out) + "\n"


FORMATS = ("json", "md", "html")


def render(report: Union[Report, Mapping[str, Any]], fmt: str, cards: Sequence[MethodCard] = (), note: Optional[str] = None) -> str:
    """Render in one of `FORMATS`; `note` is printed as given (a synthetic label travels with the rendering)."""
    if fmt == "json":
        if cards:
            check_cards(as_dict(report), cards)
        return render_json(report, note)
    if fmt == "md":
        return render_markdown(report, cards, note)
    if fmt == "html":
        return render_html(report, cards, note)
    raise ValueError(f"unknown format {fmt}; use one of {FORMATS}")
