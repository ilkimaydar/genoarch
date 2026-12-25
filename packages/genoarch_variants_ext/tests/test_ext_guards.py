"""Scope guard, hygiene, no-network and error-text rules (R13 brief items 4 to 8 and the research-use-only line)."""

import ast
import json
import re
import subprocess
import sys

import pytest
from ext_helpers import PACKAGE, PACKAGE_SOURCE, sys_path_lines
from genoarch_variants_ext import IngestError, load_registry, parse_chains, validate_thin_ledger
from genoarch_variants_ext.ingest import ingest

# Built from fragments so this file does not itself hold the words it forbids.
FORBIDDEN = [
    r"diagnos\w*", r"\btreat\w*", r"\bdos(?:e|es|age|ing)\b", "patient" + r"-ready", r"\bclin" + r"ical\b", r"\bsafe(?:ly|ty)?\b",
    "pathogenic call" + " for care",
    r"\bexclu" + r"ded\b", "ruled" + " out", r"\bposit" + r"ive\b", r"\bneg" + r"ative\b", r"\bprescri\w*", r"\bcure\w*", r"\bremission\b",
]  # fmt: skip
ALLOWED_LINE = re.compile(r"NEGATIVE|VUS_ONLY")  # the S19 result words of the schema are never printed by this package


