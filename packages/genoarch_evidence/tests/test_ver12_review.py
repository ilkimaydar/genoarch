"""Regression tests added by the independent review VER12 (2026-12-25). Everything here is SYNTHETIC."""

from __future__ import annotations

import pytest
from genoarch_evidence import assess

from ._helpers import make_input, variant


@pytest.mark.parametrize(
    "consequence",
    ["inframe_insertion&splice_region_variant", "inframe_deletion&splice_region_variant", "protein_altering_variant&inframe_deletion"],
)
@pytest.mark.parametrize("repeat", [None, False, True])
def test_a_multi_term_inframe_consequence_is_assessed_and_does_not_crash(consequence, repeat):
    """VEP joins several terms with an ampersand; the router splits them, so the in-frame branch must accept the joined text in its message."""
    output = assess(make_input([variant(consequence=consequence, scores={}, in_repeat_region=repeat)]))
    assert "NO_PREDICTOR_IN_DOMAIN" in [a["code"] for a in output["abstentions"]]
    assert all("&" not in a["message"] for a in output["abstentions"])


def test_the_command_line_refuses_a_malformed_input_without_echoing_its_values(tmp_path, capsys):
    """A rejected input exits with code 2 and names the kind of error only; the value that was refused (here an address-shaped case id) is never printed."""
    import json

    from genoarch_evidence.__main__ import main

    from ._helpers import ADDRESS_LIKE

    bad = make_input([variant(scores={})], case_id=ADDRESS_LIKE)
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    assert main([str(path)]) == 2
    captured = capsys.readouterr()
    assert ADDRESS_LIKE not in captured.out + captured.err
    assert "refused: INPUT_INVALID" in captured.err
