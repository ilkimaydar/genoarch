"""The two source entries that this package adds to the table of `genoarch_safety.sources.SOURCES` (it does not change that table).

* `FDA_LABEL_RAW`: the second read of the label source, by raw text search, for a label that lacks the harmonised block (S14 3 and S14 7: "use
  `raw_search`"). It is the label spec with its own key, so its request, and therefore its fixture, differs from the first read.
* `DAILYMED`: the label-history source of S14 3 (`.../spls/{SETID}/history.json`), class D and optional. The response shape is UNVERIFIED.

No host here is called: the sources are read through an injected transport, and the tests replay SYNTHETIC fixtures.
"""

from __future__ import annotations

from dataclasses import replace

from genoarch_safety.sources import SOURCES, SourceSpec

FDA_LABEL_RAW: SourceSpec = replace(
    SOURCES["fda_label"],
    key="fda_label_raw",
    coverage_name="openFDA drug label (raw text search)",
    unverified=(
        "the raw-search request parameters are this package's own: no live response was read",
        "about two in three labels lack the harmonised block (S14 3)",
    ),
)

DAILYMED: SourceSpec = SourceSpec(
    "dailymed",
    "DailyMed label history",
    "DailyMed",
    "compound",
    "D",
    "GET",
    "https://dailymed.nlm.nih.gov/dailymed/services/v2/spls",
    ("history",),
    ("set_id",),
    "row_date",
    None,  # no row of the licence register names DailyMed (checked in the seed register)
    plan_sections=("S14 3", "S14 6"),
    unverified=("the response shape of the history endpoint was not read (S14 3)", "the terms were not read: class D, request-scoped (S14 3)"),
)

EXT_SOURCES: dict[str, SourceSpec] = {spec.key: spec for spec in (FDA_LABEL_RAW, DAILYMED)}
