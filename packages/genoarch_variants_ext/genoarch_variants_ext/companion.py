"""S02 task T-15 (flag OWNER, decision D29): the local companion for large WGS or gVCF files (Docker with `--network none`).

S02 section 4: "Large WGS or gVCF: a local companion in Docker with `--network none`"; section 11: "Browser cannot establish the egress guard: refuse to
ingest; offer the local companion" and large files "stream, then fall back to the companion". Decision D29 (default `DEFAULT_ASSUMED:D29`): build after the
first release; S02 positions the companion as the route for large files. The setting `Assumptions.companion_assays` (default WGS and GVCF) names the assays
that are routed there; an empty tuple is the owner's option (c), "drop it and cap input size".

This module holds the parts that can be tested without a container: the routing rule, the isolation check (the only network interface a container with
`--network none` has is the loopback), the argument list of the `docker run` call (never executed here; flag spelling is from memory and
UNVERIFIED), and the job
runner, which accepts an injected runner for the S02 pipeline and lets only the aggregate report leave, after the egress screen of `genoarch_variants`.

Refusals are fixed text with no partial output. A pipeline error that raises `EgressViolation` (VER11-002 records that a sample column named like
ordinary report
text, such as `S` or `pass`, does this) is turned into a refusal here, by this module's own handler; the pipeline package is not changed.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Optional

from genoarch_variants.egress import EgressViolation, screen_report

from ._common import IngestError, dump
from .assumptions import DEFAULTS, Assumptions, label

COMPANION_LABEL = label("D29")
LOOPBACK_NAMES = frozenset({"lo", "lo0"})
_FORBIDDEN_FLAGS = ("--network", "--net", "-p", "--publish", "-P", "--publish-all", "--privileged", "--add-host", "--dns")
REFUSAL_TEXT = "The report did not pass the check that keeps it free of names and personal text, so nothing was written. Nothing was sent off your device."
_FAILED_TEXT = "The job could not finish, so nothing was written. Nothing was sent off your device."  # VER20-20: fixed, never the text of the error


def route(assay: str, *, over_memory_budget: bool = False, settings: Assumptions = DEFAULTS) -> dict[str, Any]:
    """Where a file of this assay runs: `companion` for the assays in the settings or any file over the browser's memory budget, else `browser`."""
    companion = over_memory_budget or assay.upper() in {a.upper() for a in settings.companion_assays}
    reason = "over the browser memory budget" if over_memory_budget else "assay routed to the companion" if companion else "assay runs in the browser"
    return {"assay": assay, "default_label": COMPANION_LABEL, "reason": reason, "route": "companion" if companion else "browser"}


def system_interfaces() -> list[str]:
    """Names of the network interfaces of this machine (empty when the platform cannot list them)."""
    import socket  # imported here, not at module level: importing this package must load no network module

    try:
        return [name for _, name in socket.if_nameindex()]
    except (AttributeError, OSError):
        return []


def check_isolation(interfaces: Optional[Sequence[str]] = None) -> dict[str, Any]:
    """True only when every interface is a loopback, which is all a container run with `--network none` has. An empty or unreadable list is not isolated."""
    names = list(system_interfaces() if interfaces is None else interfaces)
    extra = [n for n in names if n not in LOOPBACK_NAMES]
    return {"extra_interfaces": len(extra), "isolated": bool(names) and not extra}


def docker_run_argv(image: str, input_dir: str, output_dir: str, *, extra: Sequence[str] = ()) -> list[str]:
    """The `docker run` argument list for one job: no network, a read-only root, the input mounted read-only and one output folder. Never executed here."""
    for item in extra:
        if item.split("=")[0] in _FORBIDDEN_FLAGS:
            raise IngestError("DOCKER_FLAG_REFUSED", "the job may not change the network or privilege flags")
    if not image or image.startswith("-") or any(c in image for c in " \t\n"):  # an image named like a flag would be read as one (VER20-19)
        raise IngestError("DOCKER_IMAGE_INVALID", "the image name is empty, starts with a dash or holds white space")
    return [
        "docker", "run", "--rm", "--network", "none", "--read-only",
        "-v", f"{input_dir}:/data/in:ro", "-v", f"{output_dir}:/data/out",
        *extra, image,
    ]  # fmt: skip


def run_job(
    text: str, runner: Callable[[str], Mapping[str, Any]], *, forbidden: Sequence[str] = (), interfaces: Optional[Sequence[str]] = None
) -> dict[str, Any]:
    """Run the injected pipeline on the file text inside an isolated machine and return only the screened aggregate report.

    `status` is `ok` (with `report`), or `refused` with a fixed `code` and no report: NOT_ISOLATED (an interface other than the loopback exists),
    EGRESS_REFUSED (the screen found a problem or the pipeline raised EgressViolation), RUNNER_FAILED (the pipeline raised any other error; this code is this
    package's own, UNVERIFIED in the spec). The refusal never repeats a line of the input, and never the text of an error.
    """
    isolation = check_isolation(interfaces)
    if not isolation["isolated"]:
        return {
            "code": "NOT_ISOLATED",
            "report": None,
            "status": "refused",
            "text": "This machine has a network interface other than the loopback, so the job did not start.",
        }
    try:
        report = dict(runner(text))
    except EgressViolation:
        return {"code": "EGRESS_REFUSED", "report": None, "status": "refused", "text": REFUSAL_TEXT}
    except Exception:  # any other failure of the runner: its message may quote the input, so it is dropped (VER20-20)
        return {"code": "RUNNER_FAILED", "report": None, "status": "refused", "text": _FAILED_TEXT}
    outcome = screen_report(report, forbidden=tuple(forbidden))
    if not outcome.ok:
        return {"code": "EGRESS_REFUSED", "problems": list(outcome.problems), "report": None, "status": "refused", "text": REFUSAL_TEXT}
    return {"code": None, "report": report, "status": "ok", "text": None}


def main(argv: Optional[Sequence[str]] = None) -> int:
    """`route`, `isolation` and `docker-argv`; prints JSON. It starts nothing."""
    parser = argparse.ArgumentParser(prog="genoarch-companion", description="routing and isolation checks for the local companion (research use only)")
    sub = parser.add_subparsers(dest="command", required=True)
    p_route = sub.add_parser("route")
    p_route.add_argument("--assay", required=True)
    p_route.add_argument("--over-budget", action="store_true")
    sub.add_parser("isolation")
    p_docker = sub.add_parser("docker-argv")
    p_docker.add_argument("--image", required=True)
    p_docker.add_argument("--input", required=True)
    p_docker.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    if args.command == "route":
        result: Any = route(args.assay, over_memory_budget=args.over_budget)
    elif args.command == "isolation":
        result = check_isolation()
    else:
        try:
            result = {"argv": docker_run_argv(args.image, args.input, args.output)}
        except IngestError as exc:
            result = {"code": exc.code, "text": exc.text}
    sys.stdout.write(dump(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["COMPANION_LABEL", "REFUSAL_TEXT", "check_isolation", "docker_run_argv", "main", "route", "run_job", "system_interfaces"]
