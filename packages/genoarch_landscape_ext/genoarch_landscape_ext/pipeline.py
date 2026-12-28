"""End-to-end example (the worked example of the R12 brief): raw SYNTHETIC files, ingested by this package, run through the R12 engine.

Steps: read the example input, check each raw file for the SYNTHETIC header, ingest Orphadata releases (B2), the designation export (B4) and the seed (B6),
serve ClinVar gene lists through a replay transport (B10), run node 1 and node 2 of `genoarch_landscape` over those sources, apply the stop gate (B9) and
audit the requests that left (B13). Nothing reads the network or the clock: the retrieval times and the as-of dates are in the input file, the transport is
a replay. The engine is imported, never copied; the base fixture of its worked example supplies only what this package does not ingest (Open Targets,
PubMed, trial answers)."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

from genoarch_landscape import synthetic as base
from genoarch_landscape.engine import LandscapeRun, PopulationRun, run_landscape, run_population
from genoarch_landscape.sources import SourceError

from . import oopd, orphadata, seed, synthetic
from .audit import QueryAuditTransport, audit_requests
from .clinvar import ClinVarTransportSources, frame_for_target
from .defaults import Settings, applied_labels, value_text
from .files import SYNTHETIC_HEADER, ExampleFileError, strip_synthetic_header
from .stopgate import Acknowledgement, GateDecision, gate_run


class IngestedSources(ClinVarTransportSources):
    """Replay sources plus a table of sources that are unavailable by decision (for example the export under a refused acquisition mode)."""

    def __init__(self, fixture: Mapping[str, Any], transport: Any, clock: Any, unavailable: Mapping[str, str]) -> None:
        super().__init__(fixture, transport, clock)
        self._unavailable = dict(unavailable)

    def oopd(self) -> dict[str, Any]:
        if "oopd" in self._unavailable:
            raise SourceError(self._unavailable["oopd"], "export not available")
        return super().oopd()

    def seed(self) -> dict[str, Any]:
        if "seed" in self._unavailable:
            raise SourceError(self._unavailable["seed"], "seed not available")
        return super().seed()


@dataclass(frozen=True)
class PipelineResult:
    landscape: LandscapeRun
    population: PopulationRun
    gate: tuple[GateDecision, ...]
    report: dict[str, Any]


def _read(base_dir: Path, name: str) -> bytes:
    return strip_synthetic_header((base_dir / name).read_bytes())


def load_input(path: Path) -> dict[str, Any]:
    """Read the example input; a file without the SYNTHETIC notice is refused (this build reads synthetic files only)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("synthetic_notice") != SYNTHETIC_HEADER:
        raise ExampleFileError("the input file must carry the field synthetic_notice with the SYNTHETIC text")
    return data


