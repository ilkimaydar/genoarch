"""Repository hygiene (udp-identifier-hygiene, udp-repo-release-hygiene): no email address, credential, token, proxy host or local path in any file of the
package, its fixtures and goldens, or this task's notes; every data file says what it is; the name lists are not made of common real names; and the
change touches only this package and this task's notes.

The email pattern is the one the IMP01 package uses. The regular expressions that the rules themselves contain (they hold an at sign) do not match it:
a test below says so.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from genoarch_privacy.data import DATA_DIR, load_dictionaries, load_heldout
from genoarch_privacy.rules import RULES

from ._helpers import AT, FIXTURES

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PACKAGE_ROOT.parent.parent
BASE_BRANCH = "impl-imp01-2026-12-23"
SKIP_DIRS = {"__pycache__", ".hypothesis", ".pytest_cache", ".ruff_cache", ".git", ".mypy_cache", "node_modules"}
TEXT_SUFFIXES = {".py", ".json", ".md", ".txt", ".toml", ".cfg", ".ini", ".yml", ".yaml", ".tsv", ".patch", ".html", ".js"}

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
SECRETS = [
    ("api key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("github token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("hugging face token", re.compile(r"\bhf_[A-Za-z0-9]{20,}")),
    ("aws key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}")),
    ("slack token", re.compile(r"\bxox[abprs]-[0-9A-Za-z-]{10,}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("bearer token", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{20,}")),
    ("password in a url", re.compile(r"https?://[^/\s:@]+:[^/\s@]+@")),
    (
        "credential assignment",
        re.compile(r"(?i)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token)\s*[:=]\s*[\"'](?=[^\"'\s]*[0-9])(?=[^\"'\s]*[A-Za-z])[^\"'\s]{16,}[\"']"),
    ),
    ("proxy setting", re.compile(r"(?i)\b(?:https?_proxy|all_proxy|no_proxy)\s*=")),
    # The marker words below are split in the source so that a plain text search of the repository for them does not find this file.
    ("agent proxy", re.compile(r"(?i)agent" r"-proxy|\.cc" r"r\b|ca-" r"bundle")),
    ("session id", re.compile(r"(?i)\bsession[_-]?id\s*[:=]\s*\S{8,}|\bsession_[0-9A-Za-z]{12,}")),
    ("local path", re.compile(r"(?:^|[\s\"'(=])(?:/ho" r"me/|/ro" r"ot/|/Us" r"ers/|/t" r"mp/|C:\\\\Us" r"ers)")),
]
COMMON_REAL_NAMES = {
    "john", "mary", "james", "patricia", "robert", "jennifer", "michael", "linda", "william", "elizabeth", "david", "barbara", "richard", "susan",
    "joseph", "jessica", "thomas", "sarah", "charles", "karen", "smith", "johnson", "williams", "brown", "jones", "garcia", "miller", "davis",
    "rodriguez", "martinez", "hernandez", "lopez", "wilson", "anderson", "taylor", "moore", "jackson", "martin", "lee", "thompson", "white", "harris",
}


def package_files():
    found = []
    for path in sorted(PACKAGE_ROOT.rglob("*")):
        if path.is_file() and not (set(path.relative_to(PACKAGE_ROOT).parts) & SKIP_DIRS) and path.suffix in TEXT_SUFFIXES:
            found.append(path)
    notes = REPO_ROOT / "docs" / "impl" / "IMP15"
    if notes.exists():
        found += [p for p in sorted(notes.rglob("*")) if p.is_file()]
    return found


FILES = package_files()


def label(path):
    return str(path.relative_to(REPO_ROOT)) if REPO_ROOT in path.parents else str(path)


def test_the_scan_covers_the_code_the_data_the_fixtures_the_goldens_and_the_schemas():
    names = {p.name for p in FILES}
    assert {"assess.py", "rules.py", "synthetic_names.json", "PrivacyReport.schema.json", "recall_report.json", "sf3_a_pass_reduced.json"} <= names
    assert len(FILES) > 60


@pytest.mark.parametrize("path", FILES, ids=label)
def test_no_file_holds_an_email_address(path):
    assert EMAIL.findall(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("path", FILES, ids=label)
def test_no_file_holds_a_credential_a_token_a_proxy_setting_a_session_id_or_a_local_path(path):
    if path.name == Path(__file__).name:
        pytest.skip("this file holds the patterns themselves, and an example of each; the email scan above does cover it")
    text = path.read_text(encoding="utf-8")
    for name, pattern in SECRETS:
        assert pattern.search(text) is None, f"{label(path)}: {name}: {pattern.search(text).group(0)[:40]!r}"


def test_the_patterns_of_the_rules_hold_an_at_sign_but_do_not_look_like_an_address():
    holders = [r.id for r in RULES if AT in r.pattern]
    assert holders, "the email rule contains an at sign in its pattern"
    for rule in RULES:
        assert EMAIL.search(rule.pattern) is None, rule


def test_the_checks_here_would_catch_what_they_are_for():
    assert EMAIL.search("write to a.b" + AT + "example.org now")
    assert SECRETS[0][1].search("sk-" + "a" * 24) and SECRETS[3][1].search("AKIA" + "A" * 16)
    assert dict(SECRETS)["proxy setting"].search("HTTPS" "_PROXY=http://x") and dict(SECRETS)["local path"].search("open /" "home/someone/file")
    assert dict(SECRETS)["password in a url"].search("https://user:pass" + AT + "host.example/")
    assert dict(SECRETS)["credential assignment"].search('api_key = "abcdefgh' + '1234567890"')  # joined at run time (SEC01-006)
    assert not dict(SECRETS)["credential assignment"].search('secret = "Quinn-Secret-Surname-"')


# --- data files say what they are -------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["synthetic_names.json", "synthetic_places.json", "synthetic_orgs.json", "synthetic_heldout.json"])
def test_the_name_place_and_organisation_lists_are_marked_synthetic(name):
    document = json.loads((DATA_DIR / name).read_text(encoding="utf-8"))
    assert document["marker"] == "SYNTHETIC_NOT_REAL_DATA"
    assert "SYNTHETIC" in document["note"] and "not" in document["note"].lower()


@pytest.mark.parametrize("name", ["family_words.json", "titles.json", "common_words.json", "eponym_suffixes.json", "abbreviations.json"])
def test_the_word_lists_say_that_they_were_written_by_hand(name):
    document = json.loads((DATA_DIR / name).read_text(encoding="utf-8"))
    assert document["marker"] == "WORDLIST_HAND_WRITTEN" and document["note"]


def test_the_corpus_fixture_says_that_it_is_synthetic():
    document = json.loads((DATA_DIR / "synthetic_corpus.json").read_text(encoding="utf-8"))
    assert document["marker"] == "SYNTHETIC_NOT_REAL_DATA" and document["note"].startswith("SYNTHETIC")
    assert document["corpus_id"].startswith("SYNTH-") and "SYNTHETIC" in document["source"]


def test_every_example_fixture_says_synthetic_in_its_note_or_its_ids():
    for path in sorted((FIXTURES / "examples").glob("*.json")):
        text = path.read_text(encoding="utf-8")
        assert "SYN" in text or "synth" in text.lower(), path.name


def test_no_name_list_is_made_of_common_real_names():
    known = load_dictionaries()
    held = load_heldout()
    everything = known.given_names | known.surnames | {x.lower() for key in ("given_names", "surnames") for x in held[key]}
    assert everything.isdisjoint(COMMON_REAL_NAMES), everything & COMMON_REAL_NAMES
    assert len(everything) >= 60


def test_there_is_no_list_of_real_people_or_real_places_in_the_package():
    forbidden = ("surname_frequency", "census", "ssa_names", "baby_names", "us_cities", "zipcodes", "geonames")
    for path in FILES:
        assert not any(word in path.name.lower() for word in forbidden), path.name


def test_the_largest_file_of_the_package_is_small():
    biggest = max((p for p in FILES if "golden" not in p.parts and "fixtures" not in p.parts), key=lambda p: p.stat().st_size)
    assert biggest.stat().st_size < 400_000, (label(biggest), biggest.stat().st_size)


def test_no_key_or_environment_file_is_present():
    for path in PACKAGE_ROOT.rglob("*"):
        if path.is_file() and not (set(path.relative_to(PACKAGE_ROOT).parts) & SKIP_DIRS):
            assert path.name != ".env" and path.suffix not in (".pem", ".key", ".p12", ".pfx", ".sqlite", ".db"), path.name


# --- the change touches only what it may touch -------------------------------------------------------------------------------------------------------


def changed_files():
    git = shutil.which("git")
    if git is None or not (REPO_ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    probe = subprocess.run([git, "rev-parse", "--verify", "--quiet", BASE_BRANCH], cwd=REPO_ROOT, capture_output=True, text=True, check=False)
    if probe.returncode != 0:
        pytest.skip(f"the base branch {BASE_BRANCH} is not in this checkout")
    out = subprocess.run([git, "diff", "--name-only", f"{BASE_BRANCH}...HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    return [line for line in out.stdout.splitlines() if line]


def test_the_change_touches_this_package_and_this_tasks_notes_only():
    paths = changed_files()
    if not paths:
        pytest.skip("no commits on top of the base branch (the change has been merged)")
    outside = [p for p in paths if not (p.startswith("packages/genoarch_privacy/") or p.startswith("docs/impl/IMP15/"))]
    assert outside == [], outside
