"""The worked example: loads the SYNTHETIC SX3 inputs in `examples/`, runs the three rows and writes the outputs that `examples/golden/` keeps.

Everything here is invented data (14 synthetic published cases, six synthetic limits cards, 20 synthetic hypotheses). Nothing reads a clock, the
network or a random source: the audit clock is a step counter, and the ledger dates come from the example file.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Optional

from genoarch_prov import ProvenanceLog
from genoarch_prov import verify_chain as verify_prov_chain

from .audit import AuditTrail, trail_issues
from .common import Pin
from .corpus import CorpusIndex
from .ledger import Ledger
from .limits import Card, LimitsInput, LimitsReport, LimitsStrings, LimitsTemplates, S17Fixed, printable_text, render_limits_view
from .lookup import S5cQuery, lookup, make_pin
from .ontology import IcTable
from .summary import csv_text, summarize

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"
GOLDEN_DIR = EXAMPLES_DIR / "golden"
SYNTHETIC_HEADER = "SYNTHETIC, not a real person"
MANIFEST = "walkthrough.synthetic.json"
FILES_5C = "5c_input.synthetic.json"
FILES_17F = "17f_input.synthetic.json"
FILES_8I = "8i_ledger.synthetic.json"
KNOWLEDGE_ASOF = "2026-12-23"  # the as-of date of the synthetic example (also written in the manifest)
RUN_ID = "run_casebook_demo"
# The example's withdrawn hypothesis (h20) has no key left, so the demo first records an invented one for the same case, then withdraws it.
WITHDRAWN_PARTS = {"stage": "S11", "subject": "SYNGENE_Z", "predicate": "retrieval:candidate", "object": "SYN-COMPOUND-20", "source": "synthetic_registry"}


class StepClock:
    """A demo clock: each call returns the next second of a fixed day. It reads nothing from the machine."""

    def __init__(self, start_second: int = 0) -> None:
        self._second = start_second

    def __call__(self) -> str:
        second = self._second
        self._second += 1
        return f"2026-12-23T12:{second // 60:02d}:{second % 60:02d}Z"


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON file written as UTF-8."""
    return json.loads(path.read_text(encoding="utf-8"))


def dump_json(obj: Any, label: Optional[str] = None) -> str:
    """The text of the golden JSON files: sorted keys, one-space indent, ASCII escapes, final line feed. `label` adds the `_label` field
    (`output_hash_of` leaves `_label` out, so the label does not change a hash)."""
    body = dict(obj, _label=f"{SYNTHETIC_HEADER}. {label}") if label is not None else obj
    return json.dumps(body, sort_keys=True, indent=1, ensure_ascii=True) + "\n"


def strip_label(obj: dict[str, Any]) -> dict[str, Any]:
    """A golden JSON file without its `_label` field."""
    return {key: value for key, value in obj.items() if key != "_label"}


def load_5c(directory: Path = EXAMPLES_DIR) -> tuple[CorpusIndex, IcTable, Pin, list[dict[str, Any]]]:
    """The synthetic corpus, the information-content table, its pin and the five raw queries."""
    raw = read_json(directory / FILES_5C)
    corpus = raw["corpus"]
    index = CorpusIndex(
        resource_id=corpus["resource_id"],
        release_id=corpus["release_id"],
        released_at=corpus["released_at"],
        date_quality=corpus["date_quality"],
        pub_id_type="SYNTHETIC_PUB",
        floor=corpus["floor"],
        cases=corpus["cases"],
    )
    ontology = IcTable(raw["ontology"])
    pin = raw["ic_pin"]
    return index, ontology, make_pin(pin["resource_id"], pin["release_id"], pin["released_at"], ontology, pin["date_quality"]), raw["queries"]


def run_5c(directory: Path = EXAMPLES_DIR) -> list[dict[str, Any]]:
    """The five synthetic lookups in order."""
    index, ontology, ic_pin, queries = load_5c(directory)
    outputs = []
    for item in queries:
        pinned = item["corpus_pinned"]
        query = S5cQuery(
            query_id=item["query_id"],
            hpo_present=item["terms"],
            s01_1d_status=item["s01_1d_status"],
            own_publications=item["own_publications"],
            corpus_pin=index.pin() if pinned else None,
        )
        outputs.append(lookup(query, index if pinned else None, ontology, knowledge_asof=KNOWLEDGE_ASOF, ic_pin=ic_pin))
    return outputs


