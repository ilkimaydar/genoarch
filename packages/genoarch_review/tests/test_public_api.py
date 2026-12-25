"""The public surface is stable and documented, and no file of the package holds an address, a credential or a proxy host (patterns built from fragments)."""

import re
from pathlib import Path

import genoarch_review

from ._helpers import PACKAGE_DIR

README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
TEXT_SUFFIXES = {".py", ".md", ".json", ".txt", ".toml", ".tsv"}


def package_files():
    return [
        p
        for p in sorted(PACKAGE_DIR.rglob("*"))
        if p.is_file() and p.suffix in TEXT_SUFFIXES and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts
    ]


def test_every_public_name_resolves_and_has_no_duplicate():
    assert len(set(genoarch_review.__all__)) == len(genoarch_review.__all__)
    for name in genoarch_review.__all__:
        assert hasattr(genoarch_review, name), name


def test_every_public_name_is_in_the_readme_except_the_version():
    missing = [n for n in genoarch_review.__all__ if n != "__version__" and n not in README]
    assert missing == []


def test_the_readme_carries_the_scope_line_the_shim_table_and_the_owner_decisions():
    for needle in (
        "Research use only",
        "Integration shims",
        "integration shim",
        "D-SL08-1",
        "D-SL08-7",
        "RECOMMENDED_DEFAULT_OWNER_HAS_NOT_DECIDED",
        "SYNTHETIC, not a real person",
        "Not verified",
        "What this does not do",
    ):
        assert needle in README, needle


def test_the_version_matches_the_project_file():
    pyproject = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{genoarch_review.__version__}"' in pyproject and 'name = "genoarch-review"' in pyproject


def test_no_file_holds_an_address_a_credential_a_proxy_host_or_a_long_hex_value_beside_a_secret_looking_name():
    at, dot = chr(64), chr(46)
    email = re.compile(r"[A-Za-z0-9._%+-]+" + at + r"[A-Za-z0-9-]+" + re.escape(dot) + r"[A-Za-z]{2,}")
    prefixes = re.compile(
        "|".join(["gh" + "p_[A-Za-z0-9]{20}", "sk" + "-[A-Za-z0-9]{20}", "xox" + "[bap]-", "AK" + "IA[0-9A-Z]{12}", "AI" + "za[0-9A-Za-z_-]{20}"])
    )
    hosts_re = re.compile("ez" + "proxy|proxy" + re.escape(dot) + "|mail" + "to:", re.IGNORECASE)
    names = "|".join(["api", "key", "secret", "tok" + "en", "pass" + "word", "auth", "credential", "access"])
    secret_hex = re.compile(r"(?i)(" + names + r")[a-z_]*[\"']?\s*[:=]\s*[\"'][0-9a-f]{32,}[\"']")
    allowed_example_hosts = {"example.invalid", "noreply" + at + "invalid"}
    for path in package_files():
        text = path.read_text(encoding="utf-8")
        for match in email.finditer(text):
            assert any(host in match.group(0) for host in allowed_example_hosts), (path.name, match.group(0))
        assert not prefixes.search(text), path.name
        assert not hosts_re.search(text), path.name
        assert not secret_hex.search(text), path.name


def test_the_package_has_no_files_outside_its_own_folder_and_no_stray_artifacts():
    names = {p.name for p in PACKAGE_DIR.rglob("*") if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts}
    assert not {n for n in names if n.endswith((".pyc", ".sqlite", ".db", ".log", ".bundle", ".key", ".pem"))}
    assert Path(PACKAGE_DIR, "genoarch_review", "__init__.py").exists()


def test_every_refusal_code_a_module_returns_is_in_a_published_list():
    from genoarch_review import OUTCOME_CODES
    from genoarch_review.vocab import OTHER_OUTCOME_CODES

    known = set(OUTCOME_CODES) | set(OTHER_OUTCOME_CODES)
    pattern = re.compile(r"""(?:Outcome\(\s*False,\s*|_refuse\(\s*|_fail\(\s*|_no\(\s*)["']([A-Z][A-Z0-9_]{3,})["']""")
    used = {m.group(1) for path in (PACKAGE_DIR / "genoarch_review").glob("*.py") for m in pattern.finditer(path.read_text(encoding="utf-8"))}
    assert used and used <= known, sorted(used - known)
    assert len(set(OTHER_OUTCOME_CODES)) == len(OTHER_OUTCOME_CODES) and not set(OTHER_OUTCOME_CODES) & set(OUTCOME_CODES)