def run_pipeline(input_path: Path, settings: Optional[Settings] = None, acknowledgements: Sequence[Acknowledgement] = ()) -> PipelineResult:
    """Ingest, run both nodes, gate, audit. `settings` default to the values written in the input file (DEFAULT_ASSUMED unless the file says otherwise)."""
    data = load_input(input_path)
    root = input_path.parent
    settings = settings or Settings(**data["settings"])
    retrieved_date, retrieved_utc = data["retrieved_date"], data["retrieved_utc"]
    today = datetime.fromisoformat(retrieved_utc.replace("Z", "+00:00")).astimezone(timezone.utc).date()
    raw = data["raw_files"]
    fixture = copy.deepcopy(base.replay_fixture())
    unavailable: dict[str, str] = {}
    report: dict[str, Any] = {"synthetic_notice": SYNTHETIC_HEADER, "retrieved_date": retrieved_date}

    # B2: Orphadata releases, contract test, pick, diff
    listed = [(item["listed_release"], _read(root, item["file"])) for item in raw["orphadata_releases"]]
    contract_checks = [orphadata.check_contract(body) for _, body in listed]
    releases = [orphadata.parse_release(body) for _, body in listed]
    chosen = orphadata.select_release(listed, today)
    diff = orphadata.diff_releases(releases[0], releases[-1])
    fixture["orphadata_releases"] = [r.to_replay() for r in releases]
    fixture["resources"]["orphadata_science"] = orphadata.release_pin(chosen.item, retrieved_utc)
    report["orphadata"] = {
        "contract_ok": [c.ok for c in contract_checks],
        "n_disorders": [c.n_disorders for c in contract_checks],
        "used_version": chosen.item.version,
        "used_released": chosen.item.released,
        "fell_back": chosen.fell_back,
        "age_days": chosen.age_days,
        "diff_first_to_last": diff.to_plain(),
        "licence_note": "LICENCE: AI-use statement unread; UNVERIFIED",
    }
    synonyms = chosen.item.synonym_table()

    # B4: designation export (acquisition under D-S21-4), hash, queue
    export = raw["oopd_export"]
    acquired = oopd.acquire(settings, _read(root, export["file"]) if (root / export["file"]).exists() else None)
    report["oopd"] = {"acquisition": acquired.mode, "status": acquired.status, "note": acquired.note}
    if acquired.status == "ASSESSED" and acquired.body is not None:
        snapshot = oopd.parse_export(acquired.body, export["exported_on"])
        queue = oopd.review_queue(snapshot, synonyms)
        fixture["oopd"] = snapshot.to_replay(synonyms)
        fixture["resources"]["fda_oopd_snapshot"] = dict(fixture["resources"]["fda_oopd_snapshot"], version=f"SYNTHETIC-export-{snapshot.exported}")
        report["oopd"].update(
            {"exported": snapshot.exported, "sha256": snapshot.digest, "n_rows": len(snapshot.rows), "queued_for_review": [q.row_id for q in queue]}
        )
    else:
        fixture.pop("oopd", None)
        unavailable["oopd"] = acquired.status

    # B6: treatable seed (policy under D-S21-5), second keying, held-out comparison
    first, second = seed.parse_seed(_read(root, raw["seed_first_keying"])), seed.parse_seed(_read(root, raw["seed_second_keying"]))
    check = seed.second_person_check(first, second)
    held = seed.held_out_comparison([r.orpha_id for r in first], [line for line in _read(root, raw["held_out_ids"]).decode("utf-8").split("\n")[1:] if line])
    replay_seed = seed.to_replay_seed(first, settings)
    report["seed"] = {
        "policy": settings.seed_policy,
        "completeness": seed.completeness(first),
        "second_keying_agrees": check.agree,
        "differences": [list(d) for d in check.differences],
        "held_out": {"n_seed": held.n_seed, "n_held_out": held.n_held_out, "in_both": list(held.in_both), "missing_from_seed": list(held.held_out_not_in_seed)},
        "licence_note": "LICENCE: confirm CC BY 4.0 (D-S21-5); UNVERIFIED",
    }
    landscape_input = copy.deepcopy(data["landscape"])
    if replay_seed is None:
        fixture.pop("seed", None)
        landscape_input.setdefault("params", {})["treatable_seed"] = False
    else:
        fixture["seed"] = replay_seed

    # B10: ClinVar through a replay transport, audited
    transport = QueryAuditTransport(synthetic.clinvar_transport(base.replay_fixture()["clinvar"]))
    fixture.pop("clinvar", None)
    clock = lambda: datetime(2026, 12, 23, 10, 0, 0, tzinfo=timezone.utc)  # noqa: E731 - an injected, fixed clock (the example input fixes the retrieval time)
    sources = IngestedSources(fixture, transport, clock, unavailable)

    landscape = run_landscape(landscape_input, sources)
    population = run_population(data["population"], sources)
    gate = tuple(gate_run(landscape.outputs, settings, acknowledgements))
    local_values = [data["population"].get("case_id", "")] + [v["id"] for t in data["population"]["targets"] for v in t.get("variants", [])]
    report["clinvar"] = {
        "fetches": [
            {"gene": f.symbol, "status": f.status, "n_total": f.n_total, "n_rows": len(f.rows), "truncated": f.truncated, "n_requests": f.n_requests}
            for f in sources.fetches
        ],
        "request_audit_findings": audit_requests(transport.log, local_values),
        "n_requests_sent": len(transport.log),
    }
    by_gene = {f.symbol: f for f in sources.fetches}
    report["frames"] = [
        frame_for_target(
            t["gene"]["symbol"],
            t["disease"]["id"],
            t["s09"]["modalities_supported"],
            [(v["id"], v["consequence"]) for v in t.get("variants", [])],
            by_gene[t["gene"]["symbol"]],
            retrieved_date,
            settings,
        ).to_plain()
        for t in data["population"]["targets"]
    ]
    report["gate"] = [d.to_plain() for d in gate]
    report["decisions"] = settings.labels()
    report["decisions_applied_in_r12"] = applied_labels()
    return PipelineResult(landscape, population, gate, report)


