"""Workflow drafts, workflows, Dependabot configuration, CODEOWNERS and pull request templates follow the repository's rules.

The drafts in infra/drafts/ are checked strictly: valid YAML, a read-only top-level token, a permissions block, a timeout and a runner on
every job, a concurrency group, and every ``uses:`` pinned by full commit SHA (with a version comment) or marked PIN_BY_SHA_OWNER_STEP.
Active files in .github/workflows/ get the same rules. The two files that predate the drafts (ci.yml and pages.yml) get only the light
rules (pinning, no pull_request_target, no risky interpolation) while a draft of the same name waits for activation. No test here runs
a workflow or reads the network.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import workflow_check as wc
from guard_support import ROOT

DRAFTS = ROOT / "infra" / "drafts"
WORKFLOWS = ROOT / ".github" / "workflows"
LEGACY = {"ci.yml", "pages.yml"}
LIGHT_ALWAYS = {"hf-space.yml"}  # manual and not part of the hardening (the scope work disables it); it gets the light rules only
# The one secret an active workflow may reference besides GITHUB_TOKEN: the owner's shield scan (public main, commit 738b4e9) passes
# SHIELD_DENYLIST to one reusable workflow that is pinned by commit. No draft may reference any secret.
SECRETS_ALLOWED = {WORKFLOWS / "shield.yml": frozenset({"SHIELD_DENYLIST"})}
DRAFT_FILES = sorted(DRAFTS.glob("*.yml"))
WORKFLOW_FILES = sorted(WORKFLOWS.glob("*.yml"))
ALL_FILES = DRAFT_FILES + WORKFLOW_FILES
PUBLIC_ADDRESSES = ("ilkimaydar" + ".github.io", "genoarch" + ".ai")


@pytest.fixture(scope="module")
def yaml():
    return pytest.importorskip("yaml")


def label(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def strict_for(path: Path) -> bool:
    if path.parent == DRAFTS:
        return True
    if path.name in LIGHT_ALWAYS:
        return False
    draft = DRAFTS / path.name
    return not (path.name in LEGACY and draft.is_file() and path.read_bytes() != draft.read_bytes())


def load(yaml, path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def draft(name: str) -> Path:
    path = DRAFTS / name
    if not path.is_file():
        pytest.skip(f"{name} is not in infra/drafts/ (activated and removed)")
    return path


@pytest.mark.parametrize("path", ALL_FILES, ids=label)
def test_every_action_is_pinned_by_commit_or_marked(path):
    assert wc.check_uses_lines(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("path", ALL_FILES, ids=label)
def test_workflow_structure(yaml, path):
    problems = wc.check_workflow(load(yaml, path), path.read_text(encoding="utf-8"), strict=strict_for(path),
                                 allowed_secrets=SECRETS_ALLOWED.get(path, frozenset()))
    assert problems == [], label(path)


def test_the_shield_workflow_passes_one_named_secret_to_one_pinned_reusable_workflow(yaml):
    """The allowance above is as narrow as the file: no write permission, one pinned reusable workflow, one secret, no ``inherit``."""
    path = WORKFLOWS / "shield.yml"
    if not path.is_file():
        pytest.skip("shield.yml is not in .github/workflows/")
    text = path.read_text(encoding="utf-8")
    doc = load(yaml, path)
    assert doc["permissions"] == {}
    assert len(doc["jobs"]) == 1
    (job,) = doc["jobs"].values()
    assert re.fullmatch(r"[\w.-]+/[\w.-]+/\.github/workflows/[\w.-]+\.yml@[0-9a-f]{40}", job["uses"]), job["uses"]
    assert job["permissions"] == {"contents": "read"}
    assert set(job["secrets"]) == {"SHIELD_DENYLIST"} and job["secrets"] != "inherit"
    assert set(wc.SECRET_REFERENCE.findall(text)) == {"SHIELD_DENYLIST"}
    # without the per-file allowance the strict check refuses the secret, with another name it refuses it even with the allowance,
    # and the allowance table names no draft
    assert wc.check_workflow(doc, text, strict=True) != []
    assert wc.check_workflow(doc, text.replace("SHIELD_DENYLIST", "OTHER_NAME"), strict=True, allowed_secrets=frozenset({"SHIELD_DENYLIST"})) != []
    assert wc.check_workflow(doc, text, strict=True, allowed_secrets=frozenset({"SHIELD_DENYLIST"})) == []
    assert all(p.parent == WORKFLOWS for p in SECRETS_ALLOWED)


def test_checker_flags_each_kind_of_bad_workflow(yaml):
    good = """
