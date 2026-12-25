"""Release and community files: one version everywhere, an honest change log, no way to publish the static build to Hugging Face,
placeholders instead of invented values, and no addresses, tokens or emoji in the files written for the scope and release work."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
TOKEN = re.compile(r"\b(?:hf_[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b")
# The proxy product name and the host family of the library proxy are assembled from fragments, so that this file does not spell them (a plain
# text scan of the public tree would otherwise find the detector itself). The tests below build their strings the same way.
_PROXY_WORD = "ez" + "pro" + "xy"
_PROXY_HOST_FAMILY = "idm" + r"\." + "oc" + "lc"
_PROXY_LABEL = r"\." + "pro" + r"xy\."
PROXY_URL = re.compile(r"https?://[^\s)\"']*(?:" + "|".join((_PROXY_WORD, _PROXY_HOST_FAMILY, _PROXY_LABEL)) + ")", re.I)
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]")
ORCID = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b")

# Files written or rewritten by the scope, roadmap and release work. They carry no address, token, proxy URL or emoji.
WRITTEN_FILES = [
    "README.md", "CHANGELOG.md", "SECURITY.md", "CONTRIBUTING.md", "CITATION.cff", "docs/RELEASING.md", "docs/ARCHITECTURE-HF.md",
    "docs/DEPLOY.md", "docs/ARCHITECTURE.md", "docs/DESIGN.md", "docs/ADOPTION.md",
    ".github/pull_request_template.md", ".github/ISSUE_TEMPLATE/bug_report.yml", ".github/ISSUE_TEMPLATE/data_or_literature_report.yml",
    ".github/ISSUE_TEMPLATE/config.yml", ".github/workflows/hf-space.yml",
    "web/roadmap.html", "web/js/roadmap.js", "web/data/roadmap.json", "web/sitemap.xml",
    "scripts/build_roadmap_md.py", "tests/core/test_roadmap.py", "tests/core/test_release_hygiene.py", "tests/js/roadmap_check.mjs",
    "tests/js/test_roadmap_js.py",
    "scripts/check_commit_message.py", "scripts/hooks/commit-msg", "tests/core/test_commit_message_check.py",
]
# Text files that may mention the public address or the brand domain, and the one document that lists them (docs/RELEASING.md).
SCAN_SUFFIXES = {".md", ".py", ".js", ".mjs", ".html", ".xml", ".toml", ".yml", ".yaml", ".cff", ".json", ".txt", ".sh", ".cfg", ""}
SKIP_DIRS = {".git", "dist", "data", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv", "venv"}
ADDRESSES = ("ilkimaydar.github.io", "genoarch.ai")


def text(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def first(pattern: str, rel: str, flags: int = re.M) -> str:
    m = re.search(pattern, text(rel), flags)
    assert m, f"{pattern!r} not found in {rel}"
    return m.group(1)


def test_version_is_the_same_everywhere():
    version = first(r'^version = "([^"]+)"', "pyproject.toml")
    assert re.fullmatch(r"\d+\.\d+\.\d+", version)
    found = {
        "core engine": first(r'^ENGINE_VERSION = "([^"]+)"', "core/genoarch_core/engine.py"),
        "web engine": first(r'const ENGINE_VERSION = "([^"]+)"', "web/js/engine.js"),
        "footer default": first(r'id="footer-versions">Genoarch engine ([^<]+)<', "web/index.html"),
        "docker-compose": first(r"image: genoarch:(\S+)", "docker-compose.yml"),
        "citation": first(r"^version: (\S+)", "CITATION.cff"),
        "model card": first(r"^# Model card: Genoarch engine (\S+)", "docs/MODEL_CARD.md"),
        "changelog": first(r"^## \[(\d+\.\d+\.\d+)\]", "CHANGELOG.md"),
    }
    assert {k: v for k, v in found.items() if v != version} == {}, (version, found)
    make_tags = set(re.findall(r"genoarch:(\d+\.\d+\.\d+)", text("Makefile")))
    assert make_tags == {version}


def test_changelog_follows_keep_a_changelog_and_does_not_claim_a_release_that_does_not_exist():
    log = text("CHANGELOG.md")
    assert log.startswith("# Changelog\n")
    assert "Keep a Changelog" in log and "Semantic Versioning" in log
    headings = re.findall(r"^## (.+)$", log, re.M)
    assert headings[0] == "[Unreleased]"
    assert re.fullmatch(r"\[\d+\.\d+\.\d+\] - (?:unreleased|\d{4}-\d{2}-\d{2})", headings[1]), headings[1]
    allowed = {"Added", "Changed", "Deprecated", "Removed", "Fixed", "Security", "Numbers that moved", "Known limitations"}
    assert set(re.findall(r"^### (.+)$", log, re.M)) <= allowed
    if headings[1].endswith("unreleased"):
        assert not re.search(r"^\[[^\]]+\]: https?://", log, re.M)  # no compare link to a tag that does not exist
    assert "research use only" in log.lower()
    section = log[log.index("## [0.1.0]"):]
    assert "### Known limitations" in section and "### Numbers that moved" in section
    for number in ("0.613", "0.232", "0.658", "0.305"):
        assert number in section, number


def test_releasing_guide_covers_the_release_path():
    guide = re.sub(r"\s+", " ", text("docs/RELEASING.md"))
    for needle in ("Semantic Versioning", "make check", "scripts/build_static.py", "git diff --exit-code -- web/data", "git tag -a", "GitHub Release",
                   ".github/workflows/pages.yml", "does not wait for CI", "approves every push", "Never move or delete a published tag",
                   "build_roadmap_md.py --check", "Numbers that moved", "custom domain", "No tag or GitHub Release exists yet"):
        assert needle in guide, needle


def test_security_policy_gives_a_placeholder_route_and_no_address():
    policy = text("SECURITY.md")
    flat = re.sub(r"\s+", " ", policy).lower()
    assert "PLACEHOLDER" in policy
    assert not EMAIL.search(policy)
    assert "research use only" in flat
    assert "do not open a public issue" in flat


def test_issue_forms_and_pull_request_template_repeat_the_research_use_reminder():
    for rel in (".github/ISSUE_TEMPLATE/bug_report.yml", ".github/ISSUE_TEMPLATE/data_or_literature_report.yml", ".github/pull_request_template.md"):
        flat = re.sub(r"\s+", " ", text(rel)).lower()
        assert "research use only" in flat, rel
        assert "not a medical device" in flat, rel
        assert "patient data" in flat, rel
    pr = text(".github/pull_request_template.md")
    assert "CONTRIBUTING.md" in pr and (ROOT / "CONTRIBUTING.md").is_file()  # the template no longer points at a missing file
    assert "make roadmap" in pr and "CHANGELOG.md" in pr
    config = text(".github/ISSUE_TEMPLATE/config.yml")
    assert "blank_issues_enabled: false" in config and "/security/policy" in config


def test_hf_workflow_cannot_publish_the_static_build():
    wf = text(".github/workflows/hf-space.yml")
    for forbidden in ("secrets.", "HF_TOKEN", "huggingface_hub", "upload_folder", "create_repo", "build_static", "dist/hf-space\"", "actions/checkout",
                      "pip install"):
        assert forbidden not in wf, forbidden
    body = "\n".join(line for line in wf.splitlines() if not line.lstrip().startswith("#"))
    assert re.search(r"^on:\n  workflow_dispatch:\n", body, re.M)
    assert not re.search(r"^\s+(push|pull_request|schedule|workflow_run|release):", body, re.M)
    assert "permissions: {}" in body
    assert "exit 1" in body  # a manual run fails loudly instead of looking like a deployment
    assert "docs/ARCHITECTURE-HF.md" in wf
    yaml = pytest.importorskip("yaml")
    parsed = yaml.safe_load(wf)
    triggers = parsed.get("on") or parsed.get(True)
    assert set(triggers) == {"workflow_dispatch"}
    assert parsed["permissions"] == {}
    for job in parsed["jobs"].values():
        assert all("uses" not in step for step in job["steps"])
    for name in ("ci.yml", "pages.yml"):
        assert "huggingface" not in text(f".github/workflows/{name}").lower(), name


def test_every_workflow_file_parses():
    yaml = pytest.importorskip("yaml")
    for path in sorted((ROOT / ".github").rglob("*.yml")):
        assert isinstance(yaml.safe_load(path.read_text(encoding="utf-8")), dict), path.name


def test_make_lint_and_ci_syntax_check_every_script_of_the_website():
    for rel in ("Makefile", ".github/workflows/ci.yml"):
        body = text(rel)
        for script in sorted((ROOT / "web" / "js").glob("*.js")):
            assert f"node --check web/js/{script.name}" in body, (rel, script.name)


def test_citation_file_uses_placeholders_not_invented_values():
    cff = text("CITATION.cff")
    for key in ("cff-version: 1.2.0", "message:", "title:", "authors:", "repository-code:", "license: MIT", "type: software"):
        assert key in cff, key
    assert "[AUTHORS: to be completed by the project owner]" in cff
    assert not ORCID.search(cff)  # no ORCID iD is written out
    live = [line for line in cff.splitlines() if not line.lstrip().startswith("#")]
    assert not any(line.startswith(("doi:", "date-released:")) for line in live)  # no invented DOI or release date
    assert not EMAIL.search(cff)
    yaml = pytest.importorskip("yaml")
    parsed = yaml.safe_load(cff)
    assert parsed["authors"] == [{"name": "[AUTHORS: to be completed by the project owner]"}]
    assert parsed["repository-code"] == "https://github.com/ilkimaydar/genoarch"
    assert str(parsed["version"]) == first(r'^version = "([^"]+)"', "pyproject.toml")


def test_public_addresses_appear_only_in_the_files_the_releasing_guide_lists():
    guide = text("docs/RELEASING.md")
    listed = set(re.findall(r"^\* `([^`]+)`", guide[guide.index("## Moving to a custom domain"):], re.M))
    holders = set()
    for path in sorted(ROOT.rglob("*")):
        parts = path.relative_to(ROOT).parts
        rel = "/".join(parts)
        if not path.is_file() or SKIP_DIRS & set(parts) or path.suffix not in SCAN_SUFFIXES:
            continue
        # The guide itself, the tests (they name the address to check it) and generated or logged records (which may quote the
        # addresses of cited work) are not scanned.
        if rel in ("docs/RELEASING.md", "docs/LITERATURE.md") or rel.startswith(("tests/", "web/data/", "docs/evaluation/")):
            continue
        try:
            body = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if any(address in body for address in ADDRESSES):
            holders.add(rel)
    assert holders == listed, (sorted(holders - listed), sorted(listed - holders))


@pytest.mark.parametrize("rel", WRITTEN_FILES)
def test_written_files_carry_no_address_token_proxy_url_or_emoji(rel):
    body = text(rel)
    assert not EMAIL.search(body), EMAIL.search(body)
    assert not TOKEN.search(body)
    assert not PROXY_URL.search(body)
    assert not EMOJI.search(body)


def test_proxy_detector_still_flags_proxied_addresses_and_only_those():
    word, host, label = "ez" + "pro" + "xy", "idm" + "." + "oc" + "lc" + ".org", "pro" + "xy"
    flagged = [
        "https://lib." + word + ".example.org/login?url=https://doi.org/10.1000/x",
        "http://" + word.upper() + ".example.org/",  # case does not matter
        "https://library." + host + "/login",
        "https://host." + label + ".example.org/path",
        'See "https://a.example.org/' + word + '/x" for the service',  # the search is not anchored to the start of the line
    ]
    for text in flagged:
        assert PROXY_URL.search(text), text
    not_flagged = [
        "https://doi.org/10.1016/S2589-7500(23)00225-X",
        "https://ilkimaydar.github.io/genoarch/",
        "a retrospective " + label + " for undiagnosed cases",
        "the " + word + " product is named here, with no address",  # unchanged: the detector looks for addresses, not for the bare word
        "https://example.org/" + label + "-headers",  # the generic label needs its dots
    ]
    for text in not_flagged:
        assert not PROXY_URL.search(text), text
    assert PROXY_URL.flags & re.I


def test_this_file_does_not_spell_the_proxy_strings_in_one_piece():
    source = Path(__file__).read_text(encoding="utf-8").lower()
    for needle in ("ez" + "pro" + "xy", "idm" + "." + "oc" + "lc", "idm" + "\\." + "oc" + "lc"):
        assert needle not in source, "a stop string is spelled in one piece"


# FIX05 item 3 (CLOSE17 N17-04): infra/drafts/ACTIVATION.md names this file as the check that no Pages or release workflow reads the secret HF_TOKEN.
# test_hf_workflow_cannot_publish_the_static_build reads only hf-space.yml for that name; the check below reads every workflow file in use or drafted.
WORKFLOW_FOLDERS = [ROOT / ".github" / "workflows", ROOT / "infra" / "drafts"]


def workflow_files_naming(name: str, folders: list[Path]) -> list[str]:
    return [f"{p.parent.name}/{p.name}" for folder in folders for p in sorted(folder.glob("*.yml")) if name in p.read_text(encoding="utf-8")]


def test_no_workflow_file_in_use_or_drafted_names_the_secret_hf_token():
    read = [p for folder in WORKFLOW_FOLDERS for p in folder.glob("*.yml")]
    assert len(read) >= 4, read  # not vacuous: the four workflows in use at least (the drafts leave infra/drafts when they are activated)
    assert {"pages.yml", "hf-space.yml"} <= {p.name for p in read}
    assert workflow_files_naming("HF_TOKEN", WORKFLOW_FOLDERS) == []


def test_the_secret_check_flags_a_planted_line_in_a_temporary_copy(tmp_path):
    copy = tmp_path / "workflows"
    copy.mkdir()
    for source in (ROOT / ".github" / "workflows").glob("*.yml"):
        (copy / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    assert workflow_files_naming("HF_TOKEN", [copy]) == []
    for victim in ("pages.yml", "ci.yml"):  # the Pages workflow and the one that runs on every push
        planted = copy / victim
        original = planted.read_text(encoding="utf-8")
        planted.write_text(original + "      HF_TOKEN: ${{ secrets.HF_TOKEN }}\n", encoding="utf-8")
        assert workflow_files_naming("HF_TOKEN", [copy]) == [f"workflows/{victim}"], victim
        planted.write_text(original, encoding="utf-8")
    assert workflow_files_naming("HF_TOKEN", [copy]) == []


def test_the_activation_guide_says_which_workflow_files_this_test_reads():
    guide_path = ROOT / "infra" / "drafts" / "ACTIVATION.md"
    if not guide_path.is_file():
        pytest.skip("ACTIVATION.md is not in infra/drafts/ (activated and removed)")
    guide = re.sub(r"\s+", " ", guide_path.read_text(encoding="utf-8"))
    sentence = guide.split("tests/core/test_release_hygiene.py", 1)[1].split(")", 1)[0]
    assert ".github/workflows/" in sentence and "infra/drafts/" in sentence, sentence