def summary_lines(result: PipelineResult) -> list[str]:
    """Plain lines: the SYNTHETIC header, the R12 summary of both nodes, then one line per ingest step and per gate decision."""
    lines = [SYNTHETIC_HEADER]  # every text example file starts with the SYNTHETIC line (R13 rule 7); the golden file is such a file
    for o in result.landscape.outputs:
        stratum = o.maturity.stratum if o.maturity else "none"
        lines.append(f"{o.candidate.rank} {o.candidate.disease.id} {o.status} mapping={o.mapping.status} stratum={stratum} stop={o.stop_rule.outcome}")
    for t in result.population.outputs:
        lines.append(f"{t.target.gene} group={t.group_definition} frame={t.frame.label} ({t.frame.rule_id})")
    lines += [f"banner: {b}" for b in result.landscape.banners]
    r = result.report
    lines.append(f"orphadata used={r['orphadata']['used_version']} fell_back={r['orphadata']['fell_back']} contract_ok={r['orphadata']['contract_ok']}")
    oopd_report = r["oopd"]
    lines.append(
        f"oopd acquisition={oopd_report['acquisition']} status={oopd_report['status']} rows={oopd_report.get('n_rows')} "
        f"queued={len(oopd_report.get('queued_for_review', []))}"
    )
    seed_report = r["seed"]
    lines.append(
        f"seed policy={seed_report['policy']} rows={seed_report['completeness']['n']} second_keying_agrees={seed_report['second_keying_agrees']} "
        f"held_out_overlap={len(seed_report['held_out']['in_both'])}/{seed_report['held_out']['n_held_out']}"
    )
    lines.append(f"clinvar requests={r['clinvar']['n_requests_sent']} audit_findings={len(r['clinvar']['request_audit_findings'])}")
    lines += [
        f"frame {f['gene']} label={f['frame']['label']} (cut-offs of the settings; lower bound {f['n_used']} over {len(f['per_variant'])} variant(s))"
        for f in r["frames"]
    ]
    for d in result.gate:
        lines.append(f"gate rank={d.rank} {d.disease_id} outcome={d.outcome} mode={d.mode} step9_may_run={d.step9_may_run}")
    lines += [f"decision {d['decision_id']} ({d['register_id']}) {d['setting']}={d['value']} {d['label']}" for d in r["decisions"]]
    lines += [f"decision {d['decision_id']} ({d['register_id']}) {d['setting']}={value_text(d['value'])} {d['label']}" for d in r["decisions_applied_in_r12"]]
    return lines


def dump_report(result: PipelineResult) -> str:
    return synthetic.dump(result.report)


__all__ = ["IngestedSources", "PipelineResult", "dump_report", "load_input", "run_pipeline", "summary_lines"]
