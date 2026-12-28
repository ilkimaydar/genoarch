"""The egress-call guard (scripts/check_gov_calls.py): seeded violations are found, clean files are not, the allow comment needs a reason, and the
documented blind spots are really blind spots (so the README does not claim more than the script does)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_gov_calls.py"
LIBRARY = SCRIPT.parent.parent / "genoarch_gov"


def _load():
    spec = importlib.util.spec_from_file_location("check_gov_calls_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses with postponed annotations look their own module up
    spec.loader.exec_module(module)
    return module


guard = _load()


def scan(source: str, **kwargs):
    config = guard.Config(**kwargs) if kwargs else None
    return guard.scan_source(textwrap.dedent(source), "sample.py", config)


def codes(source: str, **kwargs) -> list[str]:
    return [f.code for f in scan(source, **kwargs).findings]


# ---- seeded violations -------------------------------------------------------------------------------------------------------------------

VIOLATIONS = {
    "httpx_get": "import httpx\ndef f(u):\n    return httpx.get(u)\n",
    "requests_post": "import requests\ndef f(u):\n    return requests.post(u, data=1)\n",
    "from_import": "from httpx import get\ndef f(u):\n    return get(u)\n",
    "import_alias": "import httpx as h\ndef f(u):\n    return h.get(u)\n",
    "from_import_alias": "from httpx import post as send\ndef f(u):\n    return send(u)\n",
    "client_constructor": "import httpx\ndef f():\n    return httpx.Client()\n",
    "async_client": "import httpx\nasync def f(u):\n    async with httpx.AsyncClient() as c:\n        return await c.get(u)\n",
    "requests_session": "import requests\ndef f():\n    return requests.Session()\n",
    "urlopen": "import urllib.request\ndef f(u):\n    return urllib.request.urlopen(u)\n",
    "urlopen_from": "from urllib.request import urlopen\ndef f(u):\n    return urlopen(u)\n",
    "urlretrieve": "import urllib.request as ur\ndef f(u):\n    return ur.urlretrieve(u)\n",
    "urllib3": "import urllib3\ndef f():\n    return urllib3.PoolManager()\n",
    "aiohttp": "import aiohttp\nasync def f():\n    return aiohttp.ClientSession()\n",
    "http_client": "import http.client\ndef f():\n    return http.client.HTTPSConnection('host.invalid')\n",
    "socket_connection": "import socket\ndef f():\n    return socket.create_connection(('host.invalid', 80))\n",
    "socket_socket": "import socket\ndef f():\n    return socket.socket()\n",
    "getaddrinfo": "import socket\ndef f():\n    return socket.getaddrinfo('host.invalid', 80)\n",
    "ftp": "import ftplib\ndef f():\n    return ftplib.FTP('host.invalid')\n",
    "smtp": "import smtplib\ndef f():\n    return smtplib.SMTP('host.invalid')\n",
    "xmlrpc": "import xmlrpc.client\ndef f():\n    return xmlrpc.client.ServerProxy('http://host.invalid')\n",
    "subprocess_curl_list": "import subprocess\ndef f():\n    subprocess.run(['curl', 'http://host.invalid'])\n",
    "subprocess_curl_shell": "import subprocess\ndef f():\n    subprocess.run('curl -s host.invalid', shell=True)\n",
    "subprocess_url_only": "import subprocess\ndef f():\n    subprocess.check_output(['tool', 'https://host.invalid/x'])\n",
    "os_system": "import os\ndef f():\n    os.system('wget https://host.invalid/x')\n",
    "asyncio_subprocess": "import asyncio\nasync def f():\n    return await asyncio.create_subprocess_exec('ssh', 'host.invalid')\n",
    "dynamic_import": "import importlib\ndef f():\n    return importlib.import_module('requests')\n",
    "dunder_import": "def f():\n    return __import__('socket')\n",
    "method_in_class": "import httpx\nclass C:\n    def go(self, u):\n        return httpx.get(u)\n",
    "nested_def_outer_gate": (
        "import httpx\nimport genoarch_gov as gov\ndef outer(rec, u):\n    d = gov.check(rec, 'egress', {})\n"
        "    def inner():\n        return httpx.get(u)\n    return d, inner\n"
    ),
    "lambda": "import httpx\nsend = (lambda u: httpx.get(u))\n",
    "gate_after_call": (
        "import httpx\nimport genoarch_gov as gov\ndef f(rec, u):\n    r = httpx.get(u)\n"
        "    d = gov.check(rec, 'egress', {})\n    return r, d\n"
    ),
    "gate_in_other_function": (
        "import httpx\nimport genoarch_gov as gov\ndef a(rec):\n    return gov.check(rec, 'egress', {})\ndef b(u):\n    return httpx.get(u)\n"
    ),
}


@pytest.mark.parametrize("name", sorted(VIOLATIONS))
def test_a_seeded_outbound_call_without_a_gate_is_found(name):
    result = scan(VIOLATIONS[name])
    assert [f.code for f in result.findings] == ["GG001"], (name, [f.render() for f in result.findings])
    finding = result.findings[0]
    assert finding.path == "sample.py" and finding.line >= 1 and "outbound call" in finding.message


@pytest.mark.parametrize(
    "source",
    [
        "import httpx\nRESPONSE = httpx.get('http://host.invalid')\n",
        "import httpx\nclass C:\n    value = httpx.get('http://host.invalid')\n",
        "import socket\nCONNECTION = socket.create_connection(('host.invalid', 80))\n",
        "from requests import get\nRESULT = get('http://host.invalid')\n",
    ],
)
def test_an_outbound_call_at_module_or_class_level_is_gg002(source):
    assert codes(source) == ["GG002"]


def test_every_outbound_call_in_a_function_is_reported_separately_and_in_order():
    source = "import httpx\ndef f(u):\n    a = httpx.get(u)\n    b = httpx.post(u)\n    return a, b\n"
    findings = scan(source).findings
    assert [(f.line, f.code) for f in findings] == [(3, "GG001"), (4, "GG001")]


def test_the_message_names_the_call_and_the_line_is_where_the_call_starts():
    finding = scan("import httpx\n\n\ndef f(u):\n    return httpx.get(u)\n").findings[0]
    assert (finding.line, finding.col) == (5, 12) and "httpx.get" in finding.message and finding.render().startswith("sample.py:5:12: GG001 ")


# ---- clean files -----------------------------------------------------------------------------------------------------------------------


CLEAN = {
    "gate_first_result_used": (
        "import httpx\nimport genoarch_gov as gov\ndef f(rec, u):\n    d = gov.check(rec, 'egress', {'level': 'E1'})\n"
        "    if not d.allowed:\n        raise PermissionError(d.message)\n    return httpx.get(u)\n"
    ),
    "gate_by_from_import": (
        "import httpx\nfrom genoarch_gov import check\ndef f(rec, u):\n    d = check(rec, 'egress', {})\n"
        "    return d.allowed and httpx.get(u)\n"
    ),
    "gate_by_module_path": (
        "import httpx\nimport genoarch_gov.gate\ndef f(rec, u):\n    d = genoarch_gov.gate.check(rec, 'egress', {})\n"
        "    return d, httpx.get(u)\n"
    ),
    "gate_with_alias": (
        "import httpx\nfrom genoarch_gov.gate import check as gate\ndef f(rec, u):\n"
        "    d = gate(rec, 'egress', {})\n    return d, httpx.get(u)\n"
    ),
    "gate_inline_condition": (
        "import httpx\nimport genoarch_gov as gov\ndef f(rec, u):\n    if gov.check(rec, 'egress', {}).allowed:\n"
        "        return httpx.get(u)\n"
    ),
    "gate_in_async_function": (
        "import httpx\nimport genoarch_gov as gov\nasync def f(rec, u):\n    d = gov.check(rec, 'egress', {})\n"
        "    async with httpx.AsyncClient() as c:\n        return d, await c.get(u)\n"
    ),
    "no_outbound_call": "def f(x):\n    return x + 1\n",
    "only_strings_and_comments": "def f():\n    # requests.get(url) would be a violation if it were code\n    return 'httpx.get(u)'\n",
    "network_name_not_called": "import httpx\nGETTER = httpx.get\nNAMES = ['socket.socket', 'urllib.request.urlopen']\n",
    "subprocess_without_network": "import subprocess\ndef f():\n    return subprocess.run(['git', 'status'])\n",
    "os_system_local": "import os\ndef f():\n    return os.system('ls')\n",
    "unrelated_get": "def f(d):\n    return d.get('x')\n",
    "dynamic_import_other_module": "import importlib\ndef f():\n    return importlib.import_module('json')\n",
    "empty_file": "",
}


@pytest.mark.parametrize("name", sorted(CLEAN))
def test_a_clean_file_has_no_findings(name):
    result = scan(CLEAN[name])
    assert result.findings == [] and result.allowed == [], (name, [f.render() for f in result.findings])


def test_a_gate_call_whose_result_is_thrown_away_does_not_count_and_the_message_says_so():
    source = "import httpx\nimport genoarch_gov as gov\ndef f(rec, u):\n    gov.check(rec, 'egress', {})\n    return httpx.get(u)\n"
    findings = scan(source).findings
    assert [f.code for f in findings] == ["GG001"] and "result is discarded" in findings[0].message
    awaited = "import httpx\nimport genoarch_gov as gov\nasync def f(rec, u):\n    await gov.check(rec, 'egress', {})\n    return httpx.get(u)\n"
    assert codes(awaited) == ["GG001"]


def test_a_discarded_gate_call_does_not_hide_a_used_one_in_the_same_function():
    source = (
        "import httpx\nimport genoarch_gov as gov\ndef f(rec, u):\n    gov.check(rec, 'x', {})\n"
        "    d = gov.check(rec, 'egress', {})\n    return d, httpx.get(u)\n"
    )
    assert codes(source) == []


# ---- the allow comment ---------------------------------------------------------------------------------------------------------------


def test_an_allow_comment_with_a_reason_on_the_call_line_silences_it_and_is_listed():
    result = scan("import httpx\ndef f(u):\n    return httpx.get(u)  # gov-guard: allow public ontology lookup, no case data\n")
    assert result.findings == [] and [(f.line, f.reason) for f in result.allowed] == [(3, "public ontology lookup, no case data")]


@pytest.mark.parametrize(
    "source",
    [
        "import httpx\ndef f(u):\n    # gov-guard: allow health check of our own service\n    return httpx.get(u)\n",
        "import httpx\ndef f(u):  # gov-guard: allow health check of our own service\n    return httpx.get(u)\n",
        "import httpx\n# gov-guard: allow health check of our own service\ndef f(u):\n    return httpx.get(u)\n",
        "import httpx\n# gov-guard: allow health check of our own service\n@staticmethod\ndef f(u):\n    return httpx.get(u)\n",
        "import httpx\ndef f(u):\n    return httpx.get(\n        u,  # gov-guard: allow health check of our own service\n    )\n",
    ],
)
def test_the_allow_comment_works_on_the_line_above_the_def_line_the_decorator_line_or_inside_the_call(source):
    result = scan(source)
    assert result.findings == [] and len(result.allowed) == 1 and result.allowed[0].reason == "health check of our own service"


def test_an_allow_comment_on_the_def_covers_every_call_in_the_function_and_nothing_else():
    source = (
        "import httpx\ndef f(u):  # gov-guard: allow offline mirror refresh\n    a = httpx.get(u)\n    return a, httpx.post(u)\n"
        "def g(u):\n    return httpx.get(u)\n"
    )
    result = scan(source)
    assert [f.line for f in result.allowed] == [3, 4] and [f.line for f in result.findings] == [6]


@pytest.mark.parametrize("comment", ["# gov-guard: allow", "# gov-guard: allow   ", "# gov-guard: allow -", "# gov-guard: allow ab", "# gov-guard:allow:"])
def test_an_allow_comment_without_a_reason_is_a_finding_and_silences_nothing(comment):
    result = scan("import httpx\ndef f(u):\n    return httpx.get(u)  %s\n" % comment)
    assert sorted(f.code for f in result.findings) == ["GG001", "GG003"] and result.allowed == []


def test_an_allow_comment_that_is_not_near_a_call_does_nothing():
    source = "import httpx\n# gov-guard: allow stray comment far above\n\n\ndef f(u):\n    x = 1\n\n    return httpx.get(u)\n"
    assert codes(source) == ["GG001"]


def test_an_allow_comment_for_a_module_level_call_is_accepted_and_listed_as_gg002():
    result = scan("import httpx\nR = httpx.get('http://host.invalid')  # gov-guard: allow fixture download at import\n")
    assert result.findings == [] and [f.code for f in result.allowed] == ["GG002"]


def test_a_comment_that_only_looks_like_the_allow_comment_is_not_one():
    source = "import httpx\ndef f(u):\n    s = 'gov-guard: allow in a string literal'\n    return httpx.get(u)\n"
    assert codes(source) == ["GG001"]


# ---- the options -----------------------------------------------------------------------------------------------------------------------


def test_gate_call_option_adds_another_name_that_counts_as_the_gate():
    source = "import httpx\nfrom mypkg import guard\ndef f(rec, u):\n    d = guard.run(rec)\n    return d, httpx.get(u)\n"
    assert codes(source) == ["GG001"]
    assert codes(source, gate_calls=guard.DEFAULT_GATE_CALLS + ("mypkg.guard.run",)) == []


def test_gated_decorator_option_trusts_a_decorator_that_calls_the_gate():
    source = "import httpx\nfrom mypkg import gated\n@gated\ndef f(u):\n    return httpx.get(u)\n@gated('egress')\ndef g(u):\n    return httpx.get(u)\n"
    assert codes(source) == ["GG001", "GG001"]
    assert codes(source, gated_decorators=("mypkg.gated",)) == []


def test_also_flag_option_adds_a_call_name_to_the_outbound_list():
    source = "import boto3\ndef f():\n    return boto3.client('s3')\n"
    assert codes(source) == []
    assert codes(source, also_flag=("boto3.client",)) == ["GG001"]


# ---- blind spots: the README lists them, and these tests prove they are real -------------------------------------------------------


@pytest.mark.parametrize(
    "source",
    [
        "import httpx\ndef f(u):\n    client = httpx.get\n    return client(u)\n",  # a call through a variable
        "def f(client, u):\n    return client.get(u)\n",  # a call through an instance that was passed in
        "import pycurl\ndef f():\n    return pycurl.Curl()\n",  # a library that is not on the list
        "import httpx\ndef f(u):\n    return getattr(httpx, 'get')(u)\n",  # a computed name
        "def f(u):\n    return eval('__import__(\"requests\").get')(u)\n",  # eval
        "import subprocess\ndef f(command):\n    return subprocess.run(command)\n",  # a command built elsewhere
        "import importlib\ndef f(name):\n    return importlib.import_module(name)\n",  # a module name computed elsewhere
        (
            "import httpx\ndef helper(u):\n    return httpx.get(u)  # gov-guard: allow caller gates\n"
            "def f(rec, u):\n    return helper(u)\n"
        ),  # work done by a helper
    ],
)
def test_a_known_blind_spot_is_not_reported(source):
    assert scan(source).findings == []


def test_a_gate_call_counts_by_position_in_the_text_and_not_by_control_flow():
    source = (
        "import httpx\nimport genoarch_gov as gov\ndef f(rec, u, other):\n    if other:\n        d = gov.check(rec, 'egress', {})\n    return httpx.get(u)\n"
    )
    assert codes(source) == []  # the call is reachable without the gate; the guard does not follow branches


def test_a_gate_call_does_not_prove_that_the_decision_was_enforced():
    source = "import httpx\nimport genoarch_gov as gov\ndef f(rec, u):\n    d = gov.check(rec, 'egress', {})\n    return httpx.get(u)\n"
    assert codes(source) == []  # the decision is never read; the guard cannot tell


def test_a_local_name_called_gov_is_taken_for_the_gate():
    source = (
        "import httpx\nclass Fake:\n    def check(self, *a):\n        return 1\ngov = Fake()\ndef f(u):\n    d = gov.check(1)\n    return d, httpx.get(u)\n"
    )
    assert codes(source) == []  # a shadowed name is spoofable: the gate name is matched as written


# ---- files, directories and the command line ---------------------------------------------------------------------------------------


def write(root: Path, name: str, text: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_a_file_that_does_not_parse_is_a_finding_because_the_guard_fails_closed(tmp_path):
    write(tmp_path, "broken.py", "def f(:\n    pass\n")
    result = guard.scan_paths([str(tmp_path)])
    assert [f.code for f in result.findings] == ["GG004"] and result.files == 1


def test_a_file_that_is_not_utf8_is_a_finding(tmp_path):
    (tmp_path / "latin.py").write_bytes(b"x = '\xe9'\n")
    result = guard.scan_paths([str(tmp_path)])
    assert [f.code for f in result.findings] == ["GG004"]


def test_source_with_a_null_byte_or_a_deep_nesting_is_a_finding_not_a_crash():
    assert codes("x = 1\x00\n") == ["GG004"]
    assert codes("x = " + "(" * 400 + "1" + ")" * 400 + "\n") in (["GG004"], [])


def test_directories_are_walked_in_a_fixed_order_and_skip_folders_are_skipped(tmp_path):
    write(tmp_path, "b.py", VIOLATIONS["httpx_get"])
    write(tmp_path, "a/inner.py", VIOLATIONS["requests_post"])
    write(tmp_path, "venv/lib/ignored.py", VIOLATIONS["httpx_get"])
    write(tmp_path, ".git/hooks/ignored.py", VIOLATIONS["httpx_get"])
    write(tmp_path, "__pycache__/ignored.py", VIOLATIONS["httpx_get"])
    write(tmp_path, "notes.txt", "httpx.get(u)")
    result = guard.scan_paths([str(tmp_path)])
    assert result.files == 2 and [Path(f.path).name for f in result.findings] == ["inner.py", "b.py"]


def test_exclude_patterns_remove_files_from_the_scan(tmp_path):
    write(tmp_path, "keep.py", VIOLATIONS["httpx_get"])
    write(tmp_path, "tests/skip_me.py", VIOLATIONS["httpx_get"])
    result = guard.scan_paths([str(tmp_path)], excludes=["*/tests/*"])
    assert result.files == 1 and [Path(f.path).name for f in result.findings] == ["keep.py"]


def test_main_exit_codes_and_text_output(tmp_path, capsys):
    clean = write(tmp_path, "clean.py", CLEAN["gate_first_result_used"])
    dirty = write(tmp_path, "dirty.py", VIOLATIONS["httpx_get"])
    assert guard.main([str(clean)]) == 0
    assert "0 finding(s)" in capsys.readouterr().out
    assert guard.main([str(clean), str(dirty)]) == 1
    out = capsys.readouterr().out
    assert "dirty.py:3:12: GG001" in out and "2 file(s) scanned, 1 finding(s), 0 allowed by comment" in out


def test_main_usage_errors_exit_2(tmp_path, capsys):
    assert guard.main([str(tmp_path / "does_not_exist.py")]) == 2
    assert "no such path" in capsys.readouterr().err
    assert guard.main([]) == 2
    assert guard.main(["--no-such-option", str(tmp_path)]) == 2


def test_main_json_output_is_valid_sorted_and_lists_allowed_calls(tmp_path, capsys):
    write(tmp_path, "z.py", VIOLATIONS["httpx_get"])
    write(tmp_path, "a.py", "import httpx\ndef f(u):\n    return httpx.get(u)  # gov-guard: allow documented reason here\n")
    assert guard.main(["--json", str(tmp_path)]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert set(payload) == {"allowed", "files_scanned", "violations"} and payload["files_scanned"] == 2
    assert [Path(item["path"]).name for item in payload["violations"]] == ["z.py"]
    assert payload["allowed"][0]["reason"] == "documented reason here" and payload["violations"][0]["code"] == "GG001"


def test_the_output_is_the_same_on_every_run(tmp_path, capsys):
    for name, source in sorted(VIOLATIONS.items()):
        write(tmp_path, name + ".py", source)
    guard.main([str(tmp_path)])
    first = capsys.readouterr().out.replace(str(tmp_path), "ROOT")
    guard.main([str(tmp_path)])
    second = capsys.readouterr().out.replace(str(tmp_path), "ROOT")
    assert first == second and first.count(" GG001 ") == len(VIOLATIONS)


def test_main_options_reach_the_scan(tmp_path):
    source = "import httpx\nfrom mypkg import guard\ndef f(rec, u):\n    d = guard.run(rec)\n    return d, httpx.get(u)\n"
    path = write(tmp_path, "m.py", source)
    assert guard.main([str(path)]) == 1
    assert guard.main(["--gate-call", "mypkg.guard.run", str(path)]) == 0
    assert guard.main(["--exclude", "*/m.py", str(tmp_path)]) == 0
    other = write(tmp_path, "o.py", "import boto3\ndef f():\n    return boto3.client('s3')\n")
    assert guard.main(["--also-flag", "boto3.client", str(other)]) == 1
    gated = write(tmp_path, "g.py", "import httpx\nfrom mypkg import gated\n@gated\ndef f(u):\n    return httpx.get(u)\n")
    assert guard.main(["--gated-decorator", "mypkg.gated", str(gated)]) == 0


def test_the_script_runs_as_a_program_and_its_exit_status_is_the_findings_status(tmp_path):
    dirty = write(tmp_path, "dirty.py", VIOLATIONS["httpx_get"])
    clean = write(tmp_path, "clean.py", CLEAN["no_outbound_call"])
    run = lambda *args: subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, timeout=60)  # noqa: E731
    assert run(str(clean)).returncode == 0
    failed = run(str(dirty))
    assert failed.returncode == 1 and "GG001" in failed.stdout
    assert run(str(tmp_path / "nope")).returncode == 2


# ---- the guard on this package ---------------------------------------------------------------------------------------------------------


def test_the_library_itself_has_no_outbound_call_at_all():
    result = guard.scan_paths([str(LIBRARY)])
    assert result.files >= 14 and result.findings == [] and result.allowed == []


def test_the_guard_script_has_no_outbound_call_and_no_network_import():
    result = guard.scan_paths([str(SCRIPT)])
    assert result.findings == [] and result.allowed == []
    imported = {line.split()[1].split(".")[0] for line in SCRIPT.read_text(encoding="utf-8").splitlines() if line.startswith(("import ", "from "))}
    assert not imported & {"httpx", "requests", "urllib", "socket", "http", "ftplib", "smtplib", "aiohttp"}


def test_the_documented_codes_are_the_codes_the_script_defines():
    assert sorted(guard.CODES) == ["GG001", "GG002", "GG003", "GG004"]
    header = SCRIPT.read_text(encoding="utf-8").split('"""')[1]
    for code in guard.CODES:
        assert code in header
