"""The command line, and hygiene checks on the package sources: no network, no personal identifiers, Python 3.10 grammar, public API documented."""
from __future__ import annotations

import ast
import json
import re
import socket
from pathlib import Path

import genoarch_qa
import pytest
from genoarch_qa import cli

from . import _fake_spec as fake
from . import _helpers as h

PACKAGE = Path(genoarch_qa.__file__).resolve().parent
ROOT = PACKAGE.parent
SOURCES = sorted(PACKAGE.glob("*.py")) + sorted((ROOT / "tools").glob("*.py"))
TEXT_FILES = SOURCES + sorted((PACKAGE / "data").glob("*.json")) + sorted((PACKAGE / "schemas").glob("*.json")) + [ROOT / "pyproject.toml"]


def write(tmp_path, name, doc):
    path = tmp_path / name
    path.write_text(json.dumps(doc), encoding="utf-8")
    return str(path)


# ---- command line ---------------------------------------------------------------------------------------------------------------------------
def test_validate_ok_and_invalid(tmp_path, capsys):
    good = write(tmp_path, "v.json", h.verdict([h.row()]))
    assert cli.main(["validate", good]) == 0 and "gate_verdict: ok" in capsys.readouterr().out
    bad = h.verdict([h.row(status="FAIL")])
    bad["verdict"] = "RELEASE"
    assert cli.main(["validate", write(tmp_path, "b.json", bad)]) == 1
    assert "GV-07" in capsys.readouterr().out


def test_validate_unknown_file(tmp_path, capsys):
    assert cli.main(["validate", write(tmp_path, "u.json", {"hello": 1})]) == 2


@pytest.mark.parametrize(("doc", "kind"), [({"verdicts": []}, "gate_verdict_file"), ({"records": []}, "leakage_record_file"), ({"cases": []},
"golden_manifest"),
                                           ({"rows": [], "verdict": "x"}, "gate_verdict"), ({"case_id": "x"}, "golden_case"), ([], "unknown")])
def test_kind_detection(doc, kind):
    assert cli._kind(doc) == kind


def test_t1_command_on_stand_ins(tmp_path, capsys):
    spec = fake.build(tmp_path / "spec")
    out = tmp_path / "verdict.json"
    assert cli.main(["t1", str(spec), "--target", "R1", "--property-cases", "100", "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "target R1: 108 criteria; PASS 4" in printed and "verdict: ABSTAINED_NO_DECISION" in printed and "Release not decided" in printed
    first = out.read_bytes()
    assert cli.main(["t1", str(spec), "--target", "R1", "--property-cases", "100", "--out", str(out)]) == 0
    assert out.read_bytes() == first
    assert cli.main(["validate", str(out)]) == 0


def test_t1_command_missing_directory(tmp_path):
    assert cli.main(["t1", str(tmp_path / "none")]) == 2


def test_headline_command(tmp_path, capsys):
    bad = tmp_path / "a.md"
    bad.write_text("Disease top-1 is 0.613.\n", encoding="utf-8")
    assert cli.main(["headline", str(bad)]) == 1
    assert "HEADLINE_WITHOUT_STRICT" in capsys.readouterr().out
    good = tmp_path / "b.md"
    good.write_text("Nothing to see.\n", encoding="utf-8")
    assert cli.main(["headline", str(good)]) == 0


def test_numbers_moved_command(tmp_path, capsys):
    from .test_notes import CAUSES, new_manifest, old_manifest, register
    args = [write(tmp_path, "old.json", old_manifest().model_dump(mode="json", by_alias=True)), write(tmp_path, "new.json",
    new_manifest().model_dump(mode="json", by_alias=True)),
            write(tmp_path, "reg.json", register().model_dump(mode="json"))]
    assert cli.main(["numbers-moved", *args, "--causes", write(tmp_path, "causes.json", CAUSES)]) == 0
    assert capsys.readouterr().out.startswith("## Numbers that moved\n\n- Ranking of genes")


def test_registry_sync_command(spec_root, capsys):
    assert cli.main(["registry-sync", str(spec_root)]) == 0 and "missing quotes: none" in capsys.readouterr().out


def test_verdict_json_has_wire_names_and_sorted_keys():
    from genoarch_qa.models import GateVerdict
    text = cli.verdict_json(GateVerdict.model_validate(h.verdict([h.row()])))
    data = json.loads(text)
    assert list(data) == sorted(data) and "class" in data["rows"][0] and text.endswith("\n")


# ---- no network ---------------------------------------------------------------------------------------------------------------------------------
def test_the_test_suite_refuses_network_connections():
    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("example.invalid", 80))
    with pytest.raises(OSError, match="refuse network"):
        socket.getaddrinfo("example.invalid", 80)


def test_package_sources_import_no_network_library():
    banned = re.compile(r"^\s*(?:import|from)\s+(socket|urllib|http|requests|httpx|aiohttp|ftplib|smtplib|ssl|webbrowser|xmlrpc)\b", re.M)
    offenders = [p.name for p in SOURCES if banned.search(p.read_text(encoding="utf-8"))]
    assert offenders == []


# ---- hygiene ------------------------------------------------------------------------------------------------------------------------------------
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]")


def test_no_email_address_in_any_package_file():
    assert [p.name for p in TEXT_FILES if EMAIL.search(p.read_text(encoding="utf-8"))] == []


def test_no_emoji_and_no_absolute_home_path_in_package_files():
    for path in TEXT_FILES:
        text = path.read_text(encoding="utf-8")
        assert not EMOJI.search(text), path.name
        assert "/home/claude" not in text and "/root/" not in text, path.name


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_sources_parse_with_the_python_310_grammar(path):
    ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_no_f_string_nests_its_own_quote_character(path):
    """Before Python 3.12 an f-string cannot reuse its own quote inside a replacement field."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    lines = path.read_text(encoding="utf-8").splitlines()
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            segment = "\n".join(lines[node.lineno - 1: node.end_lineno])[node.col_offset:]
            opener = re.match(r'^[fF][rR]?("""|\'\'\'|"|\')', segment)
            if opener is None:
                continue
            quote = opener.group(1)
            if len(quote) == 1:
                body = segment[opener.end(): segment.find(quote, opener.end())]
                assert quote not in body
            for value in node.values:
                if isinstance(value, ast.FormattedValue):
                    inner = ast.get_source_segment("\n".join(lines), value.value) or ""
                    assert quote not in inner or len(quote) == 3, (path.name, node.lineno)


def test_public_names_exist_and_are_documented():
    for name in genoarch_qa.__all__:
        obj = getattr(genoarch_qa, name)
        if callable(obj):
            assert (obj.__doc__ or "").strip(), name


def test_every_module_has_a_docstring():
    for path in SOURCES:
        assert ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))), path.name


def test_the_version_is_set():
    assert genoarch_qa.__version__ == "0.1.0"
