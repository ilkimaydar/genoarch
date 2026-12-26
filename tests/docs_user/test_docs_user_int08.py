"""INT08 additions to the tests of the user documents (DOC01 findings F01 to F17 that INT07's rewording or INT08's fixes settle).

tests/docs_user/test_docs_user.py (DOC01) is not changed. Each test below ties one sentence of a guide to the file or the code it speaks about, so a later
change of the page, the code or a register makes the guide fail instead of drifting (the guides named the reworded table by position, the exported field by its
old name, the registers by version 5, and said of several facts that nobody had checked). Tests that read the project's planning folder (dataset register v6,
state of record) skip where that folder is absent, as DOC01's do.
"""
from __future__ import annotations

import csv
import os
import re
import subprocess
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
USER = ROOT / "docs" / "user"
WEB = ROOT / "web"


def read(name: str) -> str:
    return (USER / name).read_text(encoding="utf-8")


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def planning(env_name: str, *relative: str) -> Path:
    if os.environ.get(env_name):
        return Path(os.environ[env_name])
    return ROOT.parents[2].joinpath(*relative) if len(ROOT.parents) > 2 else Path("missing")


REGISTER_V6 = planning("GENOARCH_DATASET_REGISTER", "plan", "datasets", "dataset_register_v6.tsv")
STATE_OF_RECORD = planning("GENOARCH_STATE_OF_RECORD", "plan", "state", "STATE_OF_RECORD.tsv")


# ------------------------------------------------------------------------------------------------ F01, F02, F03, F04, F05: the reworded table
def page_heading() -> str:
    return re.search(r'<h2 id="next-title">(.*?)</h2>', (WEB / "index.html").read_text(encoding="utf-8")).group(1).strip()


def test_f01_the_guide_names_the_ranking_table_by_the_heading_the_page_prints():
    heading = page_heading()
    assert heading == "Terms that would most change the ranking"
    rows = [ln for ln in read("HOW_TO_READ_A_RESULT.md").splitlines() if ln.startswith(f"| {heading} |")]
    assert len(rows) == 1, "the table row of the guide must start with the page's own heading, with nothing added to the name"
    assert "research hypothesis" in rows[0] and "not an examination order" in rows[0]
    assert "being reworded" not in " ".join(p.read_text(encoding="utf-8") for p in USER.glob("*.md"))


def test_f02_the_refusal_pointer_of_the_page_names_the_same_heading_and_no_guide_quotes_the_old_one():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    assert f"(see {page_heading()})" in page
    old = re.compile(r"phenotypes? to examine next|examin(?:e|ing) next|worth examining", re.I)
    assert [p.name for p in USER.glob("*.md") if old.search(p.read_text(encoding="utf-8"))] == []