def load_17f(directory: Path = EXAMPLES_DIR, *, report_key: str = "dossier", strings_override: Optional[dict[str, str]] = None) -> LimitsInput:
    """The limits-view input of the example. `report_key` picks `dossier` (all cards present) or `dossier_nocard` (one kind has no card)."""
    raw = read_json(directory / FILES_17F)
    strings = dict(raw["strings"])
    strings.update(strings_override or {})
    modality = {key[3:]: strings.pop(key) for key in list(strings) if key.startswith("md_")}
    return LimitsInput(
        asof=raw["asof"],
        catalogue_release=raw["catalogue_release"],
        catalogue_date=raw["catalogue_date"],
        catalogue_resource_id="synthetic_card_catalogue",
        templates=LimitsTemplates(
            strings=LimitsStrings(**strings, modality_text=modality), s17_fixed=S17Fixed(**raw["s17_fixed"]), ruo_notice=raw["ruo_notice"]
        ),
        cards=[Card.model_validate(card) for card in raw["cards"]],
        report=LimitsReport.model_validate(raw[report_key]),
    )


def run_17f(directory: Path = EXAMPLES_DIR) -> dict[str, dict[str, Any]]:
    """The three limits-view outputs: the built page, the page with one kind of limit lacking a card, and the page a poisoned template refuses."""
    return {
        "view": render_limits_view(load_17f(directory)),
        "nocard": render_limits_view(load_17f(directory, report_key="dossier_nocard")),
        "refused": render_limits_view(load_17f(directory, strings_override={"h2": "What was ruled out"})),
    }


def ledger_pin() -> Pin:
    """The pin of the synthetic ledger (the example's)."""
    return Pin(resource_id="synthetic_ledger", release_id="SYN-8I-0.0.1", released_at=KNOWLEDGE_ASOF, date_quality="release")


def build_8i(directory: Path = EXAMPLES_DIR, *, path: Optional[Path] = None, audit: Optional[AuditTrail] = None) -> Ledger:
    """Replay the example's events into a new ledger, entry by entry, through the same rules that guard every append."""
    raw = read_json(directory / FILES_8I)
    ledger = Ledger(raw["known_dossiers"], ledger_pin=ledger_pin(), path=path, audit=audit)
    withdrawn = next(entry for entry in raw["entries"] if entry["state"] == "tombstoned")
    for entry in raw["entries"]:
        kind = entry["kind"]
        if kind == "hypothesis" and entry["state"] == "active":
            ledger.record_hypothesis(
                entry_id=entry["entry_id"],
                case_ref=entry["case_ref"],
                dossier_sha256=entry["dossier_sha256"],
                key_parts=entry["key_parts"],
                asof=entry["asof"],
                tier=entry["tier"],
                recorded_at=entry["recorded_at"],
            )
        elif kind == "hypothesis":
            ledger.record_hypothesis(
                entry_id="h20_original",
                case_ref=withdrawn["case_ref"],
                dossier_sha256=raw["known_dossiers"][0],
                key_parts=WITHDRAWN_PARTS,
                asof="2025-06-01",
                tier="T3",
                recorded_at=entry["recorded_at"],
            )
            parts_hash = ledger.entries[-1]["hypothesis_hash"]
            ledger.tombstone(
                hypothesis_hash=parts_hash, entry_id=entry["entry_id"], purge_receipt_id=entry["receipt"]["purge_receipt_id"], recorded_at=entry["recorded_at"]
            )
        elif kind == "outcome":
            ledger.record_outcome(
                entry_id=entry["entry_id"],
                hypothesis_hash=entry["hypothesis_hash"],
                outcome_kind=entry["outcome_kind"],
                result=entry["result"],
                source=entry["source"],
                event_date=entry["event_date"],
                recorded_at=entry["recorded_at"],
                entered_by=entry["entered_by"],
                note_code=entry["note_code"],
                candidate_id=entry.get("candidate_id"),
                supersedes=entry.get("supersedes"),
            )
        else:
            ledger.record_candidate(
                entry_id=entry["entry_id"],
                candidate_id=entry["candidate_id"],
                hypothesis_hash=entry["hypothesis_hash"],
                source=entry["source"],
                observed_status=entry["observed_status"],
                observed_on=entry["observed_on"],
                state=entry["state"],
                recorded_at=entry["recorded_at"],
                supersedes=entry.get("supersedes"),
            )
    return ledger


def refused_record(directory: Path = EXAMPLES_DIR) -> dict[str, Any]:
    """The refusal envelope of an attempt to record a hypothesis whose dossier hash is not a stored dossier."""
    raw = read_json(directory / FILES_8I)
    ledger = Ledger(raw["known_dossiers"], ledger_pin=ledger_pin())
    result = ledger.record_hypothesis(
        entry_id="h_refused",
        case_ref="cr_01",
        dossier_sha256="sha256:" + "ab" * 32,
        key_parts=WITHDRAWN_PARTS,
        asof="2025-06-01",
        tier="T2",
        recorded_at="2026-12-23",
    )
    assert result.refusal is not None
    return result.refusal


