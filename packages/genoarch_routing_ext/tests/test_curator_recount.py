"""VER22-005: the worksheet recounts the rows against the dossier counts and says so when they differ (the integrity check can fail)."""

from __future__ import annotations

import copy

from genoarch_routing_ext import curator as C

from .test_curator import dossier


def test_a_dossier_whose_counts_differ_from_its_items_is_reported_as_not_matching():
    out = dossier()
    base = C.build_worksheet(out)["worksheet"]["counts_check"]
    assert base["matches_dossier"] is True and base["recount"]["case_level"] == 1 and base["recount"]["context"] == 1

    more = copy.deepcopy(out)
    more["dossier"]["counts"]["case_level"] += 1
    check = C.build_worksheet(more)["worksheet"]["counts_check"]
    assert check["matches_dossier"] is False and check["recount"] == base["recount"]

    fewer = copy.deepcopy(out)
    fewer["dossier"]["items"] = [item for item in fewer["dossier"]["items"] if item["category"] != "context"]
    check = C.build_worksheet(fewer)["worksheet"]["counts_check"]
    assert check["matches_dossier"] is False and check["recount"]["context"] == 0 and check["recount"]["case_level"] == 1
