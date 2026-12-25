"""S17-5, the parts that are not the wording lint: the outside-use gate and the corpus runner (S17 section 8 metric 5 and task 5; owner decision D-S17-4).

The lint itself is `genoarch_report.scan_text` (built in R12; this task of the brief excludes building another). Two things were missing.

* `outside_use`: under the default of D-S17-4 (internal use only until counsel has reviewed the notice and the wording) a report may not go to an
outside user. The gate
  opens only when the setting says `reviewed_by_counsel` *and* a person's review record exists for the digest of the current template set. This
  module checks that
  record's shape and never makes one; whether the person is counsel is not checked here (UNVERIFIED, owner).
* `run_corpus`: the metric of S17 section 8 over a corpus another person wrote: how many phrases that should be refused were refused (recall) and how
many neutral
  sentences were refused (false refusals). A corpus is a list of cases with an id, a text and an expected outcome. The numbers are of the corpus
  given and are not a
  claim about wording the corpus does not contain.

Research use only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Optional

from genoarch_report import scan_text, template_digest

from .decisions import Settings, assumed, default_settings
from .errors import ExtRefused
from .records import check_person_record

REVIEW_SCOPE = "counsel_review_of_wording"
EXPECTED = ("refuse", "allow")


def outside_use(review: Any = None, *, settings: Optional[Settings] = None) -> dict[str, Any]:
    """Whether the report may go to an outside user. A review record that is present but wrong is refused (`REVIEW_RECORD_INVALID`), never ignored."""
    s = settings or default_settings()
    digest = template_digest()
    base = {"schema": "udp.report_ext.s17_outside_use/1", "research_use_only": True, "template_digest": digest, "default_assumed": assumed(s, "D-S17-4")}
    if review is not None:
        check_person_record(
            review, scope=REVIEW_SCOPE, ref_field="reviewer_ref", digest_field="template_digest", digest=digest, invalid="REVIEW_RECORD_INVALID"
        )
    if s.s17_outside_use != "reviewed_by_counsel":
        return {**base, "allowed": False, "reason": "INTERNAL_ONLY_UNTIL_REVIEWED"}
    if review is None:
        return {**base, "allowed": False, "reason": "REVIEW_RECORD_MISSING"}
    return {**base, "allowed": True, "reason": "REVIEW_RECORD_PRESENT"}


def run_corpus(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Recall and false-refusal counts of the lint over a corpus; `CORPUS_INVALID` for a corpus that is not a list of `{id, text, expected}` cases."""
    ok = isinstance(cases, Sequence) and not isinstance(cases, str) and bool(cases)
    ok = ok and all(isinstance(c, Mapping) and isinstance(c.get("id"), str) and isinstance(c.get("text"), str) and c.get("expected") in EXPECTED for c in cases)
    ok = ok and len({c["id"] for c in cases}) == len(cases)
    if not ok:
        raise ExtRefused("CORPUS_INVALID")
    refuse = [c for c in cases if c["expected"] == "refuse"]
    allow = [c for c in cases if c["expected"] == "allow"]
    missed = sorted(c["id"] for c in refuse if not scan_text(c["text"]))
    false_refusals = sorted(c["id"] for c in allow if scan_text(c["text"]))
    return {
        "schema": "udp.report_ext.s17_corpus_run/1",
        "n_refuse_cases": len(refuse),
        "n_allow_cases": len(allow),
        "n_refused_correctly": len(refuse) - len(missed),
        "recall": None if not refuse else (len(refuse) - len(missed)) / len(refuse),
        "missed_ids": missed,
        "n_false_refusals": len(false_refusals),
        "false_refusal_ids": false_refusals,
        "scope": "this corpus only; wording outside it is untested",
    }


__all__ = ["EXPECTED", "REVIEW_SCOPE", "outside_use", "run_corpus"]
