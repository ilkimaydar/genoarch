#!/usr/bin/env python3
"""Check a commit message before it is committed (commit-msg hook) or before it is pushed (by hand or in CI).

Usage: python scripts/check_commit_message.py [--label NAME] <message-file | ->

The message is read from the file, or from standard input when the argument is a dash. Exit status 0: the message is clean. 1: it holds at
least one problem. 2: the file cannot be read or the arguments are wrong. Each problem is reported as "<name>:<line>: <class>" on standard
error; the text that matched is never printed, so a terminal or a CI log does not spread it.

Classes
  session           a link to a coding-tool session, a trailer line that carries a session link or id, or an id shaped like one
  tool-attribution  a co-author, generated-by or assisted-by line that names an AI coding tool or its vendor, or a trailer whose key is
                    such a name
  email-address     an e-mail address, written plainly or with its at sign in web-address form
  proxy-host        a library-proxy host name or the product name of such a proxy
  token             an API key or access token (a known prefix followed by sixteen or more key characters)

History that is already public is not rewritten; the check is for new commits. It reads every line of the message, comment lines
included (git keeps them when the message comes from the command line), and stops at git's scissors line, below which "git commit -v"
puts the diff. A model's part in a change is stated in the pull request, as the README does, not in a trailer.

Every pattern is assembled from fragments, so that this file does not spell a string that a plain text scan of the tree looks for.
It uses the standard library only and makes no network request.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def _j(*parts: str) -> str:
    """Join fragments (see the module docstring)."""
    return "".join(parts)


# Names of AI coding tools and their vendors, in fragments.
_TOOL_NAMES = [("cl", "aude"), ("anthro", "pic"), ("co", "pilot"), ("chat", "gpt"), ("open", "ai"), ("co", "dex"), ("gem", "ini"),
               ("cur", "sor"), ("ai", "der"), ("wind", "surf")]
_TOOLS = "|".join(_j(*p) for p in _TOOL_NAMES)
_SESS = _j("ses", "sion")

# session: a link with the word anywhere in it (host, path or query); a trailer-shaped line (one word, a colon, a value) whose key holds the
# word; an id shaped like the word, an underscore and a run of letters and digits that holds a digit.
SESS_LINK = re.compile(_j(r"https?://\S*", _SESS), re.I)
SESS_TRAILER = re.compile(_j(r"^\s*[A-Za-z0-9_-]*", _SESS, r"[A-Za-z0-9_-]*\s*:\s*\S"), re.I)
SESS_ID = re.compile(_j(r"\b", _SESS, r"_(?=[A-Za-z]*\d)[A-Za-z0-9]{8,}"), re.I)

# tool-attribution: a line that begins with a "<verb> by" or "<verb> with" key (a trailer, or the boilerplate sentence) and names a tool;
# or a trailer whose key is a tool name followed by a hyphenated suffix.
_VERBS = r"(?:co-?authored|generated|assisted|authored|created|written|drafted|made)"
TOOL_ATTRIBUTION = re.compile(_j(r"^\W*", _VERBS, r"[- ]?(?:by|with)\b[^\n]*\b(?:", _TOOLS, r")\b"), re.I)
TOOL_KEY = re.compile(_j(r"^\s*(?:", _TOOLS, r")-[A-Za-z0-9_-]+\s*:\s*\S"), re.I)

# email-address: the standard shape, with the at sign plain or percent-encoded (a logged request URL carries the second form).
EMAIL = re.compile(_j(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9][A-Za-z0-9._%+-]*(?:", "@", "|", "%", "40", r")[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"))

# proxy-host: the product name, the host family of the institution's proxy, or a URL with the generic proxy label inside its host.
_EZ = _j("ez", "pro", "xy")
_IDM = _j("idm", r"\.", "oc", "lc")
PROXY = re.compile(_j(_EZ, "|", _IDM, r"|https?://[^\s)\"']*\.", "pro", r"xy\."), re.I)

# token: the prefixes of the repository's own scanner plus the other common ones, followed by sixteen or more key characters.
_TOKEN_PREFIXES = [("hf", "_"), ("gh", "p_"), ("gh", "o_"), ("gh", "u_"), ("gh", "s_"), ("gh", "r_"), ("github", "_pat_"), ("s", "k-"), ("AI", "za")]
TOKEN = re.compile(_j(r"(?<![A-Za-z0-9])(?:", "|".join(_j(*p) for p in _TOKEN_PREFIXES), r")[A-Za-z0-9_-]{16,}|\b", "AK", "IA", r"[0-9A-Z]{16}\b"))

SCISSORS = re.compile(r"^#\s*-{8,}\s*>8\s*-{8,}\s*$")
CLASSES = (
    ("session", (SESS_LINK, SESS_TRAILER, SESS_ID)),
    ("tool-attribution", (TOOL_ATTRIBUTION, TOOL_KEY)),
    ("email-address", (EMAIL,)),
    ("proxy-host", (PROXY,)),
    ("token", (TOKEN,)),
)


def check(text: str) -> list[tuple[int, str]]:
    """Problems of a message as (line number, class), one entry per line and class, in line order. The text that matched is not returned."""
    problems: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if SCISSORS.match(line):
            break
        for name, patterns in CLASSES:
            if any(p.search(line) for p in patterns):
                problems.append((number, name))
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("message", help="path of the message file, or - for standard input")
    ap.add_argument("--label", help="name printed before each reported line (default: the path, or 'standard input')")
    args = ap.parse_args(argv)
    try:
        raw = sys.stdin.buffer.read() if args.message == "-" else Path(args.message).read_bytes()
    except OSError as exc:
        print(f"check_commit_message: cannot read the message ({exc.strerror or type(exc).__name__})", file=sys.stderr)
        return 2
    problems = check(raw.decode("utf-8", errors="replace"))
    label = args.label or ("standard input" if args.message == "-" else args.message)
    for number, name in problems:
        print(f"{label}:{number}: {name}", file=sys.stderr)
    if problems:
        lines = len({n for n, _ in problems})
        print(f"check_commit_message: {len(problems)} problem(s) on {lines} line(s); the text is not shown. See CONTRIBUTING.md, Commit messages.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
