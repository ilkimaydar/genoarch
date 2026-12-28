"""The README's worked-example output blocks are the golden files, verbatim, and its backlog table names every task id."""

import re

from .helpers import EXAMPLES, PACKAGE_DIR

README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def test_each_output_block_in_the_readme_equals_its_golden_text():
    for name in ("s11_case", "reports_11e", "split"):
        golden = (EXAMPLES / f"{name}.golden.txt").read_text(encoding="utf-8").rstrip("\n")
        assert f"```text\n{golden}\n```" in README, name


def test_the_commands_in_the_readme_name_files_that_exist():
    for match in re.finditer(r"python -m genoarch_compounds (?:s11|reports|split) (\S+)", README):
        assert (PACKAGE_DIR.parent.parent / match.group(1)).is_file(), match.group(1)


def test_the_backlog_tables_name_every_task_once():
    for number in range(1, 16):
        assert len(re.findall(rf"^\| B{number} \|", README, re.M)) == 1, number
    covered = set()
    for match in re.finditer(r"^\| SB10-(\d\d)(?: to SB10-(\d\d))? \|", README, re.M):
        low, high = int(match.group(1)), int(match.group(2) or match.group(1))
        covered.update(range(low, high + 1))
    assert covered == set(range(1, 21))


def test_the_readme_states_the_research_use_only_line_and_the_synthetic_rule_and_marks_the_shims():
    assert "Research use only" in README and "SYNTHETIC" in README and "Integration shims" in README and "UNVERIFIED" in README
    for status in ("BUILT", "PARTIAL", "NOT BUILT"):
        assert status in README
