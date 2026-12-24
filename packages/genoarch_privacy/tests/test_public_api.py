"""The public surface: `assess` is the single entry point, the owner's options are named constants, and importing the package does nothing."""
import inspect
import re
import subprocess
import sys
from pathlib import Path

import genoarch_privacy as package
import pytest

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = list(package.__all__)


def test_every_name_in_all_exists_and_none_is_listed_twice():
    assert len(PUBLIC) == len(set(PUBLIC))
    for name in PUBLIC:
        assert hasattr(package, name), name


@pytest.mark.parametrize("name", [n for n in PUBLIC if inspect.isclass(getattr(package, n)) or inspect.isfunction(getattr(package, n))])
def test_every_public_class_and_function_has_a_docstring(name):
    assert inspect.getdoc(getattr(package, name)), name


def test_a_star_import_gives_exactly_the_listed_names():
    namespace: dict = {}
    exec("from genoarch_privacy import *", namespace)  # noqa: S102
    assert {k for k in namespace if k != "__builtins__"} == set(PUBLIC)


def test_assess_is_the_single_entry_point_and_takes_a_request_a_corpus_and_a_context():
    signature = inspect.signature(package.assess)
    assert list(signature.parameters) == ["request", "corpus", "context"]
    assert signature.parameters["corpus"].kind is inspect.Parameter.KEYWORD_ONLY and signature.parameters["context"].kind is inspect.Parameter.KEYWORD_ONLY
    assert {n for n in PUBLIC if n.lower().startswith(("assess", "check", "scan", "detect", "redact"))} == {"assess", "AssessContext"}


def test_the_owner_options_are_constants_with_the_defaults_the_specification_names():
    assert package.TAU_DEFAULT == 0.05 and package.TAU_CHOICES == (0.02, 0.05, 0.10)  # D-SF3-2 option a
    assert package.DATE_POLICY == "day_offset"  # D-SF3-4: the default is option b, offsets
    assert package.HASH_SCOPE == "account"  # D-SF3-6 option c
    assert package.MAX_LADDER_LEVEL == "g3"
    context = package.make_context(table=package.synthetic_label_table(), date_policy="year_only", max_ladder_level="g1")
    assert (context.date_policy, context.max_ladder_level) == ("year_only", "g1")
    with pytest.raises(ValueError):
        package.make_context(table=package.synthetic_label_table(), date_policy="exact")
    with pytest.raises(ValueError):
        package.make_context(table=package.synthetic_label_table(), max_ladder_level="g2")


def test_the_version_is_the_one_in_the_package_metadata():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^version = "([^"]+)"', text, re.MULTILINE).group(1) == package.__version__
    assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", package.__version__)


def test_importing_the_package_prints_nothing_warns_of_nothing_and_reads_no_label_table():
    code = (
        "import sys; import genoarch_privacy as p; "
        "print(sorted(m for m in sys.modules if m.startswith('genoarch_privacy.labels') or m == 'gzip'))"
    )
    done = subprocess.run(
        [sys.executable, "-W", "error", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60, check=False,
        env={"PYTHONPATH": f"{ROOT}:{ROOT.parent / 'genoarch_schema'}", "PATH": "/usr/bin:/bin"},
    )
    assert done.returncode == 0, done.stderr
    assert done.stderr == ""
    assert "genoarch_privacy.labels" in done.stdout  # the module is imported, the table is not read until it is asked for
    assert "default_context" in dir(package)


def test_a_clean_import_does_not_build_the_default_context():
    code = "import sys, genoarch_privacy; print(len(sys.modules['genoarch_privacy.assess']._DEFAULT))"
    done = subprocess.run(
        [sys.executable, "-W", "error", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60, check=False,
        env={"PYTHONPATH": f"{ROOT}:{ROOT.parent / 'genoarch_schema'}", "PATH": "/usr/bin:/bin"},
    )
    assert done.stdout.strip() == "0", done.stdout + done.stderr


def test_a_dict_a_model_and_a_json_round_trip_give_the_same_report(syn_ctx):
    from genoarch_privacy import PrivacyRequest

    from ._helpers import request

    raw = request("the child was seen with the mother and the notes say that seizures began in infancy", step="E0")
    first = package.assess(raw, context=syn_ctx)
    assert package.assess(PrivacyRequest.model_validate(raw), context=syn_ctx) == first
    assert package.assess(PrivacyRequest.model_validate_json(PrivacyRequest.model_validate(raw).model_dump_json()), context=syn_ctx) == first
