"""No test and no module of the package reaches the network, reads the environment or starts a process."""
import ast
import os
import socket
import sys
from pathlib import Path

import genoarch_intake_ext
import pytest

PACKAGE_DIR = Path(genoarch_intake_ext.__file__).resolve().parent
MODULES = sorted(PACKAGE_DIR.glob("*.py"))
NETWORK_LIBRARIES = {"socket", "urllib", "urllib3", "http", "httpx", "requests", "aiohttp", "ssl", "ftplib", "smtplib", "telnetlib", "xmlrpc", "websockets"}
PROCESS_LIBRARIES = {"subprocess", "multiprocessing"}


def test_the_conftest_refuses_outgoing_connections_and_name_lookups():
    with pytest.raises(OSError, match="refuse network access"):
        socket.create_connection(("192.0.2.1", 80), timeout=1)
    with pytest.raises(OSError, match="refuse network access"):
        socket.getaddrinfo("example.invalid", 80)
    with pytest.raises(OSError, match="refuse network access"):
        socket.socket().connect(("192.0.2.1", 80))


@pytest.mark.parametrize("path", MODULES, ids=lambda p: p.name)
def test_no_module_imports_a_network_or_process_library(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level == 0}
    assert not imported & (NETWORK_LIBRARIES | PROCESS_LIBRARIES)


@pytest.mark.parametrize("path", MODULES, ids=lambda p: p.name)
def test_no_module_reads_the_environment_or_the_clock(path):
    text = path.read_text(encoding="utf-8")
    for needle in ("os.environ", "getenv", "datetime.now", "datetime.today", "time.time(", "date.today", "GENOARCH_ALLOW_NETWORK"):
        assert needle not in text, (path.name, needle)


def test_importing_the_package_loads_no_network_module_that_the_import_of_its_dependencies_does_not_already_load():
    import subprocess  # the test starts a fresh interpreter; the package itself never does

    probe = (
        "import sys, importlib\n"
        "for name in sys.argv[1:]:\n    sys.path.insert(0, name)\n"
        "import genoarch_schema, genoarch_intake, genoarch_annotate\n"
        "before = set(sys.modules)\n"
        "import genoarch_intake_ext\n"
        "new = sorted(m for m in set(sys.modules) - before if m.split('.')[0] in {'socket', 'ssl', 'http', 'urllib', 'httpx', 'requests'})\n"
        "print(','.join(new))\n"
    )
    ours = (
        "genoarch_intake_ext", "genoarch_schema", "genoarch_intake", "genoarch_annotate", "genoarch_interop", "genoarch_prov", "genoarch_resources",
        "genoarch_gov", "genoarch_privacy", "genoarch_phenotyping", "genoarch_variants", "genoarch_reconcile", "genoarch_routing", "genoarch_dag", "core",
    )
    paths = [p for p in sys.path if p.endswith(ours)]
    env = {"PATH": os.environ.get("PATH", "")}
    done = subprocess.run([sys.executable, "-I", "-c", probe, *paths], capture_output=True, text=True, check=True, env=env, timeout=60)
    assert done.stdout.strip() == ""
