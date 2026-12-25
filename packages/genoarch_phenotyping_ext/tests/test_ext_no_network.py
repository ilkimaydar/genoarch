"""No network, no subprocess and no clock read inside the library: the import list, a fresh interpreter, and the conftest refusal of connections."""
import ast
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from conftest import MINI, PACKAGE_DIR

LIBRARY = PACKAGE_DIR / "genoarch_phenotyping_ext"
NETWORK_MODULES = {"socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "imaplib", "poplib",
                   "xmlrpc", "subprocess", "asyncio", "multiprocessing", "webbrowser", "socketserver", "ctypes"}
ALLOWED_ROOTS = {"__future__", "argparse", "collections", "dataclasses", "datetime", "hashlib", "json", "math", "pathlib", "random", "sys", "typing",
                 "genoarch_core", "genoarch_dag", "genoarch_phenotyping", "genoarch_prov", "genoarch_reconcile", "genoarch_resources", "genoarch_schema",
                 "pydantic"}


def imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(item.name.split(".")[0] for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


def test_the_library_imports_only_what_it_lists():
    for path in sorted(LIBRARY.glob("*.py")):
        roots = imported_roots(path)
        assert not roots & NETWORK_MODULES, path.name
        assert roots <= ALLOWED_ROOTS, (path.name, roots - ALLOWED_ROOTS)


def test_the_library_never_reads_a_clock_or_the_environment():
    for path in sorted(LIBRARY.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for needle in ("time.time", "perf_counter", "datetime.now", "date.today", "utcnow", "os.environ", "getenv"):
            assert needle not in text, (path.name, needle)


def test_the_conftest_refuses_connections():
    with pytest.raises(OSError):
        socket.create_connection(("192.0.2.1", 9), timeout=0.1)


def test_a_fresh_interpreter_loads_no_network_module_by_running_the_library():
    """Compare before and after (the siblings and pydantic load some standard network modules themselves, and which ones depends on the version)."""
    root = PACKAGE_DIR.parents[1]
    paths = [str(PACKAGE_DIR), str(root / "core"), *(str(PACKAGE_DIR.parent / n) for n in (
        "genoarch_schema", "genoarch_phenotyping", "genoarch_prov", "genoarch_dag", "genoarch_resources", "genoarch_reconcile", "genoarch_interop"))]
    code = textwrap.dedent(
        """
        import sys, tempfile
        from datetime import date
        from pathlib import Path
        sys.path[:0] = sys.argv[1].split(":")
        import genoarch_phenotyping, genoarch_prov, genoarch_dag, genoarch_resources, genoarch_reconcile, genoarch_schema, genoarch_core.engine
        before = set(sys.modules)
        import genoarch_phenotyping_ext as ext
        from genoarch_core.engine import Engine
        from genoarch_core.index_io import read_index, write_index
        from genoarch_core.knowledge import KnowledgeBase
        from genoarch_phenotyping import Gate, LexicalProposer, Normaliser
        kb = KnowledgeBase.from_hpo_files(Path(sys.argv[2]))
        index = Path(tempfile.mkdtemp()) / "index.json.gz"
        write_index(kb, index)
        engine = Engine(read_index(index), {})
        inp = ext.S01Input.model_validate({"case_id": "SYNTH-N1", "hpo_terms": [{"id": "HP:0001250"}, {"id": "HP:0001249"}], "as_of_date": "2026-02-15",
                                           "alpha": 0.1, "consent": {"send_text_to_server": False}})
        run = ext.run_step1(inp, engine=engine, proposer=LexicalProposer.from_kb(kb), normaliser=Normaliser(engine), gate=Gate(),
                            index_sha256=ext.file_sha256(index))
        ext.export_selection(run)
        loaded = {m.split(".")[0] for m in set(sys.modules) - before}
        bad = sorted(loaded & set(sys.argv[3].split(",")))
        print("NEW_NETWORK_MODULES=" + ",".join(bad))
        """
    )
    done = subprocess.run([sys.executable, "-I", "-c", code, ":".join(paths), str(MINI), ",".join(sorted(NETWORK_MODULES))], capture_output=True, text=True,
                          timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-800:]
    assert done.stdout.strip().endswith("NEW_NETWORK_MODULES="), done.stdout
