"""No e-mail address and no institutional proxy address in any tracked or new text file.

Both are personal or institutional identifiers that must not end up in a public repository, in a fixture, or in a log. A placeholder is
written ``name [at] example``, never as an address. Findings are reported as path and line only, so the failure message does not copy
the identifier. The detectors are built so that this file does not match itself.
"""
from __future__ import annotations

import re

from guard_support import text_files

# local part, at sign, dotted domain that ends in a letters-only label (so "action@v4.1.0" and "pkg@1.2.3" are not addresses)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")
# The product name of the proxy is built from two fragments, so that a plain text scan of the tree finds no spelling of it (INT01, as FIX03 did).
INSTITUTIONAL_PROXY = re.compile(r"(?:[A-Za-z0-9-]+\.)*idm\.oclc\.org|https?://[^\s)\"']*" + "ez" + "proxy", re.I)


def locations(pattern: re.Pattern[str], files: list[tuple[str, str]]) -> list[str]:
    found = []
    for rel, text in files:
        for number, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                found.append(f"{rel}:{number}")
    return found


def test_no_email_address_in_any_tracked_or_new_text_file():
    assert locations(EMAIL, text_files()) == []


def test_no_institutional_proxy_address_in_any_tracked_or_new_text_file():
    assert locations(INSTITUTIONAL_PROXY, text_files()) == []


def test_the_email_detector_finds_addresses_and_leaves_code_alone():
    at = "@"
    for address in ("person" + at + "example.org", "first.last+tag" + at + "mail.example.co.uk", "a_b" + at + "x-y.example.com"):
        assert EMAIL.search(f"contact {address} for details"), address
    pinned = "x" + at + "11d5960a326750d5838078e36cf38b85af677262 # v4"
    for text in ("@ilkimaydar", "uses: actions/checkout" + at + "v4.1.0 # tag", "pkg" + at + "1.2.3", "user" + at + "localhost", "@pytest.mark.parametrize",
                 "@types/node", "git+https://example.org/x.git" + at + "main", "name [at] example.org", pinned):
        assert not EMAIL.search(text), text


def test_the_proxy_detector_finds_the_institutional_host_and_proxy_urls():
    host = "library" + "." + "idm" + ".oclc" + ".org"
    for text in (host, f"https://{host}/login?url=x", "see http://" + "ez" + "proxy" + ".example.edu/login", "HTTPS://LIB." + host.upper()):
        assert INSTITUTIONAL_PROXY.search(text), text
    for text in ("https://doi.org/10.1000/xyz", "a proxy is a server", "oclc is a library cooperative"):
        assert not INSTITUTIONAL_PROXY.search(text), text


def test_locations_report_only_path_and_line():
    at = "@"
    files = [("docs/a.md", "ok\ncontact person" + at + "example.org\n"), ("b.txt", "nothing")]
    assert locations(EMAIL, files) == ["docs/a.md:2"]
