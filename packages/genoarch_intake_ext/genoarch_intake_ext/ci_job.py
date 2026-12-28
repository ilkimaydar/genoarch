"""The Phenopacket validator job (S19 task 8): the plan a CI step follows, and the report it writes back.

phenopacket-tools is a Java tool under GPL-3.0 (S19 section 3), so the owner decision D-S19-5 puts it in CI only (DEFAULT_ASSUMED). This module never
imports, vendors or links it. It does two small things around the tool: `plan_job` lists the files to hand over with their SHA-256 digests, and `run_job`
turns the exit code of a runner that the CI step supplies into one verdict per file. The tool's command line and its exit-code convention were not
read (UNVERIFIED), so the runner is a function the caller writes; with no runner the job abstains. Nothing is downloaded and no process is started here.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from typing import Annotated, Callable, Literal, Optional

from pydantic import StringConstraints

from ._models import StrictModel
from .policy import DEFAULT_POLICY, AdapterAbstention, AdapterPolicy, abstain

JobName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._-]{1,80}\.json$")]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
_NAME = re.compile(r"^[A-Za-z0-9._-]{1,80}\.json$")


class JobFile(StrictModel):
    """One file the CI job would validate: a plain name and the digest of its bytes."""

    name: JobName
    sha256: Sha256


class JobPlan(StrictModel):
    """The files to validate, each with its digest, or an abstention when the validator is not used."""

    placement: Literal["CI_ONLY", "NOT_USED"]
    files: list[JobFile]
    abstention: Optional[AdapterAbstention] = None


class FileVerdict(StrictModel):
    """The outcome for one file: the exit code the runner gave and PASSED or FAILED."""

    name: JobName
    exit_code: int
    status: Literal["PASSED", "FAILED"]


class JobReport(StrictModel):
    """One verdict per planned file with the counts, or an abstention when no runner is wired."""

    verdicts: list[FileVerdict]
    counts: dict[str, int]
    abstention: Optional[AdapterAbstention] = None


def plan_job(files: Mapping[str, bytes], policy: AdapterPolicy = DEFAULT_POLICY) -> JobPlan:
    """The files to validate, sorted by name, each with its digest. A name with a path part or a wrong extension is refused with a ValueError."""
    if policy.validator_placement == "NOT_USED":
        return JobPlan(placement="NOT_USED", files=[], abstention=abstain("ADAPT_VALIDATOR_NOT_USED"))
    bad = [name for name in files if not _NAME.match(name)]
    if bad:
        raise ValueError(f"{len(bad)} file name(s) are not plain .json names")
    return JobPlan(placement="CI_ONLY", files=[JobFile(name=n, sha256=hashlib.sha256(files[n]).hexdigest()) for n in sorted(files)])


def run_job(plan: JobPlan, files: Mapping[str, bytes], runner: Optional[Callable[[str, bytes], int]] = None) -> JobReport:
    """One verdict per planned file: PASSED when the runner returns 0 (an assumption about the tool, UNVERIFIED), otherwise FAILED. A file whose bytes no
    longer match the plan's digest is a ValueError, because the verdict would then be about other bytes."""
    if plan.abstention is not None:
        return JobReport(verdicts=[], counts={}, abstention=plan.abstention)
    if runner is None:
        return JobReport(verdicts=[], counts={}, abstention=abstain("ADAPT_VALIDATOR_NOT_WIRED"))
    verdicts = []
    for item in plan.files:
        content = files.get(item.name)
        if content is None or hashlib.sha256(content).hexdigest() != item.sha256:
            raise ValueError("a planned file is missing or changed after it was planned")
        code = runner(item.name, content)
        verdicts.append(FileVerdict(name=item.name, exit_code=code, status="PASSED" if code == 0 else "FAILED"))
    counts: dict[str, int] = {}
    for verdict in verdicts:
        counts[verdict.status] = counts.get(verdict.status, 0) + 1
    return JobReport(verdicts=verdicts, counts=dict(sorted(counts.items())))
