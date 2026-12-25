"""Owner decisions are named constants, and the package files hold no personal identifier, secret-looking line or unmarked example."""
from __future__ import annotations

import re
from pathlib import Path

from genoarch_replay import ALL_DECISIONS, STATUS, decision_table
from genoarch_replay import decisions as decisions_module

PACKAGE = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {".py", ".md", ".json", ".csv", ".jsonl", ".toml", ".txt", ".tsv", ".yaml", ".yml"}
FILES = sorted(p for p in PACKAGE.rglob("*") if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts)


def test_every_owner_decision_is_a_recommended_default_the_owner_has_not_decided():
    assert [d.id for d in ALL_DECISIONS] == ["SX2-D1", "SX2-D2", "SX2-D3", "SX2-D4", "SX2-D6"]  # SX2-D5 is F6d's (another build)
    assert {d.status for d in ALL_DECISIONS} == {STATUS} == {"RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED"}
    assert all(d.recommended in d.options for d in ALL_DECISIONS)
    assert decisions_module.TIER_CASE_LIMITS == {"free": 0, "researcher": 50, "lab": 500} and decisions_module.REPLAYS_PER_DAY == 5
    assert decisions_module.SEAL_LOOKUPS_PER_HOUR == 60 and decisions_module.MAX_CLIENT_LABELS == 32 and decisions_module.HOLD_MODE == "per_child_run"
    assert decision_table().splitlines()[0] == "id | recommended | status" and len(decision_table().splitlines()) == 6


def test_a_different_tier_limit_is_a_caller_argument_not_a_code_change():
    from genoarch_replay import SYNTHETIC_CATALOGUE, AdmissionContext, admit
    from genoarch_replay.synthetic import synthetic_manifest
    ctx = AdmissionContext("lab", ("CL-01", "CL-02"), 20000, sg4_passed=True, tier_limits={"lab": 10})
    assert admit(synthetic_manifest(11).to_dict(), ctx, SYNTHETIC_CATALOGUE).preview.code == "COHORT_TIER_LIMIT"


def test_no_file_holds_an_email_address_a_proxy_host_or_a_long_secret_looking_value():
    email = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    proxy = re.compile(r"\b(?:proxy|socks)[A-Za-z0-9.-]*\.[a-z]{2,}\b|\bhttps?://[^\s\"']*:[^\s\"']*@", re.IGNORECASE)
    keyed_line = re.compile(r"(?i)(api|key|secret|token|password|auth|credential|access)[\w .-]{0,20}[\"']?\s*[:=,]\s*[\"']?[0-9a-f]{32,}")
    assert FILES, "no files found to scan"
    found = []
    for path in FILES:
        text = path.read_text(encoding="utf-8")
        for name, pattern in (("email", email), ("proxy", proxy), ("secret_looking_line", keyed_line)):  # the last is the CI scanner's reading of a secret
            if pattern.search(text):
                found.append((path.name, name))
    assert found == []


def test_every_fixture_and_example_input_says_synthetic_in_its_name_or_its_first_lines():
    for path in sorted((PACKAGE / "tests" / "fixtures").iterdir()) + sorted((PACKAGE / "examples").iterdir()):
        text = path.read_text(encoding="utf-8")
        assert ".synthetic." in path.name or "SYNTHETIC" in text[:400], path.name
        assert "SYNTHETIC" in text or path.suffix == ".jsonl", path.name  # a JSON Lines file has no room for a header line: its name carries the marker


def test_no_module_imports_a_network_client_or_the_wall_clock_for_results():
    import ast
    banned = {"socket", "ssl", "http", "urllib", "requests", "httpx", "aiohttp", "urllib3", "ftplib", "smtplib", "subprocess", "random", "secrets", "time"}
    allowed_random = {"synthetic.py"}  # the toy registry uses a seeded random.Random on purpose
    for path in sorted((PACKAGE / "genoarch_replay").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
        hits = found & banned
        if path.name in allowed_random:
            hits -= {"random"}
        assert not hits, (path.name, hits)
        assert "datetime.now" not in path.read_text(encoding="utf-8") and "time.time" not in path.read_text(encoding="utf-8"), path.name
