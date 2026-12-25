"""No credential-shaped string in the repository: not in web/, not in a tracked or new text file, not in the git history.

The scanner is tests/guards/secret_scan.py. Every positive control is built at run time from pieces, so no file holds a
credential-shaped literal (the scanner would flag the test itself). Findings are printed redacted: a failure never leaks the value.
Detection is by pattern and heuristic; it finds the formats it knows and long random strings, not every secret.
"""
from __future__ import annotations

import hashlib
import os
import random
import shutil
import string
import subprocess

import pytest
import secret_scan as scan
from guard_support import read_text_file, rel, repo_files

ALNUM = string.ascii_letters + string.digits
FAKE_ADDRESS = "guard" + "@" + "invalid.example"


def controls() -> dict[str, str]:
    rng = random.Random(20261223)

    def rand(n: int, alphabet: str = ALNUM) -> str:
        return "".join(rng.choices(alphabet, k=n))

    return {
        "github-token": "gh" + "p_" + rand(36),
        "github-fine-grained-token": "github" + "_pat_" + rand(60),
        "huggingface-token": "hf" + "_" + rand(34),
        "anthropic-key": "sk" + "-ant-" + rand(40),
        "openai-style-key": "sk" + "-" + rand(48),
        "aws-access-key-id": "AK" + "IA" + rand(16, string.ascii_uppercase + string.digits),
        "google-api-key": "AI" + "za" + rand(35, ALNUM + "-_"),
        "slack-token": "xo" + "xb-" + rand(24, string.digits + "-"),
        "stripe-live-key": "sk" + "_live_" + rand(24),
        "gitlab-token": "gl" + "pat-" + rand(24),
        "npm-token": "npm" + "_" + rand(36),
        "pypi-token": "pypi" + "-" + rand(70, ALNUM + "-_"),
        "private-key-block": "-----BEGIN " + "RSA PRIVATE KEY" + "-----",
        "json-web-token": ".".join(["eyJ" + rand(20), "eyJ" + rand(30), rand(30)]),
        "url-with-password": "postgres" + "://" + "admin" + ":" + rand(12) + "@" + "db.internal",
        "secret-assignment": 'api_key = "' + rand(24) + '"',
        "high-entropy-string": rand(64),
    }


def rules_of(line: str) -> set[str]:
    return {finding.rule for finding in scan.scan_line(line, "sample.txt", 1)}


def test_every_rule_has_a_control_and_detects_it():
    samples = controls()
    declared = {name for name, _ in scan.PREFIX_RULES} | {"url-with-password", "secret-assignment", "high-entropy-string"}
    assert set(samples) == declared
    for rule, sample in samples.items():
        assert rule in rules_of(sample), rule
        if rule != "secret-assignment":  # an assignment is itself a statement; the others are values that can sit in any context
            for line in (f"value = {sample}  # comment", f'"{sample}",', f"export X={sample}"):
                assert rule in rules_of(line), (rule, line[:12])


def test_benign_strings_are_not_flagged():
    benign = [
        hashlib.sha256(b"genoarch").hexdigest(),
        hashlib.sha1(b"genoarch").hexdigest(),
        "123e4567-e89b-12d3-a456-426614174000",
        "YOUR_TOKEN_HERE",
        'api_key = "YOUR_API_KEY_HERE_REPLACE_ME"',
        'token = os.environ["GENOARCH_TOKEN_VALUE_X1"]',
        'password: "${DATABASE_PASSWORD_VALUE}"',
        "hf" + "_" + "x" * 34,
        "postgres" + "://" + "user" + ":" + "password" + "@" + "localhost:5432/genoarch",  # joined at run time (SEC01-005)
        "https://example.org/a/b/c/d/e/f/g/h/i/j/k/l/m/n/o/p/q/r/s/t",
        "this_is_a_very_long_identifier_name_for_a_function_in_the_core_module",
        "thisIsAVeryLongCamelCaseIdentifierNameForAFunctionInTheCoreModule",
        "QUFB" * 20,
        "index_stats_20261118T231000Z/index.json.gz",
        "sha256-" + hashlib.sha256(b"x").hexdigest(),
    ]
    for line in benign:
        assert rules_of(line) == set(), line


def test_a_finding_never_shows_its_value():
    value = controls()["github-token"]
    finding = scan.scan_line("x = " + value, "a.py", 3)[0]
    for text in (str(finding), repr(finding), finding.redacted()):
        assert value not in text and value[4:] not in text
    assert finding.redacted().startswith(value[:4]) and str(len(value)) in finding.redacted()
    assert len(finding.fingerprint) == 16 and finding.fingerprint == hashlib.sha256(value.encode()).hexdigest()[:16]


