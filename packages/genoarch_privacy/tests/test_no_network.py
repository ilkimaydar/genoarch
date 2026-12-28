"""No network, no model download, no extra dependency.

The checks here are static (what the package imports and names) and dynamic (a request, a context and a corpus are built and used while every
connection attempt is counted and refused). The detectors are rules, dictionaries and a table built from the repository's own index: no statistical
model is loaded, so `resources.ner` is `off`.
"""
import ast
import socket
import sys
import urllib.request
from pathlib import Path

import pytest
from genoarch_privacy import assess, default_context, load_fixture_corpus, make_context, synthetic_label_table

from ._helpers import EXAMPLE_NAMES, load_example, phenopacket_fields, request

CODE = Path(__file__).resolve().parent.parent / "genoarch_privacy"
FILES = sorted(p for p in CODE.rglob("*.py") if "__pycache__" not in p.parts)
ALLOWED_OUTSIDE_THE_STANDARD_LIBRARY = {"pydantic", "genoarch_schema", "genoarch_privacy"}
NETWORK_MODULES = {
    "socket", "ssl", "http", "urllib", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc", "socketserver", "asyncio", "requests", "httpx",
    "aiohttp", "urllib3", "websocket", "websockets", "grpc", "boto3", "paramiko",
}
MODEL_MODULES = {
    "transformers", "torch", "tensorflow", "spacy", "nltk", "presidio_analyzer", "presidio_anonymizer", "flair", "huggingface_hub", "onnxruntime",
    "sklearn", "numpy", "scipy", "pandas", "gensim", "sentence_transformers", "stanza", "openai", "anthropic",
}
DOWNLOAD_WORDS = ("from_pretrained", "snapshot_download", "hf_hub_download", "urlretrieve", "urlopen", "requests.get", "pip install", "load_model(")


def imported_roots(path):
    roots = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_a_module_imports_the_standard_library_pydantic_and_the_sibling_schema_package_only(path):
    outside = {r for r in imported_roots(path) if r not in sys.stdlib_module_names and r not in ALLOWED_OUTSIDE_THE_STANDARD_LIBRARY and r != "__future__"}
    assert outside == set(), f"{path.name} imports {sorted(outside)}"


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_a_module_imports_nothing_that_talks_to_a_network_and_loads_no_model_library(path):
    roots = imported_roots(path)
    assert roots & NETWORK_MODULES == set(), f"{path.name}: {sorted(roots & NETWORK_MODULES)}"
    assert roots & MODEL_MODULES == set(), f"{path.name}: {sorted(roots & MODEL_MODULES)}"


def test_no_module_names_a_download_call():
    for path in FILES:
        text = path.read_text(encoding="utf-8")
        for word in DOWNLOAD_WORDS:
            assert word not in text, f"{path.name} mentions {word}"


def test_the_runtime_dependencies_are_pydantic_and_the_schema_package_only():
    text = (CODE.parent / "pyproject.toml").read_text(encoding="utf-8")
    line = next(x for x in text.splitlines() if x.startswith("dependencies"))
    assert "pydantic" in line and "requests" not in line and "httpx" not in line and "torch" not in line and "transformers" not in line


# --- the guard of this test suite ---------------------------------------------------------------------------------------------------------------------


def test_the_suite_refuses_a_connection_a_name_lookup_and_a_url_open():
    with pytest.raises(OSError):
        socket.create_connection(("example.org", 80), timeout=1)
    with pytest.raises(OSError):
        socket.getaddrinfo("example.org", 80)
    with pytest.raises(OSError):
        urllib.request.urlopen("http://example.org/", timeout=1)  # noqa: S310
    with pytest.raises(OSError):
        socket.socket().connect(("192.0.2.1", 80))


def test_building_contexts_corpora_and_assessing_requests_makes_no_connection_attempt(monkeypatch):
    attempts = []

    def count(*args, **kwargs):
        attempts.append(args)
        raise OSError("counted and refused")

    targets = ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo"), (socket, "gethostbyname"))
    for owner, name in targets:
        monkeypatch.setattr(owner, name, count)
    ctx = make_context(table=synthetic_label_table())
    corpus = load_fixture_corpus()
    for name in EXAMPLE_NAMES:
        assess(load_example(name)["request"], corpus=corpus, context=ctx)
    assess(request("the child was seen with the mother", step="E3", payload="hpo", fields=phenopacket_fields(sex=None)), corpus=corpus, context=ctx)
    assess(request("the child was seen with the mother", step="E0"), context=default_context())
    assert attempts == []


def test_no_statistical_model_is_loaded_and_the_report_says_so():
    ctx = make_context(table=synthetic_label_table())
    report = assess(request("the child was seen with the mother", step="E0"), context=ctx)
    assert report.resources.ner == "off"
    spans = assess(request("pat testcase, dr Smith, 555-0100", step="E0"), context=ctx).spans
    assert spans and {s.detector for s in spans} <= {"rule", "dict"}
    assert not any(name.split(".")[0] in MODEL_MODULES for name in sys.modules if name.startswith("genoarch_privacy"))
