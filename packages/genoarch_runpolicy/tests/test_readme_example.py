"""The worked example: the printed report equals the golden file, runs offline as a script and carries only synthetic data."""
import json
import re
import subprocess
import sys
from pathlib import Path

from genoarch_runpolicy import check_text
from genoarch_runpolicy.worked_example import DEFAULT_INPUT, build_report, load_input, main

from .helpers import EXAMPLES, PACKAGE_DIR

GOLDEN = EXAMPLES / "golden" / "worked_example.out.txt"
SIBLINGS = ("genoarch_schema", "genoarch_dag", "genoarch_prov", "genoarch_resources", "genoarch_interop")


def test_the_input_file_carries_the_required_synthetic_header():
    assert DEFAULT_INPUT == EXAMPLES / "worked_example_input.synthetic.json"
    assert load_input()["label"] == "SYNTHETIC, not a real person"
    assert GOLDEN.read_text(encoding="utf-8").startswith("SYNTHETIC, not a real person\n")


def test_the_report_equals_the_golden_file_and_repeats_itself():
    report = build_report(load_input())
    assert report == GOLDEN.read_text(encoding="utf-8")
    assert build_report(load_input()) == report


def test_main_prints_the_report(capsys):
    assert main([]) == 0
    assert capsys.readouterr().out == GOLDEN.read_text(encoding="utf-8")


def test_the_module_runs_as_a_script_with_every_socket_call_refused():
    code = (
        "import sys, socket\n"
        f"sys.path[:0] = {[str(PACKAGE_DIR.parent / name) for name in SIBLINGS] + [str(PACKAGE_DIR)]!r}\n"
        "def refuse(*a, **k):\n    raise OSError('no network in this run')\n"
        "socket.socket.connect = refuse\nsocket.socket.connect_ex = refuse\nsocket.create_connection = refuse\nsocket.getaddrinfo = refuse\n"
        "import runpy\nrunpy.run_module('genoarch_runpolicy', run_name='__main__')\n"
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60, check=False)  # noqa: S603 - the test's own interpreter, fixed code
    assert done.returncode == 0, done.stderr[-400:]
    assert done.stdout == GOLDEN.read_text(encoding="utf-8")


def test_the_report_holds_no_address_link_path_or_clock_reading():
    text = GOLDEN.read_text(encoding="utf-8")
    assert "@" not in text and "http" not in text.lower() and "/tmp" not in text and "/home" not in text
    assert not re.search(r"\b20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+", text)


def test_the_refusal_and_review_texts_in_the_report_are_the_fixed_texts_and_pass_the_guard():
    lines = GOLDEN.read_text(encoding="utf-8").splitlines()
    fixed = [line.strip() for line in lines if line.startswith("  ") and ("Nothing was run" in line or "withheld" in line or "paused for review" in line)]
    assert fixed and all(not check_text(line) for line in fixed)


def test_the_example_input_is_closed_over_invented_values():
    data = load_input()
    flat = json.dumps(data)
    assert "SYNTHETIC" in flat and "@" not in flat and "http" not in flat.lower()
    for name in ("run_policies.synthetic.json", "guard_corpus.synthetic.json", "f6d_local_profile.synthetic.json", "worked_example_input.synthetic.json"):
        raw = (EXAMPLES / name).read_text(encoding="utf-8")
        assert "SYNTHETIC" in raw[:400].upper() or "SYNTHETIC" in raw.upper()


def test_every_example_and_data_file_is_valid_json_with_a_trailing_newline():
    for path in sorted(Path(EXAMPLES).glob("*.json")) + sorted((PACKAGE_DIR / "tests" / "data").glob("*.json")):
        text = path.read_text(encoding="utf-8")
        json.loads(text)
        assert text.endswith("\n"), path.name