@pytest.fixture(scope="module")
def tree_findings():
    return scan.scan_files(repo_files())


def test_no_credential_shaped_string_under_web(tree_findings):
    assert any(rel(path).startswith("web/") for path in repo_files()), "web/ has no files"
    assert [str(finding) for finding in tree_findings if finding.rel.startswith("web/")] == []  # no allowlist applies here


def test_no_credential_shaped_string_in_any_tracked_or_new_text_file(tree_findings):
    remaining, _ = scan.apply_allowlist(tree_findings, scan.load_allowlist())
    assert [str(finding) for finding in remaining] == [], "revoke the credential if it is real; if it is a placeholder, add a documented allowlist line"


def test_allowlist_lines_are_documented_and_none_is_dead(tree_findings):
    entries = scan.load_allowlist()  # raises ValueError on a malformed line
    assert all(entry.reason for entry in entries)
    _, stale = scan.apply_allowlist(tree_findings, entries)
    assert stale == [], "remove allowlist lines that match nothing"


def test_allowlist_hides_exactly_one_value_in_the_files_it_names(tmp_path):
    value = controls()["github-token"]
    other = controls()["npm-token"]
    findings = scan.scan_line(value, "docs/a.md", 1) + scan.scan_line(value, "docs/b.md", 1) + scan.scan_line(other, "docs/a.md", 2)
    entry = scan.Allowed("docs/a.md", findings[0].fingerprint, "documented placeholder")
    remaining, stale = scan.apply_allowlist(findings, [entry])
    assert [(f.rel, f.rule) for f in remaining] == [("docs/b.md", "github-token"), ("docs/a.md", "npm-token")] and stale == []
    _, stale = scan.apply_allowlist([], [entry])
    assert stale == [entry]
    in_web = scan.scan_line(value, "web/js/x.js", 1)
    assert scan.apply_allowlist(in_web, [scan.Allowed("web/js/x.js", in_web[0].fingerprint, "no")])[0] == in_web  # web/ is never allowed
    bad = tmp_path / "allow.txt"
    for line in ("web/js/x.js | 0123456789abcdef | reason", "docs/a.md | nothex | reason", "docs/a.md | 0123456789abcdef |", "**|0123456789abcdef|r"):
        bad.write_text(line + "\n", encoding="utf-8")
        with pytest.raises(ValueError):
            scan.load_allowlist(bad)
    bad.write_text("# comment\n\ndocs/*.md | 0123456789abcdef | a documented placeholder\n", encoding="utf-8")
    assert [e.pattern for e in scan.load_allowlist(bad)] == ["docs/*.md"]


def test_the_command_line_fails_on_a_secret_and_prints_it_redacted(tmp_path, capsys):
    value = controls()["github-token"]
    (tmp_path / "config.txt").write_text("token_file = " + value + "\n", encoding="utf-8")
    assert scan.main(["--tree", "--root", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "config.txt:1: github-token" in out and value not in out
    (tmp_path / "config.txt").write_text("nothing here\n", encoding="utf-8")
    assert scan.main(["--tree", "--root", str(tmp_path)]) == 0


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_history_scan_finds_a_secret_that_a_later_commit_deleted(tmp_path, capsys):
    value = controls()["huggingface-token"]
    env = {**os.environ, "GIT_AUTHOR_NAME": "guard", "GIT_COMMITTER_NAME": "guard", "GIT_AUTHOR_EMAIL": FAKE_ADDRESS,
           "GIT_COMMITTER_EMAIL": FAKE_ADDRESS, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True, env=env)

    git("init", "-q")
    (tmp_path / "notes.txt").write_text("first line\nkey: " + value + "\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-q", "-m", "one")
    (tmp_path / "notes.txt").write_text("first line\n", encoding="utf-8")
    git("commit", "-q", "-am", "two")
    assert scan.scan_files([tmp_path / "notes.txt"], tmp_path) == []  # the working tree is clean ...
    found = scan.scan_history(tmp_path)  # ... but the history is not
    assert [(f.rule, f.rel.split("@")[0], f.line) for f in found] == [("huggingface-token", "notes.txt", 2)]
    assert scan.main(["--history", "--root", str(tmp_path)]) == 1
    assert value not in capsys.readouterr().out


def test_binary_and_missing_files_are_skipped_not_scanned(tmp_path):
    (tmp_path / "data.bin").write_bytes(b"\0\1\2" + controls()["github-token"].encode())
    assert read_text_file(tmp_path / "data.bin") is None and read_text_file(tmp_path / "absent") is None
