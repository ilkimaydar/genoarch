"""Licence gate and tool routes (S20 §3, §5 and §10; backlog S20-14). OWNER decisions D-S20-2, D-S20-3 and D-S20-5, built under their defaults.

`genoarch_svcnv.licence_gate` answers for data resources: a resource opens when it is a SYNTHETIC fixture or when the recorded decision equals the decision name
its policy row gives (the VER11-005 behaviour, already in the base branch). This module adds the other half of S20 §3: where each TOOL may run. A tool route is
`import_output` (the user ran the tool on their own machine and the platform reads the output file), `worker_e3` or `worker` (the platform would run
it on a worker),
`browser`, `ci_oracle` or `link_out`. The answer is a verdict, never an action: nothing here runs a tool, signs an agreement, accepts terms or records
a decision.

Defaults (`decisions.DEFAULT_SETTINGS`): AnnotSV import only (D-S20-2), SvAnna import only (D-S20-3), ExpansionHunter import only (D-S20-4), DECIPHER excluded
(D-S20-5). A worker route opens only when the setting is the non-default value AND the recorded decision names that decision id (and, for an E3 route, a consent
reference is supplied by the caller). The wording of a denial is the S20 §5 message with a reason in this module's own words.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_svcnv import licence_gate, make_abstention

from .decisions import DEFAULT_SETTINGS, DecisionSettings

ROUTES = ("import_output", "worker_e3", "worker", "browser", "ci_oracle", "link_out")


class LicenceDenied(Exception):
    """A resource or route is refused. `abstention` is the S20 `LICENCE_DENIED` abstention (spec §5 message, reason `licence_forbids`)."""

    def __init__(self, abstention: dict[str, Any]):
        super().__init__(abstention["message"])
        self.abstention = abstention


@dataclass(frozen=True)
class ToolRow:
    """One row of the S20 §3 tool table, in this package's own words."""

    tool_id: str
    licence_as_read: str
    always: tuple[str, ...]
    worker_route: Optional[str]
    decision_id: Optional[str]
    setting_field: Optional[str]
    opens_with: Optional[str]
    denial_reason: str


TOOLS: dict[str, ToolRow] = {
    row.tool_id: row
    for row in (
        ToolRow(
            "annotsv",
            "GPL-3.0 (S20 §3)",
            ("import_output",),
            "worker_e3",
            "D-S20-2",
            "annotsv_route",
            "worker_e3",
            "AnnotSV is copyleft and never runs in the browser; the platform reads its output file from the user's machine "
            "unless D-S20-2 allows a separate E3 worker process",
        ),
        ToolRow(
            "svanna",
            "JAX non-commercial licence file: no for-profit use, no derivatives; hg38 only (S20 §3)",
            ("import_output",),
            "worker",
            "D-S20-3",
            "svanna_route",
            "worker_non_commercial",
            "SvAnna carries a non-commercial licence; a worker run needs D-S20-3 to say that the platform is non-commercial",
        ),
        ToolRow(
            "classifycnv",
            "research use only; no modification or redistribution without permission (S20 §3)",
            ("ci_oracle",),
            None,
            None,
            None,
            None,
            "ClassifyCNV is research-only with no redistribution; it serves as a developer oracle on public or synthetic inputs "
            "and is never bundled or run for a user",
        ),
        ToolRow(
            "expansionhunter",
            "Apache-2.0 at tag v5.0.0; a no-redistribution licence on the main branch since 2022-12-08 (S20 §3)",
            ("import_output",),
            "worker",
            "D-S20-4",
            "expansionhunter_route",
            "worker_v5",
            "the main branch forbids redistribution and a v5.0.0 worker needs counsel (D-S20-4), so only output files are imported",
        ),
        ToolRow(
            "strling",
            "MIT (S20 §3)",
            ("import_output",),
            None,
            None,
            None,
            None,
            "STRling output is imported from the user's machine; the platform does not run it",
        ),
        ToolRow(
            "decipher",
            "bulk download needs a signed agreement (S20 §3, L02A-12)",
            ("link_out",),
            "worker",
            "D-S20-5",
            "decipher",
            "agreement_signed",
            "DECIPHER bulk data need an agreement that only a person can sign (D-S20-5); the platform keeps deep links only",
        ),
        ToolRow("stripy", "terms unverified (S20 §3)", ("link_out",), None, None, None, None, "STRipy is offered as a human link-out only"),
        ToolRow("trgt", "vendor licence; terms unverified (S20 §3)", (), None, None, None, None, "TRGT is not used by any step of this platform"),
        ToolRow("exomiser", "AGPL-3.0 (S20 §3, L02B-039)", (), None, None, None, None, "Exomiser is not used by any step of this platform"),
    )
}


