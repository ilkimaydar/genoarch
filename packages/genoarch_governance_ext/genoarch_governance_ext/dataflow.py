"""The F1a data-flow summary, rendered from the schema and the gate's own tables (SF1 backlog task 14, the rendering half).

Rendering from the schema means a change to the record schema or to a deployment profile changes the text, so the summary cannot drift from the code. The
research-office read-through of the pack and the counsel review (D-SF1-8) are human steps and are NOT BUILT. The text is a template for a researcher to adapt:
not legal advice, not a board determination, a statement of the plan v1 design to be confirmed against a deployed build. Square brackets are left for people.
"""

from __future__ import annotations

from typing import Any, Mapping

import genoarch_gov as gov
from genoarch_schema import INVARIANTS

from .classes import all_store_classes
from .constants import RESEARCH_USE_NOTICE, SYNTHETIC_NOTICE
from .settings import DEFAULT_SETTINGS, GovernanceSettings

_EGRESS_MEANING = {
    "E0": "nothing leaves the device; the default for every case",
    "E1": "public region- or gene-level data are fetched and joined on the device; no case data are sent",
    "E2": "variant-level queries go to named public services; each call is listed in a ledger the researcher can see; no genotype-level data are sent",
    "E3": "case data go to a platform worker; for open-consent test data or institution-hosted deployments, and off in the public prototype",
}
_RETENTION_MEANING = {
    "R0": "nothing is stored on a server; a sealed bundle stays with the researcher",
    "R1": "stored at most 30 days, then deleted",
    "R2": "stored at most 365 days; for C1 only with a retention determination",
    "R3": "stored at most 1,095 days; public or synthetic cases only",
}
_RULE_IDS = ("INV-06", "INV-07", "INV-08a", "INV-08b", "INV-08c", "INV-08d", "INV-09a", "INV-09b", "INV-09c", "INV-10", "INV-16")


def _enum(schema: Mapping[str, Any], *path: str) -> list[str]:
    node: Any = schema
    for key in path:
        node = node[key]
    return list(node["enum"])


def render_data_flow_summary(
    schema: Mapping[str, Any], profile: gov.DeploymentProfile = gov.PUBLIC_PROFILE, settings: GovernanceSettings = DEFAULT_SETTINGS
) -> str:
    """The summary as Markdown. Same inputs, same bytes."""
    classes = _enum(schema, "properties", "data_class")
    egress = _enum(schema, "properties", "egress_ceiling")
    retention = _enum(schema, "properties", "retention", "properties", "class")
    lines = [
        "# Data flow summary (F1a, rendered from the record schema)",
        "",
        SYNTHETIC_NOTICE + ". " + RESEARCH_USE_NOTICE,
        "",
        "A template for a researcher to adapt and take to their own board. It is not a board determination and not a statement about any real deployment. "
        "Statements about the platform describe the plan v1 design and must be confirmed against the deployed build before anything is submitted. "
        "Square brackets are for people to fill in.",
        "",
        "## 1. Data classes of a case",
        "",
        "Classes in the record schema: " + ", ".join(classes) + ". If unsure, choose the higher class; the platform never lowers a class.",
        "",
        "| Class | Computed or stored on this deployment's servers? |",
        "| --- | --- |",
    ]
    for name in classes:
        lines.append("| %s | %s |" % (name, "yes" if name in profile.server_side_classes else "no, stays in the browser or a local app"))
    lines += ["", "## 2. What the egress levels mean", ""]
    lines += ["- %s: %s" % (level, _EGRESS_MEANING.get(level, "[describe]")) for level in egress]
    lines.append("- On this deployment (%s) level E3 is %s." % (profile.name, "on" if profile.e3_enabled else "off"))
    lines += ["", "## 3. What the retention classes mean", ""]
    lines += ["- %s: %s" % (level, _RETENTION_MEANING.get(level, "[describe]")) for level in retention]
    lines += ["", "Rules of the record schema that fix these caps:", "", "| Rule | Statement |", "| --- | --- |"]
    lines += ["| %s | %s |" % (rule, INVARIANTS[rule]) for rule in _RULE_IDS]
    lines += [
        "",
        "## 4. Where each kind of stored item ends up (platform store classes, DEFAULT_ASSUMED, owner decisions pending)",
        "",
        "| Store class | Name | Kept | Ends by |",
        "| --- | --- | --- | --- |",
    ]
    lines += ["| %s | %s | %s | %s |" % (r.store_class, r.name, r.r1_keep, r.ends_by) for r in all_store_classes(settings)]
    lines += [
        "",
        "## 5. Who can see case content",
        "",
        "| Party | Can see case content? | Basis for the answer |",
        "| --- | --- | --- |",
        "| Study team | [yes or no] | [protocol section] |",
        "| Platform operator | [confirm with the operator in writing] | [operator statement and date] |",
        "| Third-party services | [confirm per service] | [terms read on date] |",
        "",
        "## 6. Logging",
        "",
        "The plan v1 design is that the audit log holds identifiers, hashes and decision codes and no case content. [Confirm against the deployed build.]",
        "",
        "## 7. Deployment profile",
        "",
        "- name: %s" % profile.name,
        "- retention model (D-SF1-2, DEFAULT_ASSUMED): option %s" % profile.retention_model,
        "- operator use of submissions (D-SF1-3, DEFAULT_ASSUMED): %s" % profile.operator_submission_use,
        "",
    ]
    return "\n".join(lines)
