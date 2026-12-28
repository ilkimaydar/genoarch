"""Disease link of an S05 hypothesis (IFC02 row IF02-031; theme TH04, recommended default; IFC04 amendment AM04).

S05 lets a hypothesis have no disease id (a genotype-led run, a none-of-the-above entry); the S17 contract names a string. The recommended default makes the id
optional in the report and prints a fixed phrase. The shipped S17 does not accept that yet, so the adapter asks the shipped models whether the consumer accepts
a missing id, never invents an id and never fills one in from a gene: a missing id passes only when the consumer says it can hold it, and otherwise raises
`HR-DISEASE-NONE`. The choice is `Picks.disease_none` (`carry_none` or `refuse`).
"""

from __future__ import annotations

from typing import Any, Optional, get_args

from genoarch_report.model import Hypothesis as ReportHypothesis
from genoarch_report.model import S05Hypothesis as ReportS05View

from .codes import HandoffRefusal
from .picks import DEFAULT_PICKS, Picks, default_assumed


def _allows_none(model: Any, name: str) -> bool:
    annotation = model.model_fields[name].annotation
    return annotation is type(None) or type(None) in get_args(annotation)


def s17_accepts_missing_disease() -> bool:
    """True only when both the S17 input view and the S17 report model of the installed `genoarch_report` accept `disease_id` None (today neither does)."""
    return _allows_none(ReportS05View, "disease_id") and _allows_none(ReportHypothesis, "disease_id")


@default_assumed("TH04")
def disease_fields(disease_id: Optional[str], picks: Picks = DEFAULT_PICKS, *, consumer_accepts_none: Optional[bool] = None) -> dict[str, Any]:
    """The disease part of a report hypothesis. DEFAULT_ASSUMED TH04.

    A string id passes unchanged. None becomes `{"disease_id": None, "disease_display": "no disease linked"}` when the consumer accepts it (probed from the
    shipped
    models unless the caller states it) and `picks.disease_none` is `carry_none`; in every other case it raises `HR-DISEASE-NONE`. An empty or non-string
    id is `HR-ID-FORM`.
    """
    if disease_id is not None:
        if not isinstance(disease_id, str) or not disease_id.strip():
            raise HandoffRefusal("HR-ID-FORM")
        return {"disease_id": disease_id}
    accepts = s17_accepts_missing_disease() if consumer_accepts_none is None else consumer_accepts_none
    if picks.disease_none != "carry_none" or not accepts:
        raise HandoffRefusal("HR-DISEASE-NONE")
    return {"disease_id": None, "disease_display": picks.no_disease_text}


__all__ = ["disease_fields", "s17_accepts_missing_disease"]