def run_demo(directory: Path = EXAMPLES_DIR, out: Optional[Path] = None) -> dict[str, Any]:
    """Run the three rows and the audit trail. With `out`, write the output files; the returned dictionary holds the same content and the summary lines."""
    manifest = read_json(Path(directory) / MANIFEST)
    if not str(manifest.get("_label", "")).startswith("SYNTHETIC") or manifest.get("knowledge_asof") != KNOWLEDGE_ASOF:
        raise ValueError("the example manifest must be labelled SYNTHETIC and carry the as-of date of the example")
    out_path = Path(out) if out is not None else None
    with tempfile.TemporaryDirectory() as scratch:  # with no output folder the audit chain is built in a temporary folder that is removed at the end
        log = ProvenanceLog((out_path if out_path is not None else Path(scratch)) / "audit.jsonl")
        if out_path is not None and log.count:
            raise ValueError("the output folder already holds an audit log")
        return _run(Path(directory), out_path, log)


def _run(directory: Path, out_path: Optional[Path], log: ProvenanceLog) -> dict[str, Any]:
    events: list[dict[str, Any]] = []

    def sink(kind: str, **fields: Any) -> Any:
        event = log.append(kind, **fields)
        events.append(event)
        return event

    trail = AuditTrail(sink, run_id=RUN_ID, clock=StepClock(), review_after_refusals=None)  # type: ignore[arg-type]
    lookups = run_5c(directory)
    for output in lookups:
        trail.lookup(output)
    pages = run_17f(directory)
    for output in pages.values():
        trail.render(output)
        for event in output["refusal_events"]:
            trail.refusal(event)
    ledger = build_8i(directory, path=(out_path / "8i_ledger.jsonl") if out_path is not None else None, audit=trail)
    summary = summarize(ledger.entries, ledger_pin=ledger_pin(), knowledge_asof=KNOWLEDGE_ASOF, csv_name="8i_counts.csv")
    refused = refused_record(directory)
    result = {
        "5c": lookups,
        "17f": pages,
        "8i_summary": summary,
        "8i_refused": refused,
        "8i_csv": csv_text(summary["counts"]),
        "17f_text": printable_text(pages["view"]),
    }
    chain_ok = not ledger.verify()
    result["lines"] = _lines(result, len(ledger), chain_ok, trail, ledger, events)
    if out_path is not None:
        out_path.mkdir(parents=True, exist_ok=True)

        def put(name: str, body: dict[str, Any]) -> None:
            (out_path / name).write_text(dump_json(body, f"Golden output of the genoarch_casebook worked example ({name})."), encoding="utf-8")

        put("5c_output.json", {"outputs": lookups})
        put("17f_view.json", pages["view"])
        (out_path / "17f_view.txt").write_text(result["17f_text"], encoding="utf-8")
        put("17f_view_nocard.json", pages["nocard"])
        put("17f_view_refused.json", pages["refused"])
        put("8i_summary.json", summary)
        (out_path / "8i_counts.csv").write_text(result["8i_csv"], encoding="utf-8", newline="")
        put("8i_refused.json", refused)
        (out_path / "demo_stdout.txt").write_text("\n".join(result["lines"]) + "\n", encoding="utf-8")
        verify_prov_chain(out_path / "audit.jsonl")
    return result


def _lines(result: dict[str, Any], n_entries: int, chain_ok: bool, trail: AuditTrail, ledger: Ledger, events: list[dict[str, Any]]) -> list[str]:
    lines = []
    for output in result["5c"]:
        reason = output["abstention"]["reason"] if output["abstention"] else "-"
        lines.append(f"5c {output['query_id']}: {output['status']} rows={len(output['rows'])} masked_cases={output['n_masked_cases']} reason={reason}")
    for name, output in result["17f"].items():
        view = output["view"]
        detail = f"words={view['words']} grade={view['fk_grade']} blocked={view['release_blocked']}" if view else "no page"
        reason = output["abstention"]["reason"] if output["abstention"] else "-"
        lines.append(f"17f {name}: {output['status']} {detail} reason={reason}")
    counts = result["8i_summary"]["counts"]
    lines.append(
        f"8i ledger: entries={n_entries} chain_ok={chain_ok} active={counts['n_active_hypotheses']} prospective={counts['n_with_prospective_outcome']} "
        f"pre_asof={counts['n_pre_asof_only']} not_reported={counts['n_not_reported']} tombstoned={counts['n_tombstoned']}"
    )
    lines.append(f"8i refused: {result['8i_refused']['status']} reason={result['8i_refused']['abstention']['reason']}")
    issues = trail_issues(events, ledger_entries=ledger.entries)
    lines.append(f"audit: events={len(events)} refusals={trail.refusals} issues={len(issues)}")
    return lines
