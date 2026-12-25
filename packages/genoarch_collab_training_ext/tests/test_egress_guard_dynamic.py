"""The no-egress guard also sees imports by a string, calls that start a process, import aliases, source that does not parse and input that is not text.

Finding VER24-IMP81-005. Every positive below is built from pieces, so no source file of this package holds a line that the guard would name.
"""

import re

import pytest
from genoarch_collab_training_ext import FORBIDDEN_IMPORTS, egress_findings

SHAPE = re.compile(r"^\S.* \(line \d+\)$")
SOCK = "soc" + "ket"

POSITIVES = {
    "import_module by a string": ('import importlib\nimportlib.import_module("soc" + "ket")\n', "importlib.import_module"),
    "import_module through an alias of the function": (f'from importlib import import_module as im\nim("{SOCK}")\n', "importlib.import_module"),
    "dunder import": (f'__import__("{SOCK}")\n', "__import__"),
    "os system": ('import os\nos.system("x")\n', "os.system"),
    "os popen": ('import os\nos.popen("x")\n', "os.popen"),
    "popen imported by name": ('from os import popen\npopen("x")\n', "os.popen"),
    "os exec family": ('import os\nos.execv("x", [])\n', "os.execv"),
    "os spawn family": ('import os\nos.spawnl(0, "x")\n', "os.spawnl"),
    "exec of a string": (f'exec("import {SOCK}")\n', "exec"),
    "eval of a string": ('eval("1 + 1")\n', "eval"),
    "exec through builtins": ('import builtins\nbuiltins.exec("x")\n', "exec"),
    "package alias then a request call": ('import urllib as u\nu.request.urlopen("x")\n', "urllib.request.urlopen"),
    "submodule alias then a call": ('from urllib import request as r\nr.urlopen("x")\n', "urllib.request.urlopen"),
    "pty": ("import pty\n", "pty"),
}


@pytest.mark.parametrize(("source", "name"), list(POSITIVES.values()), ids=list(POSITIVES))
def test_a_dynamic_import_a_process_call_or_an_alias_is_named(source, name):
    found = egress_findings(source)
    assert found, source
    assert any(item.startswith(name + " (line ") for item in found), found
    assert all(SHAPE.match(item) for item in found), found


@pytest.mark.parametrize(
    "source",
    [
        "import json\nfrom pathlib import Path\n",
        "import os\nos.getcwd()\nos.path.join('a', 'b')\n",
        "import importlib\nimportlib.resources\n",
        "def execute(cursor):\n    return cursor.execute('x')\n",
        "text = 'os.system and __import__ and eval( are only words here'\n# exec('x') in a comment\n",
        "import urllib.parse\nurllib.parse.quote('x')\n",
        "evaluate = 1\nexecutor = 2\n",
    ],
)
def test_names_that_only_look_alike_are_not_findings(source):
    assert egress_findings(source) == []


def test_source_that_does_not_parse_gives_a_finding_instead_of_an_exception():
    for source in ("def (:\n", "import os\nos.system(\n", "x = 1\x00\n"):
        found = egress_findings(source)
        assert found and all(isinstance(item, str) for item in found), source
        assert found == sorted(found)


@pytest.mark.parametrize("not_text", [None, 5, b"import json", ["import json"]])
def test_input_that_is_not_text_gives_a_finding_instead_of_an_exception(not_text):
    assert egress_findings(not_text)  # type: ignore[arg-type]


def test_the_lists_hold_the_new_entries_and_the_old_ones_stay():
    from genoarch_collab_training_ext import FORBIDDEN_CALLS

    assert {"pty", "socket", "subprocess", "urllib.request", "os.system"} <= FORBIDDEN_IMPORTS
    assert {"__import__", "eval", "exec", "importlib.import_module", "os.system", "os.popen"} <= FORBIDDEN_CALLS
    assert {"os.exec*", "os.spawn*"} <= FORBIDDEN_CALLS
