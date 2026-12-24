"""Structural checks of GitHub workflow files, Dependabot configuration and CODEOWNERS. Standard library plus PyYAML.

A problem is a short string; an empty list means the file passes. test_guard_workflows.py applies these checks to the drafts in
infra/drafts/ and to .github/, and proves with bad samples that each check can fail.
"""
from __future__ import annotations

import re
from typing import Any

PIN_MARKER = "# PIN_BY_SHA_OWNER_STEP"
SHA = re.compile(r"[0-9a-f]{40}")
USES_LINE = re.compile(r"^(?P<indent>\s*)(?:-\s+)?uses:\s*(?P<target>\S+)(?P<rest>.*)$")
RUN_EXPRESSION = re.compile(r"\$\{\{\s*(?:inputs\.|github\.event\.|github\.head_ref|github\.ref_name)")
SECRET_REFERENCE = re.compile(r"secrets\.([A-Za-z0-9_]+)")
PERMISSION_LEVELS = {"read", "write", "none"}


def triggers(doc: dict[str, Any]) -> dict[str, Any]:
    """The ``on:`` mapping. PyYAML reads the key ``on`` as the boolean True, so both spellings are tried."""
    raw = doc.get("on", doc.get(True))
    if isinstance(raw, str):
        return {raw: None}
    if isinstance(raw, list):
        return {name: None for name in raw}
    return dict(raw or {})


def check_uses_lines(text: str) -> list[str]:
    """Every ``uses:`` is a local path, a docker reference by digest, or ``owner/repo[/path]@<40 hex>``; an unpinned one needs the marker."""
    problems = []
    lines = text.splitlines()
    for number, line in enumerate(lines, 1):
        match = USES_LINE.match(line)
        if not match or line.lstrip().startswith("#"):
            continue
        target, rest = match.group("target").strip("\"'"), match.group("rest")
        if target.startswith("./"):
            continue
        marked = PIN_MARKER in rest or (number > 1 and lines[number - 2].strip() == PIN_MARKER)
        if target.startswith("docker://"):
            if "@sha256:" not in target and not marked:
                problems.append(f"line {number}: docker action {target} is not pinned by digest and not marked")
            continue
        if "@" not in target:
            problems.append(f"line {number}: {target} has no ref")
            continue
        ref = target.rsplit("@", 1)[1]
        if SHA.fullmatch(ref):
            if not re.match(r"\s*#\s*\S", rest):
                problems.append(f"line {number}: {target} is pinned by SHA but has no version comment")
        elif not marked:
            problems.append(f"line {number}: {target} is neither pinned by a full commit SHA nor marked {PIN_MARKER}")
    return problems


def _permissions_problem(value: Any, where: str) -> str | None:
    if value is None:
        return f"{where} has no permissions"
    if value == {}:
        return None
    if not isinstance(value, dict) or not all(level in PERMISSION_LEVELS for level in value.values()):
        return f"{where} permissions must be a mapping of read, write or none (or an empty mapping)"
    return None


def check_workflow(doc: Any, text: str, *, strict: bool, allowed_secrets: frozenset[str] = frozenset()) -> list[str]:
    """Problems in a parsed workflow. strict adds the job-level rules that the drafts follow.

    allowed_secrets names the secrets (besides GITHUB_TOKEN) that this one file may reference. The caller grants it per file; a draft gets none.
    """
    if not isinstance(doc, dict):
        return ["not a mapping"]
    problems = check_uses_lines(text)
    on = triggers(doc)
    if not on:
        problems.append("no trigger")
    if "pull_request_target" in on:
        problems.append("uses pull_request_target")
    if "permissions" not in doc:
        problems.append("no top-level permissions")
    else:
        found = _permissions_problem(doc["permissions"], "workflow")
        if found:
            problems.append(found)
        elif strict and any(level == "write" for level in doc["permissions"].values()):
            problems.append("the top-level permissions grant write; grant it in the one job that needs it")
    if strict:
        for name in sorted(set(SECRET_REFERENCE.findall(text)) - {"GITHUB_TOKEN"} - set(allowed_secrets)):
            problems.append(f"references secrets.{name}; a draft may use only GITHUB_TOKEN")
    jobs = doc.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        return problems + ["no jobs"]
    for name, job in jobs.items():
        if not isinstance(job, dict):
            problems.append(f"job {name} is not a mapping")
            continue
        reusable = "uses" in job
        for step in job.get("steps", []) or []:
            run = step.get("run") if isinstance(step, dict) else None
            if isinstance(run, str) and RUN_EXPRESSION.search(run):
                problems.append(f"job {name}: a run script interpolates an expression that others can influence; pass it through env")
        if not strict:
            continue
        found = _permissions_problem(job.get("permissions"), f"job {name}")
        if found:
            problems.append(found)
        if reusable:
            if "runs-on" in job or "timeout-minutes" in job:
                problems.append(f"job {name} calls a reusable workflow, so runs-on and timeout-minutes belong to the called file")
        else:
            if not job.get("runs-on"):
                problems.append(f"job {name} has no runs-on")
            timeout = job.get("timeout-minutes")
            if not isinstance(timeout, int) or isinstance(timeout, bool) or not 1 <= timeout <= 60:
                problems.append(f"job {name} needs timeout-minutes between 1 and 60")
            if not job.get("steps"):
                problems.append(f"job {name} has no steps")
    if strict and "concurrency" not in doc:
        problems.append("no concurrency group")
    return problems


def check_dependabot(doc: Any) -> list[str]:
    if not isinstance(doc, dict) or doc.get("version") != 2:
        return ["dependabot.yml must start with version: 2"]
    updates = doc.get("updates")
    if not isinstance(updates, list) or not updates:
        return ["no updates entries"]
    problems = []
    for index, entry in enumerate(updates):
        where = f"updates[{index}]"
        if not isinstance(entry, dict) or not entry.get("package-ecosystem"):
            problems.append(f"{where} has no package-ecosystem")
            continue
        if not (entry.get("directory") or entry.get("directories")):
            problems.append(f"{where} has no directory")
        if not (isinstance(entry.get("schedule"), dict) and entry["schedule"].get("interval")):
            problems.append(f"{where} has no schedule.interval")
    return problems


def check_codeowners(text: str) -> list[str]:
    """Every rule is ``pattern @owner...``; owners are account or team handles, never e-mail addresses."""
    problems = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = line.split()
        if len(fields) < 2:
            problems.append(f"line {number}: a pattern with no owner")
            continue
        for owner in fields[1:]:
            if not re.fullmatch(r"@[A-Za-z0-9][A-Za-z0-9-]*(?:/[A-Za-z0-9._-]+)?", owner):
                problems.append(f"line {number}: {owner!r} is not an account or team handle")
    return problems


def codeowner_paths(text: str) -> list[str]:
    return [line.split()[0] for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
