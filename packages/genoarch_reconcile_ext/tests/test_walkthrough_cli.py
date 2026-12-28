"""The worked example, the command line, the golden files, the README, and the package-wide hygiene checks."""

import json
import os
import re
import shutil
import subprocess
import sys

import pytest
from _ext_util import EXAMPLES, NOTICE, PACKAGE, package_text_files
from genoarch_reconcile_ext import __main__ as cli
from genoarch_reconcile_ext import defaults, walkthrough, wording
from genoarch_reconcile_ext._base import digest, error_places
from hypothesis import HealthCheck, given, seed, settings
from hypothesis import strategies as st
from pydantic import ValidationError

GOLDEN = EXAMPLES / "golden"
PROP = settings(max_examples=50, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])


@pytest.fixture(scope="module")
def out():
    return walkthrough.run()


def test_golden_json_and_text_are_byte_identical_to_a_fresh_run(out):
    assert (GOLDEN / "walkthrough.json").read_bytes() == walkthrough.to_json(out).encode("utf-8")
    assert (GOLDEN / "walkthrough.txt").read_bytes() == walkthrough.to_text(out).encode("utf-8")


def test_a_second_run_gives_the_same_dictionary(out):
    assert walkthrough.run() == out


def test_walkthrough_shows_each_default_and_the_person_only_acts_left_undone(out):
    assert out["4_plan"]["status_after_seal"] == "SEALED_UNSIGNED" and out["4_plan"]["a2"]["ship"] == "fail_closed"
    assert out["8_intake"]["pending"][0]["confirmed"] is False and out["8_intake"]["pending"][0]["duplicate_of_4d"] is True
    assert out["9_snapshot"]["gate_default"]["allowed"] is False
    assert out["3_sidecar"]["hosted"]["counts"]["iea_rows_dropped"] == 5
    assert out["5_wording"]["n_hit"] == 0 and out["research_use_only"] is True and out["synthetic_notice"] == NOTICE
    labels = {(d["decision_id"], d["label"]) for d in out["all_default_assumed"]}
    assert labels == {(d.decision_id, "DEFAULT_ASSUMED") for d in defaults.DECISIONS}


def test_walkthrough_text_starts_with_the_notice_and_passes_the_scan(out):
    text = walkthrough.to_text(out)
    assert text.splitlines()[0] == NOTICE and wording.lint(text).verdict != "HIT"


def test_load_json_refuses_a_file_without_the_notice(tmp_path):
    (tmp_path / "x.json").write_text('{"a": 1}', encoding="utf-8")
    with pytest.raises(ValueError):
        walkthrough.load_json(tmp_path / "x.json")


def test_check_examples_passes_and_names_a_changed_golden(tmp_path):
    assert all(ok for _, ok in cli.check_examples())
    copy = tmp_path / "ex"
    shutil.copytree(EXAMPLES, copy)
    (copy / "golden" / "walkthrough.txt").write_text("changed\n", encoding="utf-8")
    bad = [name for name, ok in cli.check_examples(copy) if not ok]
    assert bad == ["golden/walkthrough.txt"]
    lines = (copy / "hpoa_slice.synthetic.tsv").read_text(encoding="utf-8").splitlines()
    (copy / "hpoa_slice.synthetic.tsv").write_text("\n".join(lines[1:]) + "\n", encoding="utf-8")  # the notice line removed
    assert "hpoa_slice.synthetic.tsv" in [name for name, ok in cli.check_examples(copy) if not ok]


def test_cli_walkthrough_prints_the_golden_text(capsys):
    assert cli.main(["walkthrough"]) == 0
    assert capsys.readouterr().out == (GOLDEN / "walkthrough.txt").read_text(encoding="utf-8")


