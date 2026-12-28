"""The pipeline: `screen_ext` runs `genoarch_safety.screen` behind the readers of this package and adds the extension blocks.

Order of the readers, outermost first: licence wiring (a gated source is never read), the ClinGen table (when given), the organ table (when given),
the raw-search second read of a label, then the reader that the caller passes (a replay reader over SYNTHETIC fixtures in the tests and the example).
After the screen, each output is relabelled where the wiring says so, the label history is read and applied (compound subjects), and the extension
blocks are built. Every outward step stays a draft: nothing here sends, files, pushes or publishes anything, and nothing here opens a connection.

The result carries the assumptions (each with its decision id and the label DEFAULT_ASSUMED), the licence wiring, the verification words, and for
each subject the S14 output plus its extension blocks. Flags only: no verdict, no score, no ranking; absence of a record is never reported as safety.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Mapping, Optional

from genoarch_connectors import Transport
from genoarch_connectors.results import format_timestamp
from genoarch_safety import Coverage, S14Input, S14Output, ScreenResult, SourceReader, render_text, rules, screen
from genoarch_safety.sources import DAILYMED_NAME, SourceReading

from .clingen import ClinGenTable, ClinGenTableReader, shown_not_flagged
from .defaults import DEFAULTS, UNVERIFIED_ITEMS, Settings, assumption_rows
from .labelhistory import HistoryReader, apply_label_history, case_asof_fields, label_set_ids
from .licence import LicenceWiredReader, WiringRow, build_wiring, fix_next_step, relabel, taint_violations
from .openfda import RawSearchReader
from .phewas import EMPTY_ORGAN_TABLE, OrganTable, OrganTableReader, locus_context
from .rebuild import rebuild_output
from .table import panel_label, review_state
from .trials import review_sample, stop_reason_ledger, summarise_review
from .wording import check_tree

EXT_NAME = "genoarch_safety_ext"
EXT_VERSION = "0.1.0"
CATALOGUES = {"gwas": "GWAS Catalog", "finngen": "FinnGen R12"}


class WiringError(RuntimeError):
    """An output broke a licence rule after the wiring ran. This is a defect, so it stops the run instead of returning the output."""


@dataclass(frozen=True)
class ExtSubject:
    name: str
    kind: str
    output: S14Output
    blocks: dict[str, Any]


@dataclass(frozen=True)
class ExtResult:
    settings: Settings
    wiring: dict[str, WiringRow]
    subjects: list[ExtSubject]
    base: ScreenResult
    assumptions: list[dict[str, Any]]
    review: dict[str, Any]
    panel: dict[str, Any]

    def to_dict(self, *, synthetic_notice: Optional[str] = None) -> dict[str, Any]:
        """Plain JSON data, byte-stable for a fixed clock."""
        head: dict[str, Any] = {"synthetic_notice": synthetic_notice} if synthetic_notice else {}
        return {
            **head,
            "package": EXT_NAME,
            "version": EXT_VERSION,
            "research_use_only": True,
            "assumptions": self.assumptions,
            "kind_table": self.review,
            "vital_panel": self.panel,
            "licence_wiring": [self.wiring[k].to_dict() | {"key": k} for k in sorted(self.wiring)],
            "unverified": list(UNVERIFIED_ITEMS),
            "subjects": [{"name": s.name, "kind": s.kind, "s14_output": s.output.to_dict(), "ext": s.blocks} for s in self.subjects],
        }


def _readings_by_subject(result: ScreenResult) -> dict[int, list[SourceReading]]:
    by_key = {r.request_key: r for r in result.readings}
    out: dict[int, list[SourceReading]] = {}
    for call in result.calls:
        reading = by_key.get(call.request_key) if call.request_key else None
        if reading is not None:
            out.setdefault(call.subject_index, []).append(reading)
    return out


def _replace_gap(output: S14Output, source: str, status: str, reason: str) -> S14Output:
    row = Coverage(source=source, status=status, reason=reason, message=rules.gap_message(source, reason))  # type: ignore[arg-type]
    return rebuild_output(output, coverage=[row if c.source == source else c for c in output.coverage])


def screen_ext(
    inp: S14Input,
    reader: SourceReader,
    *,
    clock: Callable[[], datetime],
    register: Any = None,
    settings: Settings = DEFAULTS,
    clingen_table: Optional[ClinGenTable] = None,
    organ_table: OrganTable = EMPTY_ORGAN_TABLE,
    transport: Optional[Transport] = None,
    sink: Optional[Callable[..., Any]] = None,
    run_id: Optional[str] = None,
    review_sample_size: int = 3,
    review_salt: str = "s14-review-sample",
) -> ExtResult:
    """Screen every subject under the settings. `register` is a `genoarch_resources` register (or anything with `get(id)`); `transport` serves the
    label-history reads and is optional. Without a register, every source is unresolved and the default fails closed."""
    inp = settings.apply_to(inp)
    wiring = build_wiring(register, settings)
    raw = RawSearchReader(reader)
    chain: SourceReader = raw
    if organ_table.pairs:
        chain = OrganTableReader(chain, organ_table)
    if clingen_table is not None:
        chain = ClinGenTableReader(chain, clingen_table, clock)
    chain = LicenceWiredReader(chain, wiring)
    result = screen(inp, chain, clock=clock, sink=sink, run_id=run_id)
    readings = _readings_by_subject(result)
    history_reader = HistoryReader(transport, clock) if transport is not None else None
    stamp = format_timestamp(clock())
    subjects: list[ExtSubject] = []
    for index, (subject, produced) in enumerate(zip(inp.subjects, result.outputs)):
        output = relabel(produced, wiring)
        mine = readings.get(index, [])
        blocks: dict[str, Any] = {}
        if subject.kind == "target":
            if clingen_table is not None and subject.gene is not None:
                cg = wiring["clingen"]
                record = clingen_table.lookup(subject.gene.symbol)
                if cg.action == "gate":
                    blocks["clingen_table"] = {"read": False, "reason": "gated by the licence wiring", "effective_class": cg.effective_class}
                else:
                    blocks["clingen_table"] = {
                        "read": True,
                        "header_date": clingen_table.header_date,
                        "n_records": len(clingen_table.records),
                        "record_found": record is not None,
                        "shown_not_flagged": shown_not_flagged(record) if record is not None else [],
                        "note": "Read from a SYNTHETIC table text; the licence line of the real table is absent, so a person must read the terms.",
                    }
            context = [
                row
                for reading in mine
                if reading.source_key in CATALOGUES
                for row in locus_context(reading, inp.params, catalogue=CATALOGUES[reading.source_key])
            ]
            blocks["locus_context"] = context
            if organ_table.pairs:
                blocks["organ_table"] = {"rows": len(organ_table.pairs), "note": "A table supplied by a person; a trait that is not listed gets no organ."}
        else:
            ctgov = [r for r in mine if r.source_key == "ctgov"]
            if ctgov:
                ledger = stop_reason_ledger(ctgov[0])
                sample = review_sample(ctgov[0], review_sample_size, salt=review_salt)
                blocks["stop_reasons"] = ledger.to_dict()
                blocks["review_sample"] = {"items": sample, "summary": summarise_review(sample, {})}
            dm = wiring["dailymed"]
            ids = label_set_ids([r for r in mine if r.source_key == "fda_label"])
            if dm.action == "gate":
                output = _replace_gap(output, DAILYMED_NAME, "NOT_ASSESSED_LICENCE", dm.reason)
                blocks["label_history"] = {"read": False, "reason": "gated by the licence wiring", "effective_class": dm.effective_class}
            elif history_reader is not None and ids:
                outcomes = [history_reader.read(set_id) for set_id in ids]
                output = apply_label_history(output, outcomes, as_of=inp.as_of, licence_class=dm.effective_class, retrieved_at=stamp)
                blocks["label_history"] = {
                    "read": True,
                    "set_ids": len(ids),
                    "assessed": sum(1 for o in outcomes if o.status == "ASSESSED"),
                    "gaps": sorted(o.status for o in outcomes if o.status != "ASSESSED"),
                    "effective_class": dm.effective_class,
                    "note": "Versions are dated; the older text is not read, so no heading of an older version is known.",
                }
            if raw.log:
                blocks["raw_search"] = {"second_reads": len(raw.log), "used": sum(1 for e in raw.log if e["result"] == "used")}
        blocks["asof"] = case_asof_fields(output)
        problems = taint_violations(output.to_dict(), wiring)
        if problems:
            raise WiringError("; ".join(problems))
        check_tree(blocks)
        subjects.append(ExtSubject(subject.name, subject.kind, output, blocks))
    rows = assumption_rows(settings, share_alike_panel=inp.params.share_alike_panel, table_digest=review_state(settings)["table_digest"])
    check_tree(rows)
    return ExtResult(settings, wiring, subjects, result, rows, review_state(settings), panel_label(settings))


# ------------------------------------------------------------------------------------------------------------------------------------ text


def _wiring_lines(wiring: Mapping[str, WiringRow]) -> list[str]:
    lines = ["Licence wiring (the register wins unless the settings say otherwise; every disputed reading stays UNVERIFIED):"]
    for key in sorted(wiring):
        row = wiring[key]
        if row.register_class == row.s14_class and row.action == "read":
            continue
        lines.append(
            f"  {row.source}: S14 class {row.s14_class}, register class {row.register_class}, effective class {row.effective_class}; "
            f"{row.action.replace('_', ' ')} ({row.direction})"
        )
    return lines


def render_ext_text(result: ExtResult, *, synthetic_notice: Optional[str] = None) -> str:
    """The result as text: assumptions, licence wiring, then each subject's Step 15 text and its extension blocks. Every line passes the wording guard."""
    lines: list[str] = [synthetic_notice, ""] if synthetic_notice else []
    lines += [f"{EXT_NAME} {EXT_VERSION}: research use only. Flags, not a verdict. Every output here is a local draft; nothing is sent or filed.", ""]
    lines.append("Assumed defaults (DEFAULT_ASSUMED while the default stands, SET_BY_CALLER when a setting was changed):")
    for row in result.assumptions:
        lines.append(f"  {row['decision_id']} [{row['label']}] {row['topic']}: {row['value']}")
    lines.append(f"  Kind table digest {result.review['table_digest'][:16]}; sign-off state: {result.review['signoff']}; panel {result.panel['panel']}.")
    lines += ["", *_wiring_lines(result.wiring)]
    for subject in result.subjects:
        lines += ["", f"=== {subject.name} ({subject.kind}) ===", *(fix_next_step(line) for line in render_text(subject.output).rstrip("\n").splitlines())]
        blocks = subject.blocks
        lines.append("Extension blocks:")
        lines.append(f"  as-of fields: {blocks['asof']}")
        if "clingen_table" in blocks:
            c = blocks["clingen_table"]
            if c["read"]:
                lines.append(f"  ClinGen table: header date {c['header_date']}, {c['n_records']} records, record found: {c['record_found']}")
                lines += [f"    shown, not flagged: source value {s['source_value']} on the {s['side']} side, {s['shown_as']}" for s in c["shown_not_flagged"]]
            else:
                lines.append(f"  ClinGen table: not read ({c['reason']})")
        for row in blocks.get("locus_context", []):
            lines.append(
                f"  locus context ({row['catalogue']}): variant {row['variant']}, {row['reason'].replace('_', ' ')}"
                + (f", {row['distance_bp']} bp from the gene" if row["distance_bp"] else "")
                + "; not a flag"
            )
        if "stop_reasons" in blocks:
            s = blocks["stop_reasons"]
            lines.append(
                f"  stopped trials: {s['n_stopped']} of {s['n_studies']}; by class {s['by_class']}; "
                f"no rule placed {s['unclassified_ids']}; no reason given {s['no_reason_ids']}"
            )
            lines.append(f"  review sample: {blocks['review_sample']['summary']['n_sampled']} sampled, status {blocks['review_sample']['summary']['status']}")
        if "label_history" in blocks:
            lines.append(f"  label history: {blocks['label_history']}")
        if "raw_search" in blocks:
            lines.append(f"  raw search: {blocks['raw_search']}")
    text = "\n".join(lines).rstrip() + "\n"
    check_tree(text.splitlines())
    return text