def _doc_nodes(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                ids.add(id(first.value))
    return ids


def emitted_strings():
    """Every string constant of the package source that is not a docstring (a docstring is read by people, not emitted)."""
    for path in sorted(PACKAGE_SOURCE.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        skip = _doc_nodes(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
                yield path.name, node.value


def test_no_string_the_code_can_emit_holds_a_forbidden_word():
    pattern = re.compile("|".join(FORBIDDEN), re.I)
    hits = [(name, text[:80]) for name, text in emitted_strings() if pattern.search(text) and not ALLOWED_LINE.fullmatch(text)]
    assert hits == []


def test_the_golden_output_holds_no_forbidden_word():
    pattern = re.compile("|".join(FORBIDDEN), re.I)
    golden = (PACKAGE / "examples" / "golden" / "worked_example.json").read_text(encoding="ascii")
    assert pattern.findall(golden) == []


def test_the_scan_itself_would_catch_a_planted_word():
    pattern = re.compile("|".join(FORBIDDEN), re.I)
    assert pattern.search("a " + "diagnos" + "is was made") and pattern.search("Not " + "excluded") and not pattern.search("a variant may have been missed")


def test_no_email_proxy_address_token_or_workspace_path_in_the_package():
    email = re.compile(r"[A-Za-z0-9._+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")
    workspace = re.compile(
        "|".join(("/" + "home/claude", "/" + "root/", "/" + "tmp/", "/" + "Users/", r"[A-Za-z]:\\\\Users"))
    )  # a verbatim spec copy holds a made-up /home/ path on purpose
    token = re.compile("|".join(("gh" + r"p_[A-Za-z0-9]{20,}", "sk" + r"-[A-Za-z0-9]{20,}", "hf" + r"_[A-Za-z0-9]{20,}", "-----BEGIN [A-Z ]*PRIVATE" + " KEY")))
    proxy = re.compile(r"(?:^|[^A-Za-z0-9])(?:proxy|ezproxy)[.-][A-Za-z0-9.-]+\.(?:edu|org|com)", re.I)
    bad = []
    for path in sorted(PACKAGE.rglob("*")):
        if not path.is_file() or path.suffix == ".pyc" or any(part.startswith(".") or part == "__pycache__" for part in path.relative_to(PACKAGE).parts):
            continue  # hidden folders such as .hypothesis are run artefacts, never committed (see .gitignore)
        text = path.read_text(encoding="utf-8", errors="replace")
        for name, rx in (("email", email), ("workspace path", workspace), ("token", token), ("proxy", proxy)):
            if rx.search(text):
                bad.append((str(path.relative_to(PACKAGE)), name))
    assert bad == []


def test_importing_the_package_loads_no_new_network_module():
    """Compare `sys.modules` before and after the import in a fresh interpreter; the siblings come first so only this package's own imports count."""
    code = (
        sys_path_lines() + "import genoarch_variants, genoarch_schema, genoarch_resources, genoarch_report\n"
        "before = set(sys.modules)\n"
        "import genoarch_variants_ext\n"
        "new = sorted(set(sys.modules) - before)\n"
        "net = {'socket', 'ssl', 'http', 'urllib', 'requests', 'httpx', 'aiohttp', 'ftplib', 'smtplib', 'telnetlib', 'asyncio'}\n"
        "print([m for m in new if m.split('.')[0] in net])\n"
    )
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60, check=True)
    assert out.stdout.strip() == "[]"


def test_the_guard_refuses_a_connection_with_its_own_exception_type(network_refused_type):
    """VER11-014: assert the guard's own type, so a timeout or an unreachable host cannot satisfy the test."""
    import socket

    with pytest.raises(network_refused_type):
        socket.create_connection(("192.0.2.1", 9), timeout=0.2)
    with pytest.raises(network_refused_type):
        socket.getaddrinfo("example.invalid", 80)


def test_no_module_reads_the_clock_or_the_environment_for_results():
    banned = ("datetime.now", "time.time(", "os.environ", "random.seed(", "uuid4")
    hits = [(p.name, b) for p in PACKAGE_SOURCE.glob("*.py") for b in banned if b in p.read_text(encoding="utf-8") and p.name != "panel.py"]
    assert hits == []  # panel.py seeds its own `random.Random(seed)`; nothing else is random or time-dependent


CANARY = "CANARY-7F3A-VALUE"


@pytest.mark.parametrize(
    "call",
    [
        lambda: ingest("PER_GENE_TABLE", f"{CANARY}\n", test_id="T01"),
        lambda: ingest(CANARY, "x", test_id="T01"),
        lambda: load_registry(f"SYNTHETIC, not a real person\n{CANARY}\tx\n"),
        lambda: load_registry(
            "SYNTHETIC, not a real person\nregistry_id\tname\tplatforms\tbuilds\tentry_points\tlicence_class\tlink\treleases\tdate_read\n"
            f"{CANARY}\tN\t{CANARY}\t-\t-\topen\tl\t-\td\n"
        ),
        lambda: parse_chains(f"SYNTHETIC, not a real person\nchain {CANARY}\n"),
        lambda: parse_chains(f"SYNTHETIC, not a real person\n{CANARY}\n"),
    ],
)
def test_error_text_never_repeats_a_line_of_the_input(call):
    """VER11-008: pydantic errors echo typed values; this package's own errors are fixed text."""
    with pytest.raises(IngestError) as caught:
        call()
    assert CANARY not in str(caught.value) and CANARY not in repr(caught.value.__dict__)


def test_a_ledger_error_list_never_repeats_a_value():
    assert CANARY not in repr(
        validate_thin_ledger(
            [{"test_id": CANARY, "method": CANARY, "report_year": CANARY, "analysis_scope": CANARY, "genome_build": CANARY, "coverage": CANARY}]
        )
    )


def test_no_function_prints_genotypes_or_positions_into_a_summary():
    """AT-2c-4: the shareable fields hold counts and fractions, never coordinates or sequences."""
    summary_keys = {
        "assurance",
        "build",
        "d_neg",
        "dropped_lines",
        "flags",
        "genes_with_attested_state",
        "kept_lines",
        "kind",
        "schema",
        "synthetic",
        "test_id",
    }
    seen, _ = ingest("REPORT_STATEMENT", {"synthetic_notice": "SYNTHETIC, not a real person", "rows": []}, test_id="T03")
    assert set(seen.summary()) == summary_keys
    assert not re.search(r"\b[ACGT]{8,}\b", json.dumps(seen.summary()))