def test_cli_check_examples_prints_pass_lines_and_a_summary(capsys):
    assert cli.main(["check-examples"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == "SUMMARY 11 passed, 0 failed" and all(ln.startswith("PASS ") for ln in lines[:-1])


def test_cli_contract_and_decisions(capsys):
    assert cli.main(["contract"]) == 0
    assert "PROPOSED" in capsys.readouterr().out
    assert cli.main(["decisions"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 12


def test_cli_error_prints_field_places_only_and_returns_two(monkeypatch, capsys):
    def boom():
        defaults.ExtSettings(ordering="SECRET-LOOKING-VALUE")

    monkeypatch.setattr(walkthrough, "run", boom)
    assert cli.main(["walkthrough"]) == 2
    err = capsys.readouterr().err
    assert "ordering" in err and "SECRET-LOOKING-VALUE" not in err


def test_cli_other_errors_print_the_error_type_only(monkeypatch, capsys):
    def boom():
        raise OSError("path with a private name")

    monkeypatch.setattr(walkthrough, "run", boom)
    assert cli.main(["walkthrough"]) == 2
    assert capsys.readouterr().err.strip() == "error: OSError"


def test_error_places_masks_a_dictionary_key_that_carries_a_value():
    with pytest.raises(ValidationError) as ei:
        defaults.ExtSettings(**{"x" * 90: 1})
    assert all(len(p) <= 40 for p in error_places(ei.value))


# ---------------------------------------------------------------------------------------------------------------- README
def test_readme_holds_the_golden_text_and_the_run_commands_and_every_public_name():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    assert (GOLDEN / "walkthrough.txt").read_text(encoding="utf-8").rstrip("\n") in readme
    for cmd in ("python -m genoarch_reconcile_ext walkthrough", "python -m genoarch_reconcile_ext check-examples"):
        assert cmd in readme
    for d in defaults.DECISIONS:
        assert d.decision_id in readme
    for name in (
        "parse_hpoa",
        "build_sidecar",
        "candidates_from_s07",
        "route_to_s08",
        "from_5b",
        "parse_upload",
        "run_intake",
        "select_snapshot",
        "record_run",
        "resplit_check",
        "a10_registration",
        "pin_bytes",
        "lint",
    ):
        assert name in readme, name
    for word in ("UNVERIFIED", "DEFAULT_ASSUMED", "integration shim", "does not do"):
        assert word in readme, word


def test_readme_passes_the_scope_scan_outside_its_quoted_probe_lines():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    kept = "\n".join(ln for ln in readme.splitlines() if "[probe]" not in ln and "[spec-wording]" not in ln)
    assert wording.lint(kept).verdict != "HIT", wording.lint(kept).hits


# ---------------------------------------------------------------------------------------------------------------- hygiene
def test_no_email_shaped_text_no_workspace_paths_no_secret_looking_names():
    ws = [("/" + "home" + "/claude"), ("/" + "root" + "/"), ("/" + "tmp" + "/")]
    email = re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}")
    names = "|".join(["a" + "pi", "k" + "ey", "sec" + "ret", "tok" + "en", "pass" + "word", "au" + "th", "cred" + "ential"])
    named = re.compile(rf"(?i)\b\w*({names})\w*\b\s*[:=]\s*['\"][A-Za-z0-9+/_=-]{{10,}}['\"]")
    for path in package_text_files():
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(PACKAGE)
        assert not email.search(text), rel
        assert not any(w in text for w in ws), rel
        assert not named.search(text), rel


def test_hash_fields_use_the_allowed_suffixes():
    bad = re.compile(r"^\s+\w+_(" + "|".join(["k" + "ey", "sec" + "ret", "tok" + "en"]) + r")\s*:\s*\w", re.M)
    for path in (PACKAGE / "genoarch_reconcile_ext").glob("*.py"):
        assert not bad.search(path.read_text(encoding="utf-8")), path.name


def test_every_json_example_has_the_notice_and_every_text_example_starts_with_it():
    for path in sorted(EXAMPLES.glob("*.json")):
        assert json.loads(path.read_text(encoding="utf-8"))["synthetic_notice"] == NOTICE, path.name
    for path in sorted(EXAMPLES.glob("*.tsv")) + sorted(EXAMPLES.glob("*.csv")):
        assert path.read_text(encoding="utf-8").splitlines()[0] == NOTICE, path.name
    assert not (GOLDEN / "walkthrough.txt").read_text(encoding="utf-8").startswith("\ufeff")


def test_package_files_are_text_with_unix_line_ends_and_a_final_newline():
    for path in package_text_files():
        raw = path.read_bytes()
        assert b"\r" not in raw and raw.endswith(b"\n") and not raw.endswith(b"\n\n"), path.name


def test_the_package_declares_python_310_and_ships_its_data_file():
    toml = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    assert 'requires-python = ">=3.10"' in toml and "data/*.json" in toml and 'version = "0.1.0"' in toml


def test_no_python_311_only_syntax_in_the_sources():
    for path in (PACKAGE / "genoarch_reconcile_ext").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "except*" not in text and "tomllib" not in text and "from typing import Self" not in text and "StrEnum" not in text, path.name


def test_importing_the_package_opens_no_network_client_module():
    code = (
        "import json, sys\n"
        f"sys.path[:0] = {[str(p) for p in sys.path if p][:40]!r}\n"
        "before = set(sys.modules)\n"
        "import genoarch_reconcile_ext.walkthrough\n"
        "new = sorted(set(sys.modules) - before)\n"
        "print(json.dumps(new))\n"
    )
    proc = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60, check=True)
    new = json.loads(proc.stdout.strip().splitlines()[-1])
    banned = ("requests", "urllib3", "httpx", "aiohttp", "http.client", "urllib.request", "ftplib", "smtplib")
    assert not [m for m in new if m in banned or m.split(".")[0] in banned], new
    assert "genoarch_reconcile_ext.walkthrough" in new


@pytest.mark.skipif(os.environ.get("GENOARCH_ALLOW_NETWORK") == "1", reason="GENOARCH_ALLOW_NETWORK=1 lifts the refusal of the conftest on purpose")
def test_the_conftest_refuses_connections():
    """VER21-024, VER28D-002: the four calls that the conftest replaces must raise its own error, a plain OSError with its fixed message. A bare `OSError`
    would also pass when the guard was lifted and the connection merely failed (no route, a timeout), so it said nothing about the fixture."""
    import socket

    refusal = "the genoarch_reconcile_ext tests refuse network access (GENOARCH_ALLOW_NETWORK=1 lifts this)"
    address = ("192.0.2.1", 9)  # a documentation address: even without the fixture nothing answers there
    with socket.socket() as sock:
        sock.settimeout(1)
        calls = (
            lambda: socket.create_connection(address, timeout=1),
            lambda: socket.getaddrinfo("example.invalid", 80),
            lambda: sock.connect(address),
            lambda: sock.connect_ex(address),
        )
        for call in calls:
            with pytest.raises(OSError) as caught:
                call()
            assert type(caught.value) is OSError and str(caught.value) == refusal


@seed(20261225)
@PROP
@given(st.dictionaries(st.text(st.characters(whitelist_categories=("L", "N")), min_size=1, max_size=6), st.integers(), max_size=6))
def test_property_digest_ignores_key_order(d):
    flipped = dict(reversed(list(d.items())))
    assert digest(d) == digest(flipped) and len(digest(d)) == 64


@seed(20261225)
@PROP
@given(st.text(max_size=80))
def test_property_lint_is_idempotent_on_the_guarded_text(text):
    g = wording.guard(text)
    assert wording.guard(g.text).text == g.text and wording.lint(g.text).verdict != "HIT"


def test_every_integration_shim_says_so_in_its_docstring_and_the_readme_names_it():
    from genoarch_reconcile_ext import amendments, gateplan, intake6a, pins, producers

    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    shims = [
        producers.S01EigExport,
        producers.S01EigItem,
        intake6a.S04UserEvidencePending,
        gateplan.PlanLedger,
        pins.PinnedFile,
        pins.Crosswalk,
        amendments.NextEvidenceExt,
    ]
    for cls in shims:
        assert "ntegration shim" in (cls.__doc__ or "") or cls is producers.S01EigExport, cls.__name__
        assert cls.__name__ in readme, cls.__name__


def test_every_module_has_a_docstring_and_an_all_list():
    import importlib

    for name in (
        "contract",
        "pins",
        "gateplan",
        "wording",
        "sidecar",
        "producers",
        "looks",
        "handoff",
        "amendments",
        "intake6a",
        "mavedb",
        "walkthrough",
        "defaults",
    ):
        mod = importlib.import_module(f"genoarch_reconcile_ext.{name}")
        assert (mod.__doc__ or "").strip() and hasattr(mod, "__all__") or name == "defaults", name
        for public in getattr(mod, "__all__", []):
            assert hasattr(mod, public), (name, public)