def test_f03_f04_f05_the_old_scope_words_are_gone_from_the_readme_and_the_documents_the_findings_named():
    for rel in ("README.md", "docs/DATA_CARD.md", "docs/DESIGN.md", "web/index.html"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert not re.search(r"examin(?:e|ing) next|worth examining|extend (?:through|into) computational drug-discovery planning", text, re.I), rel
    readme = flat((ROOT / "README.md").read_text(encoding="utf-8"))
    assert "designs no compounds, discovers no drugs" in readme
    assert "being reworded" not in readme


# ------------------------------------------------------------------------------------------------ F06: the exported field
def test_f06_the_guide_names_fitted_values_and_the_one_release_of_the_old_key_and_the_code_does_the_same():
    guide = flat(read("HOW_TO_READ_A_RESULT.md"))
    assert "it is now named `fitted_values`" in guide
    assert "For one release the file also carries the old key, with the same value and marked deprecated" in guide
    assert "One is an exported field named `calibrated`" not in guide and "It used to be named `calibrated`" in guide
    engine = (WEB / "js" / "engine.js").read_text(encoding="utf-8")
    assert "fitted_values" in engine and "calibrated" in engine  # both keys are still written in this release
    assert "Deprecated key: `settings.calibrated`" in (ROOT / "docs" / "DATA_CARD.md").read_text(encoding="utf-8")


# ------------------------------------------------------------------------------------------------ F07: the abstain pair
def test_f07_the_guide_gives_the_pair_that_the_page_sentence_gives():
    guide = flat(read("HOW_TO_READ_A_RESULT.md"))
    assert "0.245 with the case's own paper in the index and 0.300 with it withheld" in guide
    app = (WEB / "js" / "app.js").read_text(encoding="utf-8")
    assert "const LPO_OPEN_WORLD = { abstain_rate: 0.300," in app and "of the same cases with the case’s own paper withheld" in app


# ------------------------------------------------------------------------------------------------ F08: UX03-05 was closed before this branch
def test_f08_the_page_tells_the_reader_at_the_point_of_use_that_a_displayed_percentage_runs_too_high_without_the_paper():
    first_use = (WEB / "js" / "firstuse.js").read_text(encoding="utf-8")
    assert "read a displayed percentage for such a patient as too high" in first_use
    guide = flat(read("HOW_TO_READ_A_RESULT.md"))
    assert "The lower strict value is not better calibration" in guide and "runs too high without it" in guide


# ------------------------------------------------------------------------------------------------ F09: the example marker
def test_f09_the_guide_names_the_marker_that_the_exports_carry():
    guide = flat(read("HOW_TO_READ_A_RESULT.md"))
    assert "`input.source`" in guide and "`# input_source:`" in guide and "not in the exported file" not in guide
    first_use = (WEB / "js" / "firstuse.js").read_text(encoding="utf-8")
    assert "function exampleSource()" in first_use and "# input_source:" in first_use


# ------------------------------------------------------------------------------------------------ F10: the build-information file
def test_f10_the_privacy_draft_says_the_repository_ships_the_placeholder_and_the_file_is_there():
    row = next(ln for ln in read("PRIVACY_DRAFT.md").splitlines() if ln.startswith("| Build-information file |"))
    assert "placeholder" in row and "unknown" in row and "answers 404" in row
    assert (WEB / "data" / "build-info.json").is_file()


# ------------------------------------------------------------------------------------------------ F11, F12, F13: the registers
def register_rows() -> list[dict]:
    if not REGISTER_V6.is_file():
        pytest.skip("the dataset register of the planning folder is not here (set GENOARCH_DATASET_REGISTER)")
    with REGISTER_V6.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def test_f11_the_data_page_quotes_register_version_six_with_its_own_counts():
    rows = register_rows()
    status, cost = Counter(r["status"] for r in rows), Counter(r["cost"] for r in rows)
    assert not [k for k in cost if "PAID" in k.upper() and "FREE" not in k.upper()], "the page says no row is recorded as paid"
    page = flat(read("DATA_AND_LICENCES_FOR_USERS.md"))
    want = (f"dataset register, version 6, holds {len(rows)} rows: {status['VERIFIED_OPEN']} verified open, {status['CANDIDATE']} candidates, "
            f"{status['RESTRICTED_OWNER_ACTION']} restricted and waiting for the owner, {status['REJECTED']} rejected and {status['SUPERSEDED']} superseded. "
            f"For cost it records {cost['FREE']} rows as free, {cost['FREE_ACADEMIC']} as free for academic users, "
            f"{cost['FREE_REGISTRATION']} as free with registration, "
            f"and {cost['UNKNOWN']} as unknown. It records no row as paid.")
    assert want in page
    assert "version 5" not in page


def test_f11_f12_the_rows_the_page_names_say_in_the_register_what_the_page_says():
    by_id = {r["merged_id"]: r for r in register_rows()}
    page = flat(read("DATA_AND_LICENCES_FOR_USERS.md"))
    ps = by_id["DSM-0001"]  # Phenopacket Store
    assert (ps["status"], ps["licence"]) == ("VERIFIED_OPEN", "BSD-3-Clause")
    assert "No separate licence is stated for the underlying case data" in ps["evidence_note"]
    assert "row DSM-0001, checked 2026-12-23" in page and ps["verified_on"] == "2026-12-23"
    assert "lists it as verified open under BSD-3-Clause and says no separate licence is stated for the case data" in page
    hpoa = by_id["DSM-0033"]  # HPO disease annotations
    assert (hpoa["licence_class"], hpoa["status"]) == ("RESTRICTED_DUA", "RESTRICTED_OWNER_ACTION") and "RESTRICTED_DUA in row DSM-0033" in page
    omim = by_id["DSM-0040"]
    assert omim["status"] == "RESTRICTED_OWNER_ACTION" and omim["licence_class"] == "UNKNOWN" and "UNVERIFIED" in omim["licence"]


def test_f13_the_page_and_the_terms_draft_keep_the_notice_statement_and_the_owner_decision_side_by_side():
    page, terms = flat(read("DATA_AND_LICENCES_FOR_USERS.md")), flat(read("TERMS_DRAFT.md"))
    notice = flat((ROOT / "NOTICE").read_text(encoding="utf-8"))
    assert "OMIM" in notice and "Orphanet" in notice and "DECIPHER" in notice
    assert "The NOTICE file says the maintainers have not verified the terms for these three sources" in page
    assert "owner action open" in page and "owner" in terms.lower()  # nothing here decides the terms: that stays the owner's, with counsel


# ------------------------------------------------------------------------------------------------ F14: offline
def test_f14_the_faq_and_the_readme_say_what_the_offline_test_shows_and_no_more():
    faq, readme = flat(read("FAQ.md")), flat((ROOT / "README.md").read_text(encoding="utf-8"))
    test_file = ROOT / "tests" / "browser" / "test_offline_single_file.py"
    assert test_file.is_file() and "tests/browser/test_offline_single_file.py" in faq and "tests/browser/test_offline_single_file.py" in readme
    assert "Chrome 159" in faq and "every network request refused" in faq and "UNVERIFIED" in faq  # other browsers stay unverified
    assert "checked in Chrome 159 only" in readme
    assert "That build was not run for this guide" not in faq


# ------------------------------------------------------------------------------------------------ F15: storage
STORAGE_API = re.compile(r"\b(sessionStorage|localStorage|indexedDB|document\.cookie|navigator\.storage|caches\.(?:open|match))\b")
METHOD = re.compile(r"\b(?:st|storage)\.(getItem|setItem|removeItem|clear)\(")


def scripts_and_pages() -> list[Path]:
    return sorted(WEB.glob("js/*.js")) + sorted(WEB.glob("*.html"))


def test_f15_no_page_script_but_two_touches_browser_storage_and_none_sets_a_cookie():
    users = {}
    for path in scripts_and_pages():
        hits = {m.group(1) for m in STORAGE_API.finditer(path.read_text(encoding="utf-8"))}
        if hits:
            users[path.name] = hits
    assert users == {"intake.js": {"sessionStorage"}, "modelhub.js": {"localStorage"}}, users


def test_f15_intake_writes_session_storage_only_in_the_save_function_and_the_models_page_only_reads():
    intake = (WEB / "js" / "intake.js").read_text(encoding="utf-8")
    writes = [m.start() for m in re.finditer(r"\bst\.setItem\(", intake)]
    assert len(writes) == 1
    save = intake.index("function saveSession()")
    assert save < writes[0] < intake.index("function isPristine()")  # the one write sits inside saveSession, which the Save button runs
    assert len(re.findall(r"\bst\.removeItem\(", intake)) == 1 and intake.index("function forgetSession()") < intake.index("st.removeItem(")
    models = (WEB / "js" / "modelhub.js").read_text(encoding="utf-8")
    assert {m.group(1) for m in METHOD.finditer(models) if m.group(0).startswith("storage.")} == {"getItem"}
    assert "genoarch.sim.v1.state" in (WEB / "data" / "model_hub.json").read_text(encoding="utf-8")  # the key the simulation writes and the page reads


def test_f15_the_privacy_draft_row_says_what_the_scan_found():
    row = flat(next(ln for ln in read("PRIVACY_DRAFT.md").splitlines() if ln.startswith("| Browser storage elsewhere |")))
    assert "only when you press \"Save in this browser tab\"" in row and "Restore" in row and "Forget" in row
    assert "reads one local-storage key" in row and "writes or removes nothing" in row and "No page script sets a cookie" in row
    assert "UNVERIFIED" not in row


# ------------------------------------------------------------------------------------------------ F17: which version
def _git(*args: str):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


NUMBER_WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen".split())}


def _history_gap() -> str | None:
    """Why this checkout cannot say anything about the named commits (no git work tree, or a shallow clone); None when the history is whole."""
    inside = _git("rev-parse", "--is-inside-work-tree")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return "this folder is not a git work tree, so the named commits cannot be looked up"
    if _git("rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        return "this checkout is a shallow clone, so it cannot hold the named commits"
    return None


def test_f17_the_guide_names_the_branch_and_a_commit_that_is_in_this_history():
    """DOC02 (2026-12-25) moved the pin from the r8 branch to the r13 branch; INT11 moved it to the r14 branch; INT13 moved it to the r15 branch; INT14 moved it
    to the r16 branch; INT15 moved it to the r17 branch and kept the merge commit that the guide was written against. FIX10A (VER32A-001, VER32D-005)
    reworded the sentence: it no longer calls the named commit the tip (a tip moves with every later commit). FIX12A (INT15-T04, VER33A-008, VER33A-003)
    reworded it again: the named commit is the last merge of round 16, not the last merge of the branch (a later merge leaves the sentence true), and the
    sentence gives the count of merges between the base commit and the named commit, which the test reads from the sentence and compares with
    `git rev-list --merges --count`. The test checks that both commits are in this history (it fails when one is not; it skips only where git cannot
    hold them at all: no git work tree, or a shallow clone), that the named commit is a merge commit, that the packages folder holds the number of
    packages the guide states, and that the count of commits and the count of merges between the two commits hold."""
    text = flat(read("GETTING_STARTED.md"))
    m = re.search(r"on the branch `(integration-r17-2026-12-25)`\. The guide was written against the merge commit ([0-9a-f]{40}), "
                  r"the last merge of round 16; later rounds add merges and commits above it\. "
                  r"The branch holds (\d+) packages and is built on the commit ([0-9a-f]{40})\. "
                  r"From that base commit up to the merge commit there are (\d+) commits, (\w+) of them merges\.", text)
    assert m, text[:1100]
    assert "A guide cannot hold the hash of the commit that contains it" in text
    assert "this round" not in text.split("## What you need")[0], "the sentence must not call the named commit the last merge of this round"
    folders = [p for p in (ROOT / "packages").iterdir() if p.is_dir() and not p.name.startswith((".", "_"))]
    assert int(m.group(3)) == len(folders), (m.group(3), len(folders))
    merge_sha, base_sha, commits, merges_word = m.group(2), m.group(4), m.group(5), m.group(6)
    assert merges_word in NUMBER_WORDS, f"the guide gives the number of merges as {merges_word!r}, which is not a number word this test knows"
    gap = _history_gap()
    if gap:
        pytest.skip(gap)
    for sha in (merge_sha, base_sha):
        probe = _git("merge-base", "--is-ancestor", sha, "HEAD")
        assert probe.returncode == 0, (
            f"the commit {sha} named in the guide is not an ancestor of this checkout (git: rc {probe.returncode}, {probe.stderr.strip()[:120]})"
        )
    count = _git("rev-list", "--count", f"{base_sha}..{merge_sha}")
    assert count.returncode == 0 and count.stdout.strip() == commits, (count.stdout, commits)
    parents = _git("rev-list", "--parents", "-n", "1", merge_sha)
    assert len(parents.stdout.split()) == 3, f"the commit {merge_sha} named in the guide is not a merge commit (two parents)"
    merges = _git("rev-list", "--merges", "--count", f"{base_sha}..{merge_sha}")
    assert merges.returncode == 0 and merges.stdout.strip() == str(NUMBER_WORDS[merges_word]), (
        f"the guide says {merges_word} merges between its base commit and the named commit; git counts {merges.stdout.strip()}"
    )


def test_f17_the_sentence_about_the_older_public_page_matches_the_state_of_record_row():
    if not STATE_OF_RECORD.is_file():
        pytest.skip("the state of record of the planning folder is not here (set GENOARCH_STATE_OF_RECORD)")
    with STATE_OF_RECORD.open(encoding="utf-8", newline="") as fh:
        row = next(r for r in csv.DictReader(fh, delimiter="\t") if r["fact_id"] == "SOR-PUB-11")
    assert "still" in row["value"] and "calibrated" in row["value"] and "no pair" in row["value"]
    text = flat(read("GETTING_STARTED.md"))
    assert "the public Analyze page was older: it still used the old wording for its confidence and showed no strict figures" in text
