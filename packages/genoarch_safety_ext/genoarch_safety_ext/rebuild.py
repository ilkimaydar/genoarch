"""Rebuild an `S14Output` after a change to its flags, coverage or resources, so that every validator of the model runs again.

`genoarch_safety` models are frozen and refuse unknown fields, and a pydantic `model_copy` does not re-run validators. A change made here
therefore goes through the constructors: a flag is rebuilt from its dictionary, and the summary, the headline and the Step 15 hand-off are
recomputed with the engine's own functions, so a rebuilt output is exactly as consistent as one that the engine made.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence

from genoarch_safety import Coverage, Flag, S14Output, rules
from genoarch_safety.models import Handoff, HandoffS15, Resource, Summary


def flag_with(flag: Flag, **changes: Any) -> Flag:
    """A new flag made through the constructor (validators run), with `changes` applied."""
    return Flag(**{**flag.model_dump(), **changes})


def rebuild_output(
    output: S14Output,
    *,
    flags: Optional[Sequence[Flag]] = None,
    coverage: Optional[Sequence[Coverage]] = None,
    resources: Optional[Sequence[Resource]] = None,
) -> S14Output:
    """The output with the given parts replaced: flags re-ordered by (level, id), counts, headline and hand-off recomputed."""
    new_flags = sorted(output.flags if flags is None else flags, key=lambda f: rules.order_key(f.model_dump()))
    new_coverage = list(output.coverage if coverage is None else coverage)
    by_level: dict[str, int] = {}
    for flag in new_flags:
        by_level[flag.evidence_level] = by_level.get(flag.evidence_level, 0) + 1
    assessed = sum(1 for c in new_coverage if c.status == "ASSESSED")
    summary = Summary(
        n_flags=len(new_flags),
        by_level=by_level,  # type: ignore[arg-type]
        sources_assessed=assessed,
        sources_total=len(new_coverage),
        headline=rules.headline(len(new_flags), by_level, assessed, len(new_coverage), output.subject.name),
    )
    handoff = Handoff(s15=HandoffS15(flag_ids=[f.id for f in new_flags], coverage_gaps=[c.source for c in new_coverage if c.is_gap]))
    data: dict[str, Any] = {name: getattr(output, name) for name in S14Output.model_fields}
    data.update(flags=list(new_flags), coverage=new_coverage, summary=summary, handoff=handoff)
    if resources is not None:
        data["resources"] = list(resources)
    return S14Output(**data)
