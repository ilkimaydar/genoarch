"""Load an example case file (a wrapper with `input` and `tables`) and the tables it names into an `ExampleBundle` the pipeline and the harness can run.

The wrapper carries the header "SYNTHETIC, not a real person". File names in it are relative to the wrapper's own folder. This module reads files; the
library modules do not.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional

from .dosage import DosageSnapshot, RecurrentTable, load_dosage_snapshot
from .freq import ReplayFrequencySource
from .genes import GeneTable
from .inputs import InputError, S20Input

HEADER = "SYNTHETIC, not a real person"


@dataclass
class ExampleBundle:
    """A validated input, its file texts by name and the injected replay tables."""

    inp: S20Input
    files: dict[str, str]
    genes: GeneTable
    dosage: list[DosageSnapshot]
    frequency: Optional[ReplayFrequencySource]
    recurrent: Optional[RecurrentTable]
    raw_input: dict[str, Any]


def load_example(path: Path) -> ExampleBundle:
    """Read a wrapper file and everything it names. Raises `InputError` unless the wrapper says it is synthetic and carries the header."""
    path = Path(path)
    wrapper = json.loads(path.read_text(encoding="utf-8"))
    if wrapper.get("synthetic") is not True or wrapper.get("header") != HEADER:
        raise InputError("the example wrapper must be marked synthetic and carry the SYNTHETIC header")
    folder = path.parent
    inp = S20Input.from_dict(wrapper["input"])
    files = {name: (folder / name).read_text(encoding="utf-8") for _kind, name in inp.files}
    tables = wrapper["tables"]
    genes = GeneTable.from_text((folder / tables["genes"]).read_text(encoding="utf-8"), source="SYNTHETIC toy table", resource_id="synthetic_genes")
    dosage = [
        load_dosage_snapshot(
            (folder / item["file"]).read_text(encoding="utf-8"),
            version=item["version"],
            released=item["released"],
            region_text=(folder / item["regions"]).read_text(encoding="utf-8") if item.get("regions") else None,
            synthetic=True,
        )
        for item in tables["dosage"]
    ]
    freq_spec = tables.get("frequency")
    frequency = (
        ReplayFrequencySource.from_text((folder / freq_spec["file"]).read_text(encoding="utf-8"), freq_spec["dataset"], resource_id="synthetic_gnomad_sv")
        if freq_spec
        else None
    )
    rec_spec = tables.get("recurrent")
    recurrent = (
        RecurrentTable.from_text((folder / rec_spec["file"]).read_text(encoding="utf-8"), rec_spec["version"], resource_id="synthetic_recurrent_regions")
        if rec_spec
        else None
    )
    return ExampleBundle(inp, files, genes, dosage, frequency, recurrent, wrapper["input"])


def run_example(bundle: ExampleBundle) -> dict[str, Any]:
    """Run the pipeline on a bundle."""
    from .pipeline import analyse

    return analyse(bundle.inp, bundle.files, genes=bundle.genes, dosage=bundle.dosage, frequency=bundle.frequency, recurrent=bundle.recurrent)


def summary_lines(output: Mapping[str, Any]) -> list[str]:
    """Plain lines for a terminal or a README: one header line, then one line per event. Points are integer hundredths (100 is 1.00)."""
    lines = [f"verdict {output['verdict']}; events {len(output['events'])}; abstentions {len(output['abstentions'])}; shortlist {len(output['shortlist'])}"]
    held = {a["event"]: a for a in output["abstentions"] if "event" in a}
    for event in output["events"]:
        cnv, head = event["cnv"], f"{event['id']}  {event['stratum']}"
        if cnv is not None:
            points = cnv["points"]
            text = f"{head}  codes {','.join(cnv['codes'])}  points {points['total']}  class {cnv['tier_rubric'] or 'none'}"
            if event["id"] in held:
                text += f"  [{held[event['id']]['code']}: tiers {', '.join(cnv['tier_range'])}; range {points['range'][0]}..{points['range'][1]}]"
        elif event["id"] in held:
            text = f"{head}  no class  [{held[event['id']]['code']}]"
        else:
            text = f"{head}  routed to {event.get('route', 'nothing')}"
        lines.append(text)
    return lines
