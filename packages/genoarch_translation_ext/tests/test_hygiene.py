"""Hygiene scan of the package files: no address, token, proxy or session identifier; every example input says it is synthetic; the planted values stay in the
inputs; nothing points at a machine path."""

import json
import math
import re
from collections import Counter
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent
TEXT_SUFFIXES = {".py", ".md", ".json", ".csv", ".tsv", ".vcf", ".txt", ".toml"}
FILES = [
    p
    for p in sorted(PACKAGE.rglob("*"))
    if p.is_file() and p.suffix in TEXT_SUFFIXES and not any(part.startswith(".") or part == "__pycache__" for part in p.relative_to(PACKAGE).parts)
]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
TOKEN = re.compile(
    r"\b(?:ghp|gho|ghs|ghu|github_pat|xox[abprs]|sk-ant|AKIA|ASIA|AIza)[A-Za-z0-9_-]{8,}|"
    r"\bsk-[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._-]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY"
)  # fmt: skip
PROXY = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d{2,5})?\b|\bproxy\b", re.I)
SESSION = re.compile(r"\bsession[_ -]?(?:id|token|key)\b\s*[:=]\s*\S{8,}", re.I)
MACHINE_PATH = re.compile(r"/home/\w+|/root/|[A-Za-z]:\\Users\\|/Users/\w+")
CANARIES = ("PLANTED", "PLANTED_PERSON")
INPUT_NAMES = {"claims.synthetic.json", "ctgov_records.synthetic.json", "extract_bad.synthetic.csv", "extract_good.synthetic.csv",
    "extract_schema.synthetic.json",
               "lint_corpus13.synthetic.json", "vcf_user.synthetic.vcf", "worked_example_input.synthetic.json"}  # fmt: skip


def text_of(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_the_scan_covers_the_library_the_tests_the_examples_the_golden_files_and_the_readme():
    names = {p.relative_to(PACKAGE).parts[0] for p in FILES}
    assert {"genoarch_translation_ext", "tests", "examples", "README.md", "pyproject.toml", "conftest.py"} <= names and len(FILES) > 40


def test_no_package_file_holds_an_email_address_token_proxy_address_or_session_value():
    for path in FILES:
        if path.name == "test_hygiene.py":
            continue  # this file holds the patterns themselves
        text = text_of(path)
        for name, pattern in (("email", EMAIL), ("token", TOKEN), ("proxy", PROXY), ("session", SESSION)):
            match = pattern.search(text)
            assert match is None, (str(path.relative_to(PACKAGE)), name, "found a match at offset %d" % match.start())  # the value itself is not echoed


def test_no_package_file_names_a_path_on_a_machine_except_the_planted_path_canary_in_the_vcf():
    for path in FILES:
        for match in MACHINE_PATH.finditer(text_of(path)):
            line = text_of(path)[: match.start()].count("\n") + 1
            assert path.name == "vcf_user.synthetic.vcf" and "PLANTED" in text_of(path).splitlines()[line - 1] or path.name == "test_hygiene.py", (
                path.name,
                line,
            )


def test_no_package_file_shows_a_path_in_a_temporary_folder():
    # SEC03-014b: the docstring of worked_example.py and the README showed the output folder of the example as a path under a temporary folder.
    hits = [str(p.relative_to(PACKAGE)) for p in FILES if p.name != "test_hygiene.py" and re.search(r"(?<![\w.])/tmp(?:/|\b)", text_of(p))]
    assert hits == []

def test_every_synthetic_input_says_so_in_its_first_lines():
    examples = PACKAGE / "examples"
    for name in INPUT_NAMES:
        head = "\n".join(text_of(examples / name).splitlines()[:6])
        assert "SYNTHETIC" in head, name
    assert json.loads(text_of(examples / "worked_example_input.synthetic.json"))["_header"] == "SYNTHETIC, not a real person"


def test_the_planted_values_live_in_the_inputs_only_never_in_a_golden_file_the_library_or_the_readme():
    for path in FILES:
        rel = path.relative_to(PACKAGE)
        in_inputs = rel.parts[0] == "examples"
        in_tests_code = rel.parts[0] == "tests" and rel.suffix == ".py"
        if in_inputs or in_tests_code:
            continue
        assert not any(c in text_of(path) for c in CANARIES), str(rel)


def test_the_two_example_files_that_are_not_synthetic_say_what_they_are():
    register = json.loads(text_of(PACKAGE / "examples" / "document_register.draft.json"))
    table = json.loads(text_of(PACKAGE / "examples" / "regulatory_pathways.dated.json"))
    assert register["_label"].startswith("DRAFT") and "SYNTHETIC" in register["_label"] and table["table_version"].startswith("reg-")


def entropy(text: str) -> float:
    counts = Counter(text)
    return -sum(n / len(text) * math.log2(n / len(text)) for n in counts.values())


SECRET_NAME = re.compile(r"(?:secret|token|passw|credential|api|auth|key|access|creds)", re.I)
VALUE_SHAPE = re.compile(r"[\w.=-]{10,150}")


def secret_like(node, where):
    """Paths of fields whose name holds key, secret, token, password, auth, api, access or credential and whose value is ten or more word characters with
    Shannon entropy above 3.5: the shape the repository's secret scan flags."""
    if isinstance(node, dict):
        for k, v in node.items():
            if SECRET_NAME.search(k) and isinstance(v, str) and VALUE_SHAPE.fullmatch(v) and entropy(v) > 3.5:
                yield where + "/" + k
            yield from secret_like(v, where + "/" + k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from secret_like(v, where + "/" + str(i))


def test_no_json_field_with_a_secret_like_name_holds_a_long_high_entropy_value():
    """Hash fields in this package are named `*_digest`, `*_hash`, `sha256` or `*_fingerprint` and carry a `sha256:` prefix; the one spec field name and the
    one flag name that tripped the scan were renamed (see the IMP42 report)."""
    for path in FILES:
        if path.suffix == ".json":
            assert list(secret_like(json.loads(text_of(path)), path.name)) == [], path.name


def test_the_value_scan_can_fail():
    """Negative control: the walker reports a secret-like name with a high-entropy value, and stays quiet for a prefixed digest or a plain name."""
    field, value = "ask" + "_" + "key", "el_natural" + "_history"  # built in pieces so that this file does not itself trip the scan
    assert list(secret_like({"rows": [{field: value}]}, "x")) == ["x/rows/0/" + field]
    assert list(secret_like({"item_key": "sha256:" + "ab12" * 16, "ask_id": "el_natural_history"}, "x")) == []
