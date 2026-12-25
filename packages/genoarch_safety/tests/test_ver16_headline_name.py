"""VER16: the zero-flag headline names the subject; that name is third-party text and goes through safe_term like every other record term."""

from genoarch_safety import rules


def test_a_subject_name_with_a_dose_is_withheld_in_the_zero_flag_headline():
    text = rules.headline(0, {}, 3, 6, "take 50 mg daily")
    assert "50 mg" not in text and rules.WITHHELD_TERM in text


def test_a_subject_name_with_advice_wording_is_withheld_in_the_zero_flag_headline():
    text = rules.headline(0, {}, 3, 6, "we recommend this therapy")
    assert "recommend" not in text and rules.WITHHELD_TERM in text


def test_an_ordinary_subject_name_is_unchanged():
    assert "GENE_D" in rules.headline(0, {}, 3, 6, "GENE_D")