@dataclass(frozen=True)
class RouteVerdict:
    """The verdict on one tool route. `executes` is always False: this package never runs a tool."""

    tool_id: str
    route: str
    allowed: bool
    reason: Optional[str]
    decision_id: Optional[str]
    abstention: Optional[dict[str, Any]]
    default_assumed: tuple[dict[str, Any], ...]
    executes: bool = False

    def to_dict(self) -> dict[str, Any]:
        """The verdict as plain JSON values."""
        return {
            "tool": self.tool_id,
            "route": self.route,
            "allowed": self.allowed,
            "reason": self.reason,
            "decision": self.decision_id,
            "executes": self.executes,
            "abstention": self.abstention,
            "default_assumed": list(self.default_assumed),
        }


def require_licence(resource_id: str, decisions: Optional[Mapping[str, str]] = None, settings: DecisionSettings = DEFAULT_SETTINGS) -> None:
    """Raise `LicenceDenied` unless `genoarch_svcnv.licence_gate` opens the resource. A SYNTHETIC fixture (id starting `synthetic`) always opens.

    Under OD-031 `block_until_read` a denial for a resource whose terms nobody read says that the task waits for the read, not that the class is D.
    """
    result = licence_gate(resource_id, decisions)
    if result.allowed:
        return
    reason = result.reason or "the resource is not cleared"
    if settings.unread_terms == "block_until_read" and "UNVERIFIED" in reason:
        reason = "its primary terms have not been read and every task that uses it waits for that read (OD-031)"
    raise LicenceDenied(make_abstention("LICENCE_DENIED", resource=resource_id, reason=reason))


def tool_route(
    tool_id: str,
    route: str,
    *,
    settings: DecisionSettings = DEFAULT_SETTINGS,
    decisions: Optional[Mapping[str, str]] = None,
    consent_ref: Optional[str] = None,
) -> RouteVerdict:
    """Whether `tool_id` may be used by `route` under `settings`. `decisions` maps a tool id to the decision name a person recorded for it.

    A route in the tool's `always` list is allowed. A worker route is allowed only when the setting holds the non-default value, the recorded
    decision for the tool
    equals the row's decision id, and (for `worker_e3`) a consent reference is given. Everything else is a denial with the S20 §5 `LICENCE_DENIED` abstention.
    """
    if tool_id not in TOOLS:
        raise ValueError("unknown tool id")
    if route not in ROUTES:
        raise ValueError("unknown route")
    row = TOOLS[tool_id]
    stamp_ids = (row.decision_id,) if row.decision_id else ()
    stamp = tuple(settings.stamp(*stamp_ids))
    if route in row.always:
        return RouteVerdict(tool_id, route, True, None, row.decision_id, None, stamp)
    opened = (
        row.worker_route is not None
        and route == row.worker_route
        and row.setting_field is not None
        and getattr(settings, row.setting_field) == row.opens_with
        and (decisions or {}).get(tool_id) == row.decision_id
        and (route != "worker_e3" or bool(consent_ref))
    )
    if opened:
        return RouteVerdict(tool_id, route, True, None, row.decision_id, None, stamp)
    abstention = make_abstention("LICENCE_DENIED", resource=tool_id, reason=row.denial_reason)
    return RouteVerdict(tool_id, route, False, row.denial_reason, row.decision_id, abstention, stamp)


def annotsv_e3_plan(
    *,
    settings: DecisionSettings = DEFAULT_SETTINGS,
    decisions: Optional[Mapping[str, str]] = None,
    consent_ref: Optional[str] = None,
) -> dict[str, Any]:
    """The AnnotSV E3 path as a plan, never an execution (S20 §3, D-S20-2). Under the default it is refused and points to the import route.

    When allowed, the plan says what the owner's worker job would have to do: a separate process, never in the browser, output TSV imported, E3
    consent referenced.
    """
    verdict = tool_route("annotsv", "worker_e3", settings=settings, decisions=decisions, consent_ref=consent_ref)
    if not verdict.allowed:
        return {
            "allowed": False,
            "route": "import_output",
            "abstention": verdict.abstention,
            "default_assumed": list(verdict.default_assumed),
            "executes": False,
        }
    return {
        "allowed": True,
        "route": "worker_e3",
        "process": "separate",
        "browser": False,
        "consent_ref": consent_ref,
        "output": "annotsv_tsv is imported; no file is kept beyond the request",
        "abstention": None,
        "default_assumed": list(verdict.default_assumed),
        "executes": False,
    }


def all_denial_messages() -> dict[str, str]:
    """The S20 §5 `LICENCE_DENIED` message of every tool for the route a default run would ask for first (for tests and docs)."""
    out = {}
    for tool_id, row in TOOLS.items():
        out[tool_id] = make_abstention("LICENCE_DENIED", resource=tool_id, reason=row.denial_reason)["message"]
    return out


TEXTS = {tool_id: row.denial_reason for tool_id, row in TOOLS.items()}