name: t
on: [push]
permissions:
  contents: read
concurrency:
  group: g
jobs:
  a:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4
      - run: echo ok
"""
    assert wc.check_workflow(yaml.safe_load(good), good, strict=True) == []
    cases = {
        "an unpinned action": (good.replace("11d5960a326750d5838078e36cf38b85af677262 # v4", "v4"), "neither pinned"),
        "a pin without a version comment": (good.replace(" # v4", ""), "no version comment"),
        "a job without a timeout": (good.replace("    timeout-minutes: 5\n", ""), "timeout-minutes"),
        "a job without permissions": (good.replace("    permissions:\n      contents: read\n    steps", "    steps"), "has no permissions"),
        "a job without a runner": (good.replace("    runs-on: ubuntu-latest\n", ""), "no runs-on"),
        "pull_request_target": (good.replace("on: [push]", "on: [pull_request_target]"), "pull_request_target"),
        "no concurrency": (good.replace("concurrency:\n  group: g\n", ""), "concurrency"),
        "a write token at the top": (good.replace("permissions:\n  contents: read\nconcurrency", "permissions:\n  contents: write\nconcurrency"), "top-level"),
        "an input interpolated into a script": (good.replace("echo ok", "echo ${{ inputs.tag }}"), "interpolates"),
        "a secret other than the job token": (good.replace("echo ok", "echo ok\n        env:\n          X: ${{ secrets.DEPLOY_KEY }}"), "secrets.DEPLOY_KEY"),
    }
    for what, (text, expected) in cases.items():
        problems = wc.check_workflow(yaml.safe_load(text), text, strict=True)
        assert any(expected in problem for problem in problems), (what, problems)
    marked = good.replace("actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4", "actions/checkout@v4 " + wc.PIN_MARKER)
    assert wc.check_workflow(yaml.safe_load(marked), marked, strict=True) == []
    on_previous_line = good.replace("      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4",
                                    f"      {wc.PIN_MARKER}\n      - uses: actions/checkout@v4")
    assert wc.check_uses_lines(on_previous_line) == []
    assert wc.check_uses_lines("jobs:\n  a:\n    uses: ./.github/workflows/ci.yml\n") == []
    assert wc.triggers({True: {"push": None}}) == {"push": None}  # PyYAML reads the key "on" as True


@pytest.mark.parametrize("path", ALL_FILES, ids=label)
def test_run_blocks_are_valid_shell_and_their_embedded_python_compiles(yaml, path, tmp_path):
    """Drafts are never executed by the test suite, so a typo in a script would first show on the owner's first run. bash -n finds syntax errors."""
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash is not installed")
    for job_name, job in (load(yaml, path).get("jobs") or {}).items():
        for index, step in enumerate(job.get("steps") or []):
            run = step.get("run") if isinstance(step, dict) else None
            if not isinstance(run, str):
                continue
            script = tmp_path / f"{job_name}_{index}.sh"
            script.write_text(run + "\n", encoding="utf-8")
            check = subprocess.run([bash, "-n", str(script)], capture_output=True, text=True)
            assert check.returncode == 0, f"{label(path)} job {job_name} step {index}: {check.stderr.strip()[:300]}"
            for code in re.findall(r"<<'PY'\n(.*?)\nPY\b", run, re.S):
                compile(code, f"{job_name}_{index}.py", "exec")


def test_the_run_block_check_finds_a_shell_syntax_error(yaml, tmp_path):
    bad = tmp_path / "bad.sh"
    bad.write_text('if [ -f x ]; then\n  echo "unclosed\n', encoding="utf-8")
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash is not installed")
    assert subprocess.run([bash, "-n", str(bad)], capture_output=True).returncode != 0
    with pytest.raises(SyntaxError):
        compile("def f(:\n", "x.py", "exec")


def test_drafts_use_the_commits_the_active_workflows_already_pin():
    pinned: dict[str, set[str]] = {}
    for path in WORKFLOW_FILES:
        for action, sha in re.findall(r"uses:\s*([\w./-]+)@([0-9a-f]{40})", path.read_text(encoding="utf-8")):
            pinned.setdefault(action, set()).add(sha)
    for path in DRAFT_FILES:
        for action, sha in re.findall(r"uses:\s*([\w./-]+)@([0-9a-f]{40})", path.read_text(encoding="utf-8")):
            if action in pinned:
                assert sha in pinned[action], f"{label(path)}: {action} differs from the commit pinned in .github/workflows (a bump? update the draft)"


