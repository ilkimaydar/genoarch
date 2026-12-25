"""The README worked example runs as written and prints what the README says it prints."""

import contextlib
import io
import re

from var_helpers import EXAMPLES, PACKAGE


def blocks(language):
    text = (PACKAGE / "README.md").read_text(encoding="utf-8")
    return re.findall(r"```" + language + r"\n(.*?)```", text, re.S)


def test_each_readme_example_prints_the_documented_result():
    codes, outputs = blocks("python"), blocks("text")
    assert len(codes) == len(outputs) == 2
    for code, expected in zip(codes, outputs):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            exec(compile(code.replace("packages/genoarch_variants/examples", str(EXAMPLES)), "README.md", "exec"), {"__name__": "__readme__"})
        assert out.getvalue().strip() == expected.strip()


def test_the_readme_names_every_example_and_golden_file_that_exists():
    text = (PACKAGE / "README.md").read_text(encoding="utf-8")
    for name in re.findall(r"`((?:synthetic_[a-z0-9_]+\.(?:vcf|tsv))|(?:tests/golden/[a-z_]+\.json)|(?:[a-z]+_report\.json))`", text):
        candidates = [EXAMPLES / name, PACKAGE / name, PACKAGE / "tests" / "golden" / name]
        assert any(c.exists() for c in candidates), name
