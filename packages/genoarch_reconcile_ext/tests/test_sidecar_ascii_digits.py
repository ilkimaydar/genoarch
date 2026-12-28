"""VER29B-002: the term-id pattern of the annotation sidecar takes ASCII digits only (the same class as VER21-026 and test_crosswalk_ascii_digits.py).

`HP:` followed by seven Arabic-Indic digits used to pass the pattern, so a row with such a term id was kept; it is now dropped and counted as a bad term, and an
onset written that way is not kept either. SYNTHETIC rows only.
"""
from genoarch_reconcile_ext import sidecar

ARABIC_INDIC_SEVEN = "".join(chr(0x0660 + n) for n in range(1, 8))  # seven Arabic-Indic digits, one to seven
HEADER = "database_id\tdisease_name\tqualifier\thpo_id\treference\tevidence\tonset\tfrequency\tsex\tmodifier\taspect\tbiocuration"


def _built(hpo, onset=""):
    line = "\t".join(["OMIM:900001", "name", "", hpo, "R", "TAS", onset, "", "", "", "P", "b"])
    return sidecar.build_sidecar(sidecar.parse_hpoa(HEADER + "\n" + line + "\n"), annotation_release="SYNTH-1")


def test_a_term_id_takes_seven_ascii_digits_and_a_row_with_seven_arabic_indic_digits_is_dropped_as_a_bad_term():
    kept = _built("HP:0000001")
    assert (kept.counts["kept"], kept.counts["dropped_bad_term"]) == (1, 0)
    dropped = _built("HP:" + ARABIC_INDIC_SEVEN)
    assert (dropped.counts["kept"], dropped.counts["dropped_bad_term"]) == (0, 1)


def test_an_onset_with_arabic_indic_digits_is_not_kept_and_an_ascii_onset_is():
    assert _built("HP:0000001", onset="HP:0003577").diseases["OMIM:900001"][0].onset == "HP:0003577"
    assert _built("HP:0000001", onset="HP:" + ARABIC_INDIC_SEVEN).diseases["OMIM:900001"][0].onset is None