def test_drafts_pin_each_action_to_one_commit():
    seen: dict[str, set[str]] = {}
    for path in DRAFT_FILES:
        for action, sha in re.findall(r"uses:\s*([\w./-]+)@([0-9a-f]{40})", path.read_text(encoding="utf-8")):
            seen.setdefault(action.split("/")[0] + "/" + action.split("/")[1], set()).add(sha)
    assert {action: shas for action, shas in seen.items() if len(shas) > 1} == {}


def test_ci_draft_installs_from_the_hashed_lock_and_runs_every_gate(yaml):
    path = draft("ci.yml")
    text = path.read_text(encoding="utf-8")
    doc = load(yaml, path)
    on = wc.triggers(doc)
    assert {"pull_request", "workflow_call"} <= set(on)
    assert doc["permissions"] == {"contents": "read"}
    assert "python -m pip install --require-hashes --no-deps -r requirements-dev.lock" in text
    for command in ("ruff check core api scripts tests", "python -m pytest -q", "python scripts/build_static.py", "git diff --exit-code -- web/data"):
        assert command in text, command
    for script in sorted((ROOT / "web" / "js").glob("*.js")):
        assert f"node --check web/js/{script.name}" in text, script.name
    assert "node --check web/js/roadmap.js" in text  # the scope and release branch adds this script; the draft assumes it is merged
    assert "huggingface" not in text.lower()
    assert "persist-credentials: false" in text


def test_pages_draft_deploys_only_after_ci_and_build(yaml):
    path = draft("pages.yml")
    text = path.read_text(encoding="utf-8")
    doc = load(yaml, path)
    jobs = doc["jobs"]
    assert set(jobs) == {"ci", "browser", "build", "deploy"}
    assert jobs["ci"]["uses"] == "./.github/workflows/ci.yml"
    assert jobs["browser"]["needs"] == "ci" and jobs["build"]["needs"] == ["ci", "browser"] and jobs["deploy"]["needs"] == "build"  # UX03-10
    assert jobs["browser"]["permissions"] == {"contents": "read"}
    browser = "\n".join(str(step.get("run", "")) + str(step.get("env", "")) for step in jobs["browser"]["steps"])
    assert "tests/browser/test_step1_browser.py" in browser and "GENOARCH_BROWSER_TESTS" in browser
    assert jobs["deploy"]["permissions"] == {"pages": "write", "id-token": "write"}
    assert jobs["build"]["permissions"].get("pages") != "write" and "id-token" not in jobs["build"]["permissions"]
    assert jobs["deploy"]["environment"]["name"] == "github-pages"
    assert doc["concurrency"] == {"group": "pages", "cancel-in-progress": False}
    assert set(wc.triggers(doc)) == {"push", "workflow_dispatch"} and wc.triggers(doc)["push"]["branches"] == ["main"]
    assert "path: dist/site" in text and "scripts/build_static.py" in text and "git diff --exit-code -- web/data" in text
    assert "huggingface" not in text.lower()
    assert "ilkimaydar" not in text  # the live address comes from the deploy step's output


def test_release_draft_creates_only_a_draft_and_keeps_write_access_in_one_job(yaml):
    path = draft("release.yml")
    text = path.read_text(encoding="utf-8")
    doc = load(yaml, path)
    on = wc.triggers(doc)
    assert set(on) == {"push"} and set(on["push"]) == {"tags"}
    jobs = doc["jobs"]
    writers = [name for name, job in jobs.items() if "write" in (job.get("permissions") or {}).values()]
    assert writers == ["publish"]
    assert jobs["publish"]["permissions"] == {"contents": "write", "id-token": "write", "attestations": "write"}
    assert jobs["build"]["permissions"] == {"contents": "read"}
    assert jobs["build"]["needs"] == "ci" and jobs["publish"]["needs"] == "build"
    assert "gh release create" in text and "--draft" in text and "--verify-tag" in text and "--prerelease" in text
    assert "actions/attest@" in text and "subject-checksums: release/SHA256SUMS" in text and "cyclonedx-py" in text
    assert re.search(r"git (?:push|tag)\b", re.sub(r"(?m)^\s*#.*$", "", text)) is None  # the workflow never pushes or tags


def test_rollback_draft_is_manual_and_checks_its_input_first(yaml):
    path = draft("rollback.yml")
    text = path.read_text(encoding="utf-8")
    doc = load(yaml, path)
    on = wc.triggers(doc)
    assert set(on) == {"workflow_dispatch"} and set(on["workflow_dispatch"]["inputs"]) == {"tag", "confirm"}
    jobs = doc["jobs"]
    assert jobs["build"]["needs"] == "check" and jobs["deploy"]["needs"] == "build"
    assert jobs["deploy"]["permissions"] == {"pages": "write", "id-token": "write"}
    assert doc["concurrency"]["group"] == "pages" and doc["concurrency"]["cancel-in-progress"] is False
    assert "ROLLBACK" in text
    for line in text.splitlines():  # the input reaches the shell only through env, and the checkout only through ref
        if "${{ inputs." in line:
            assert re.match(r"\s+(TAG|CONFIRM|ref): ", line), line


