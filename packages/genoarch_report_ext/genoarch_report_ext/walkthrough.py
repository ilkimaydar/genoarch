"""The worked example: synthetic inputs in `examples/` to one printed summary (README walk-through; the golden file is `examples/worked_output.json`).

Everything is offline and deterministic. The summary is built from the real calls of this package; it holds no clock value and no absolute path.
Research use only.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from . import s16_ga4gh, s16_links, s16_worker, s17_core, s17_fragment, s17_methods, s17_release, s17_status, s17_wording

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOTICE_TEXT = "SYNTHETIC, not a real person"


def _load(directory: Path, name: str) -> Any:
    data = json.loads((directory / name).read_text(encoding="utf-8"))
    if not isinstance(data, Mapping) or data.get("synthetic_notice") != NOTICE_TEXT:
        raise ValueError("example file without the synthetic notice")
    return data


def run_example(directory: Path = EXAMPLES) -> dict[str, Any]:
    """Both halves of the example: the S16 hand-offs and the S17 extras, as one summary dictionary."""
    request, report = _load(directory, "s16_request.synthetic.json"), _load(directory, "s17_report.synthetic.json")
    meta, optin = _load(directory, "release_meta.synthetic.json"), _load(directory, "fragment_optin.synthetic.json")
    links = s16_links.integrate(request)
    route = s16_worker.decide_route(request)
    ga4gh = s16_ga4gh.map_pedigree(s16_links.read_family(request["family"]).pedigree)
    package = s17_release.build_release(meta, report)
    released = s17_fragment.release_fragment(report, optin)
    methods = s17_methods.render_methods(report)
    s04 = links["s04"]
    return {
        "synthetic_notice": NOTICE_TEXT,
        "s16": {
            "phase1": {"usable": links["phase1"]["usable"], "n_persons": links["phase1"]["n_persons"], "s03_parse_ok": links["phase1"]["s03_parse"]["ok"]},
            "route": {"route": route.route, "reasons": list(route.reasons)},
            "s04": {k: s04[k] for k in ("status", "code", "strength", "s16_points", "s04_points", "human_confirmation_required")},
            "s05": {"kinds": [r["kind"] for r in links["s05"]["rows"]], "s05_model": links["s05"]["s05_model"]},
            "ga4gh": {"status": ga4gh["status"], "code": ga4gh["code"]},
            "default_assumed": sorted({f"{r['decision_id']}:{r['label']}" for r in s04["default_assumed"] + route.to_dict()["default_assumed"]}),
        },
        "s17": {
            "shared_notice_ok": s17_core.shared_notice_ok(),
            "status_handoff": {k: v for k, v in s17_status.status_handoff(report).items() if k in ("status", "ceiling_known", "s09", "composed_guarantee")},
            "outside_use": {k: v for k, v in s17_wording.outside_use().items() if k in ("allowed", "reason")},
            "fragment": {
                "status": released["status"],
                "fragment_digest": released["fragment_digest"],
                "interpretation_status": [r["interpretationStatus"] for r in released["fragment"]["phenopacket_interpretations"]],
            },
            "release": {
                "files": [{"name": n, "sha256": h} for n, h in package.manifest_rows()],
                "problems": s17_release.check_package(package),
                "crate_version": package.crate_version,
                "default_assumed": sorted(f"{r['decision_id']}:{r['label']}" for r in package.default_assumed),
            },
            "methods_first_lines": methods["text"].splitlines()[:3],
            "checklists": {name: s17_methods.checklist(name)["n_items"] for name in sorted(s17_methods.STANDARDS)},
        },
    }


def render(summary: Mapping[str, Any]) -> str:
    """The summary as stable text: sorted keys, two-space indent, one final newline."""
    return json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


__all__ = ["EXAMPLES", "render", "run_example"]
