"""Regression tests added by the independent review VER12 (2026-12-25). Everything here is SYNTHETIC."""
from __future__ import annotations

from genoarch_pedigree import run

from ._helpers import family_request, nuclear


def test_the_report_lists_at_most_the_top_three_next_best_tests() -> None:
    """S16 section 4.6 keeps the three best tests; four relatives are untyped here (M, C4, C5, C6), so the cut must give exactly three."""
    out = run(family_request(nuclear(6), {"F": "het", "C1": "het", "C2": "het", "C3": "ref"}))
    seg = out["segregation"]
    assert seg["status"] == "OK"
    tests = seg["next_best_tests"]
    assert len(tests) == 3
    assert {t["id"] for t in tests} <= {"M", "C4", "C5", "C6"}
    gains = [t["expected_log10_bf_gain"] for t in tests]
    assert gains == sorted(gains, reverse=True)


def test_an_id_that_fails_the_shape_rule_is_named_by_its_row_not_echoed() -> None:
    """E_ID_SHAPE exists because an id looked like a name, a date or an address; the report must not print that id back (S16 section 12, hygiene)."""
    import json

    from ._helpers import ped, person

    shaped = "someone" + chr(64) + "example" + ".org"  # built from pieces: no address is written in the source
    people = (person("F", sex="M", status="A"), person("M", sex="F", status="N"), person(shaped, "F", "M", "F", "A"), person("C2", "F", "M", "M", "N"))
    pedigree = ped(*people, proband=shaped)
    out = run(family_request(pedigree, {"F": "het", shaped: "het", "C2": "ref"}))
    assert out["verdict"] == "abstained"
    assert [a["code"] for a in out["abstentions"]] == ["PEDIGREE_INVALID"]
    assert shaped not in json.dumps(out)
    assert [c["ids"] for c in out["pedigree"]["checks"] if c["code"] == "E_ID_SHAPE"] == [["row 3"]]


def test_unknown_ids_that_fail_the_shape_rule_are_not_echoed_from_genotypes_or_ext() -> None:
    """A genotype or ext key that names nobody is reported as a warning; a key that looks like a name or an address is replaced, a plain id is still listed."""
    import json

    advice = "Take 200 mg daily and stop other treatment"
    shaped = "someone" + chr(64) + "example" + ".org"  # built from pieces: no address is written in the source
    request = family_request(nuclear(6), {"F": "het", "C1": "het", "C2": "het", "C3": "ref", advice: "het", "ZZ9": "het"})
    request["ext"] = {shaped: {"age_band": "adult"}}
    out = run(request)
    text = json.dumps(out)
    assert advice not in text and shaped not in text
    warned = {c["code"]: c["ids"] for c in out["pedigree"]["checks"]}
    assert "ZZ9" in warned["W_GENOTYPE_UNKNOWN_PERSON"] and len(warned["W_GENOTYPE_UNKNOWN_PERSON"]) == 2
    assert len(warned["W_EXT_UNKNOWN_ID"]) == 1
