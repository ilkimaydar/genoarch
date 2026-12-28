"""Helpers for building synthetic records in tests. Nothing here is real data."""
import copy
import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"
# Test strings that look like an email address are built at run time, so no file in the package contains one (udp-identifier-hygiene).
AT = chr(64)


def load_cgr(name: str) -> dict:
    """One of the six synthetic CGR records copied from the SF1 examples (each carries `example_marker`)."""
    return json.loads((FIXTURES / "sf1_cgr" / f"cgr_{name}.synthetic.json").read_text(encoding="utf-8"))


def mutate(record: dict, **changes) -> dict:
    """A deep copy of `record` with dotted-path assignments applied, e.g. mutate(r, **{"retention.class": "R0"})."""
    out = copy.deepcopy(record)
    for path, value in changes.items():
        node = out
        *parents, leaf = path.split(".")
        for part in parents:
            node = node[int(part)] if isinstance(node, list) else node[part]
        if isinstance(node, list):
            node[int(leaf)] = value
        else:
            node[leaf] = value
    return out


def minimal_case(**overrides) -> dict:
    """The smallest valid CaseSpec v2 as a dict (synthetic ids), with keyword overrides."""
    base = {"case_id": "case_synth00001", "created_year": 2026, "requested_stages": ["phenotype_rank"]}
    base.update(overrides)
    return base


def error_types(exc) -> list[str]:
    """Error type codes of a pydantic ValidationError, without inputs."""
    return [e["type"] for e in exc.errors(include_input=False)]
