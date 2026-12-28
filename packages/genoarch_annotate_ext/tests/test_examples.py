"""The worked examples: each input in examples/ runs to its golden output, byte for byte, in this process and through the command line under other hash
seeds."""

import json
import os
import subprocess
import sys

import genoarch_annotate_ext.demo as demo
import pytest

from ._helpers import EXAMPLES, NOTICE, PACKAGE_DIR

NAMES = ("lanes", "tiering", "gnomad")
SIBLINGS = ("genoarch_annotate", "genoarch_connectors", "genoarch_gov", "genoarch_interop", "genoarch_prov", "genoarch_schema")


def rendered(name):
    return json.dumps(getattr(demo, "run_%s_example" % name)(str(EXAMPLES / ("%s_input.synthetic.json" % name))), sort_keys=True, indent=2) + "\n"


@pytest.mark.parametrize("name", NAMES)
def test_the_example_runs_to_its_golden_output_byte_for_byte(name):
    assert rendered(name) == (EXAMPLES / ("%s.golden.json" % name)).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", NAMES)
def test_the_golden_output_says_it_is_synthetic_and_labels_every_decision_it_used(name):
    golden = json.loads((EXAMPLES / ("%s.golden.json" % name)).read_text(encoding="utf-8"))
    assert golden["synthetic"] is True and golden["synthetic_notice"] == NOTICE and "SYNTHETIC" in golden["label"]
    stamps = golden["default_assumed"] if "default_assumed" in golden else golden["chosen"]["default_assumed"]
    labels = {s["decision_id"]: s["label"] for s in stamps}
    assert labels and all(label in ("DEFAULT_ASSUMED", "OWNER_VALUE_NOT_THE_DEFAULT") for label in labels.values())
    if name == "lanes":  # the example switches the service on to show it work: that is not the default of SB2-D1, and it says so
        assert labels == {"SB2-D1": "OWNER_VALUE_NOT_THE_DEFAULT", "SB2-D3": "DEFAULT_ASSUMED"}
    else:
        assert set(labels.values()) == {"DEFAULT_ASSUMED"}


@pytest.mark.parametrize("seed", ["1", "2"])
def test_the_command_line_gives_the_same_bytes_under_another_hash_seed(seed):
    siblings = [str(PACKAGE_DIR.parent / n) for n in SIBLINGS]
    env = {"PYTHONHASHSEED": seed, "PYTHONPATH": os.pathsep.join([str(PACKAGE_DIR)] + siblings), "PATH": os.environ.get("PATH", "")}
    for name in ("lanes", "tiering"):
        result = subprocess.run(
            [sys.executable, "-m", "genoarch_annotate_ext", name, str(EXAMPLES / ("%s_input.synthetic.json" % name))],
            capture_output=True, text=True, env=env, cwd=str(PACKAGE_DIR), timeout=60,
        )
        assert result.returncode == 0, result.stderr[-300:]
        assert result.stdout == (EXAMPLES / ("%s.golden.json" % name)).read_text(encoding="utf-8")


def test_an_input_without_the_synthetic_notice_is_refused(tmp_path):
    data = json.loads((EXAMPLES / "gnomad_input.synthetic.json").read_text(encoding="utf-8"))
    data.pop("synthetic_notice")
    path = tmp_path / "x.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(demo.DemoError):
        demo.run_gnomad_example(str(path))


def test_the_command_line_names_its_commands_on_a_wrong_call(capsys):
    assert demo.main(["x"]) == 2 and "lanes" in capsys.readouterr().err


def test_what_the_lanes_example_shows():
    golden = json.loads((EXAMPLES / "lanes.golden.json").read_text(encoding="utf-8"))
    by_ref = {c["ref"]: c for c in golden["checks"]}
    assert by_ref["B17"]["lane"] == "S" and by_ref["B18"]["codes"][-1] == "HGVS_SERVICE_DISAGREES" and by_ref["B19"]["codes"][-1] == "HGVS_SERVICE_NO_ANSWER"
    assert golden["registry_keys_asked"] == ["91-100-T-C"] and golden["lane_counts"]["service_resolved"] == 1


def test_what_the_gnomad_example_shows():
    golden = json.loads((EXAMPLES / "gnomad.golden.json").read_text(encoding="utf-8"))
    assert golden["requests_sent"][0] == "introspection" and golden["seconds_waited"] == 30.0 and golden["spacing_seconds"] == 6.0
    assert golden["second_lookup_equal"] is True and golden["as_of_before_release"] is None and golden["cache"]["hits"] == 5
    assert "5-500000500-A-G" not in golden["records"]
