"""The worked example: its output equals the golden file, line for line, and a second run gives the same bytes."""

import io
import runpy
from contextlib import redirect_stdout

from .helpers import EXAMPLES, SYNTHETIC


def run_example() -> str:
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        try:
            runpy.run_path(str(EXAMPLES / "worked_example.py"), run_name="__main__")
        except SystemExit as stop:  # the script ends with `raise SystemExit(main())`
            assert stop.code == 0
    return buffer.getvalue()


def test_the_example_output_equals_the_golden_file():
    text = run_example()
    golden = (EXAMPLES / "worked_example.golden.txt").read_text(encoding="utf-8")
    assert text == golden
    assert text.splitlines()[0] == SYNTHETIC


def test_the_example_is_deterministic():
    assert run_example() == run_example()


def test_the_example_prints_one_line_per_step_and_names_every_step():
    lines = run_example().splitlines()[1:]
    numbers = [int(line.split(" ", 1)[0]) for line in lines]
    assert numbers == sorted(numbers) and set(numbers) == set(range(1, 12))
