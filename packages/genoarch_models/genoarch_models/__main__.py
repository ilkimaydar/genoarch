"""Command line: `python -m genoarch_models <command>`.

Commands: `matrix` (write or check the model matrix), `list` (registry entries), `validate` (registry, cost table and corrections), `gate` (one gate
decision as JSON), `estimate` (cost bands and quotas) and `demo` (an offline adapter flow on SYNTHETIC fixtures). Nothing here reads the network or the
clock, and every output is deterministic.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

from . import __version__
from .errors import ModelsError
from .estimator import estimate_job, estimate_step, estimate_to_json, estimate_zerogpu, get_cost_table
from .gate import EndUserContext, OperatorProfile, can_call
from .matrix import check_matrix, get_corrections, write_matrix
from .registry import get_registry
from .vocab import CallMode, CredentialKind, Funding, OperatorKind, OrgType


def _dump(data: Any) -> str:
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def _tri(value: str) -> Optional[bool]:
    return {"yes": True, "no": False, "unknown": None}[value]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m genoarch_models", description="Model and service adapter layer (offline, research use only).")
    parser.add_argument("--version", action="version", version=f"genoarch-models {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    m = sub.add_parser("matrix", help="write model_matrix.md and model_matrix.json from the registry")
    m.add_argument("--out", default=".", help="directory to write into (default: the current directory)")
    m.add_argument("--check", action="store_true", help="write nothing; exit 1 if the files in --out differ from what would be written")

    sub.add_parser("list", help="list registry entries")
    sub.add_parser("validate", help="load and validate the registry, the cost table and the corrections")

    g = sub.add_parser("gate", help="print one gate decision as JSON")
    g.add_argument("model_id")
    g.add_argument("--operator", choices=[k.value for k in OperatorKind], default=OperatorKind.NON_COMMERCIAL_INDIVIDUAL.value)
    g.add_argument("--billing", action="store_true", help="billing is switched on")
    g.add_argument("--paid-tier", action="store_true", help="the operator has the paid Gemini tier")
    g.add_argument("--gates-accepted", nargs="*", default=[], metavar="MODEL_ID")
    g.add_argument("--terms-reviewed", nargs="*", default=[], metavar="MODEL_ID")
    g.add_argument("--decisions", nargs="*", default=[], metavar="TOKEN")
    g.add_argument("--call-mode", choices=[k.value for k in CallMode], default=CallMode.PLATFORM_CALL.value)
    g.add_argument("--org-type", choices=[k.value for k in OrgType], default=OrgType.NONE.value)
    g.add_argument("--funding", choices=[k.value for k in Funding], default=Funding.FREE.value)
    g.add_argument("--credential", choices=[k.value for k in CredentialKind], default=CredentialKind.NONE.value)
    g.add_argument("--accepted-terms", nargs="*", default=[], metavar="TERMS")
    g.add_argument("--patient-derived", choices=["yes", "no", "unknown"], default="unknown")
    g.add_argument("--eea", choices=["yes", "no", "unknown"], default="unknown", help="users in the EEA, Switzerland or the UK")
    g.add_argument("--clinical", action="store_true", help="the output would be framed as clinical")
    g.add_argument("--cache-output", action="store_true")
    g.add_argument("--train-ml", action="store_true", help="the output would train an ML model")
    g.add_argument("--downstream", action="append", default=[], metavar="STEP")

    e = sub.add_parser("estimate", help="cost bands and quotas from the sourced cost table")
    esub = e.add_subparsers(dest="what", required=True)
    ej = esub.add_parser("job")
    ej.add_argument("flavor")
    ej.add_argument("seconds", type=int)
    es = esub.add_parser("step")
    es.add_argument("step")
    es.add_argument("--tier")
    es.add_argument("--flavor")
    es.add_argument("--seconds", type=int)
    ez = esub.add_parser("zerogpu")
    ez.add_argument("size", choices=["large", "xlarge"])
    ez.add_argument("seconds", type=int)
    ez.add_argument("account", choices=["unauthenticated", "free", "pro", "team_member", "enterprise_member"])

    sub.add_parser("demo", help="an offline adapter flow on SYNTHETIC fixtures")
    return parser


def _cmd_matrix(args: argparse.Namespace) -> int:
    out = Path(args.out)
    if args.check:
        stale = check_matrix(out)
        for name in stale:
            print(f"stale or missing: {out / name}", file=sys.stderr)
        return 1 if stale else 0
    for path in write_matrix(out):
        print(path)
    return 0


def _cmd_list(_: argparse.Namespace) -> int:
    for entry in get_registry().entries:
        print(f"{entry.id}\t{entry.kind.value}\t{entry.may_call.value}\t{entry.licence.klass.value}")
    return 0


def _cmd_validate(_: argparse.Namespace) -> int:
    registry, costs, corrections = get_registry(), get_cost_table(), get_corrections()
    print(f"registry: {len(registry.entries)} entries, digest {registry.digest}")
    print(f"cost table: {len(costs.flavors)} flavors, {len(costs.steps)} step routes")
    print(
        f"corrections: {len(corrections.cells)} cell corrections, {len(corrections.marked_without_wording)} marked cells, "
        f"{len(corrections.conflicts)} conflicts"
    )
    return 0


def _cmd_gate(args: argparse.Namespace) -> int:
    operator = OperatorProfile(
        kind=OperatorKind(args.operator), billing_enabled=args.billing, gates_accepted=frozenset(args.gates_accepted),
        terms_reviewed=frozenset(args.terms_reviewed), decisions=frozenset(args.decisions), gemini_paid_tier=args.paid_tier,
    )
    context = EndUserContext(
        call_mode=CallMode(args.call_mode), org_type_attested=OrgType(args.org_type), funding=Funding(args.funding), credential=CredentialKind(args.credential),
        accepted_terms=frozenset(args.accepted_terms), patient_derived_input=_tri(args.patient_derived), clinical_framing=args.clinical,
        train_ml_on_output=args.train_ml, cache_output=args.cache_output, downstream_steps=tuple(args.downstream), eea_ch_uk=_tri(args.eea),
    )
    decision = can_call(args.model_id, operator, context)
    sys.stdout.write(_dump(decision.model_dump(mode="json")))
    return 0


def _cmd_estimate(args: argparse.Namespace) -> int:
    if args.what == "job":
        sys.stdout.write(estimate_to_json(estimate_job(args.flavor, args.seconds)))
    elif args.what == "step":
        sys.stdout.write(estimate_to_json(estimate_step(args.step, tier=args.tier, flavor_id=args.flavor, run_seconds=args.seconds)))
    else:
        sys.stdout.write(estimate_to_json(estimate_zerogpu(args.size, args.seconds, args.account)))
    return 0


def _cmd_demo(_: argparse.Namespace) -> int:
    from .adapters import SYNTHETIC_REVISION, get_adapter
    from .transport import ReplayTransport, load_fixture

    inputs = load_fixture("example_inputs.synthetic.json")["inputs"]
    operator = OperatorProfile(kind=OperatorKind.NON_COMMERCIAL_ORG)
    context = EndUserContext(patient_derived_input=False, eea_ch_uk=False)
    transport = ReplayTransport.from_fixture("cellgemma.synthetic.json")
    response = get_adapter("cellgemma").call(
        inputs["cellgemma"], operator=operator, context=context, retrieval_date="2026-12-23", transport=transport, model_revision=SYNTHETIC_REVISION,
        synthetic=True,
    )
    blocked = get_adapter("alphafold_server").call(inputs["alphafold_server"], operator=operator, context=context, retrieval_date="2026-12-23", synthetic=True)
    document = {
        "note": "SYNTHETIC offline demo: no model was called",
        "cellgemma": response.model_dump(mode="json"),
        "alphafold_platform_call": blocked.model_dump(mode="json"),
    }
    sys.stdout.write(_dump(document))
    return 0


_COMMANDS = {"matrix": _cmd_matrix, "list": _cmd_list, "validate": _cmd_validate, "gate": _cmd_gate, "estimate": _cmd_estimate, "demo": _cmd_demo}


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(list(argv) if argv is not None else None)
    try:
        return _COMMANDS[args.command](args)
    except ModelsError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