def test_security_draft_has_the_four_scans_and_one_job_that_writes_results(yaml):
    path = draft("security.yml")
    doc = load(yaml, path)
    jobs = doc["jobs"]
    assert set(jobs) == {"codeql", "pip-audit", "dependency-review", "secret-scan"}
    assert jobs["codeql"]["permissions"] == {"contents": "read", "security-events": "write"}
    assert all(job["permissions"] == {"contents": "read"} for name, job in jobs.items() if name != "codeql")
    assert jobs["codeql"]["strategy"]["matrix"]["language"] == ["python", "javascript-typescript"]
    text = path.read_text(encoding="utf-8")
    assert "--require-hashes --no-deps -r infra/requirements-ci-tools.lock" in text
    assert "tests/guards/secret_scan.py --tree" in text and "tests/guards/secret_scan.py --history" in text
    assert "pull_request_target" not in text and "continue-on-error" not in text


def test_dockerfile_draft_installs_the_lock_and_marks_the_digest_step():
    path = draft("Dockerfile")
    text = path.read_text(encoding="utf-8")
    assert "COPY requirements.lock ." in text
    assert "pip install --no-cache-dir --require-hashes --no-deps -r requirements.lock" in text
    from_lines = [line for line in text.splitlines() if line.startswith("FROM ")]
    assert from_lines and all(("@sha256:" in line) or ("# PIN_BY_DIGEST_OWNER_STEP" in text) for line in from_lines)
    root_from = [line for line in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines() if line.startswith("FROM ")]
    assert [line.split("@")[0] for line in from_lines] == [line.split("@")[0] for line in root_from]  # same base image as the root Dockerfile


def test_drafts_hold_no_public_address_or_address_like_secret():
    for path in DRAFTS.glob("*"):
        text = path.read_text(encoding="utf-8")
        for address in PUBLIC_ADDRESSES:
            assert address not in text, f"{label(path)} names a public address; take it from the deploy step's output"
        assert "hf_" not in text
        if path.name == "ACTIVATION.md":
            # FIX04 item 4: the owner's guide names the secret so that it can say how to delete it; it may not use it as an expression
            assert "secrets.HF_TOKEN" not in text and "${{" not in text
        else:
            assert "HF_TOKEN" not in text


def test_dependabot_covers_actions_python_and_docker(yaml):
    path = ROOT / ".github" / "dependabot.yml"
    doc = load(yaml, path)
    assert wc.check_dependabot(doc) == []
    assert {entry["package-ecosystem"] for entry in doc["updates"]} == {"github-actions", "pip", "docker"}
    assert wc.check_dependabot({"version": 1}) != [] and wc.check_dependabot({"version": 2, "updates": [{"package-ecosystem": "pip"}]}) != []


def test_codeowners_names_the_owner_only_paths_of_review_tier_zero():
    text = (ROOT / "CODEOWNERS").read_text(encoding="utf-8")
    assert wc.check_codeowners(text) == []
    assert wc.codeowner_paths(text) == ["/.github/workflows/**", "/db/migrations/**", "/web/**", "/web/data/**", "/CODEOWNERS"]
    assert {line.split()[1] for line in text.splitlines() if line.strip() and not line.startswith("#")} == {"@ilkimaydar"}
    assert wc.check_codeowners("/web/** owner" + "@" + "example.org\n") != [] and wc.check_codeowners("/web/**\n") != []


def test_agent_pull_request_template_has_the_fields_of_eng01_section_5():
    text = (ROOT / ".github" / "PULL_REQUEST_TEMPLATE" / "agent_pull_request.md").read_text(encoding="utf-8")
    for needle in ("Task id", "Specification section", "Files touched", "Tests run", "Review tier", "Second review", "Open questions", "agent/ENG-nnn-slug"):
        assert needle in text, needle
    flat = re.sub(r"\s+", " ", text).lower()
    assert "research use only" in flat and "not a medical device" in flat and "patient data" in flat
    assert (ROOT / ".github" / "pull_request_template.md").is_file()  # the people's template stays; no second file differs only in case
    names = [p.name.lower() for p in (ROOT / ".github").iterdir()]
    assert names.count("pull_request_template.md") == 1
