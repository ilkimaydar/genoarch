"""Credential-shaped string scanner for the guard tests and for the security workflow draft. Standard library only.

Command line, from the repository root:

    python tests/guards/secret_scan.py --tree                    every tracked and new file, minus tests/guards/secret_allowlist.txt
    python tests/guards/secret_scan.py --history                 every line added anywhere in the git history of this clone
    python tests/guards/secret_scan.py --history --range A..B    the same for one range of commits

Exit status 0: nothing found. 1: findings. 2: a usage or allowlist error.

A finding is printed as ``path:line: rule: first four characters, length, fingerprint``. The value is never printed whole, so the log
of a failed run is not a second leak. The fingerprint is the first 16 hex digits of the SHA-256 of the matched text; an allowlist
line names it (see test_guard_secrets.py).

Detected: known token prefixes, private key blocks, JSON web tokens, URLs that carry a password, quoted values assigned to
secret-named variables, and long base64-like strings with high Shannon entropy. Hexadecimal digests (at most 4 bits per character)
and UUIDs are not treated as secrets. Detection is by pattern and by heuristic: a new token format needs a new rule, and the formats
here are written from general knowledge of them, not read from each provider's current documentation (UNVERIFIED).
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import math
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from guard_support import ROOT, read_text_file, repo_files

HERE = Path(__file__).resolve().parent
ALLOWLIST = HERE / "secret_allowlist.txt"

# Rules whose pattern alone is enough: (name, regex). The whole match is the fingerprinted text.
PREFIX_RULES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (name, re.compile(pattern))
    for name, pattern in (
        ("github-token", r"\bgh[pousr]_[A-Za-z0-9]{36,255}\b"),
        ("github-fine-grained-token", r"\bgithub_pat_[A-Za-z0-9_]{50,255}\b"),
        ("huggingface-token", r"\bhf_[A-Za-z0-9]{30,}\b"),
        ("anthropic-key", r"\bsk-ant-[A-Za-z0-9_-]{20,}\b"),
        ("openai-style-key", r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{32,}\b"),
        ("aws-access-key-id", r"\b(?:AKIA|ASIA|AGPA|AIDA|AROA|ANPA)[0-9A-Z]{16}\b"),
        ("google-api-key", r"\bAIza[0-9A-Za-z_-]{35}\b"),
        ("slack-token", r"\bxox[abprs]-[0-9A-Za-z-]{10,}\b"),
        ("stripe-live-key", r"\b[rs]k_live_[0-9A-Za-z]{16,}\b"),
        ("gitlab-token", r"\bglpat-[A-Za-z0-9_-]{20,}\b"),
        ("npm-token", r"\bnpm_[A-Za-z0-9]{36}\b"),
        ("pypi-token", r"\bpypi-[A-Za-z0-9_-]{60,}\b"),
        ("private-key-block", r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY(?: BLOCK)?-----"),
        ("json-web-token", r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    )
)

URL_WITH_PASSWORD = re.compile(r"\b[a-z][a-z0-9+.-]{1,20}://[^\s:/@'\"<>]{1,64}:([^\s:/@'\"<>]{3,})@[^\s/'\"<>]+", re.I)
SECRET_NAME = r"(?:api[_-]?key|secret|token|passwd|password|passphrase|private[_-]?key|access[_-]?key|auth[_-]?key|credential)"
QUOTED_ASSIGNMENT = re.compile(rf"""\b[\w.-]*{SECRET_NAME}[\w.-]*["']?\s*[:=]\s*["']([^"'\s]{{16,}})["']""", re.I)
ENV_ASSIGNMENT = re.compile(rf"""^\s*(?:export\s+)?[A-Z][A-Z0-9_]*{SECRET_NAME.upper()}[A-Z0-9_]*\s*=\s*([^\s"'$#]{{16,}})\s*$""", re.M)
ENTROPY_MIN_LENGTH = 40
BASE64ISH = re.compile(rf"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{{{ENTROPY_MIN_LENGTH},}}={{0,2}}(?![A-Za-z0-9+/_=-])")
PLACEHOLDER_WORDS = ("your", "example", "placeholder", "changeme", "change-me", "xxxx", "****", "....", "redacted", "dummy", "sample", "fake",
                     "todo", "insert", "token_here", "token-here", "<", ">", "${", "{{", "%s", "$(", "environ", "getenv", "secrets.")

DUMMY_PASSWORDS = frozenset({"password", "pass", "passwd", "secret", "admin", "user", "username", "test", "root", "postgres", "guest", "genoarch",
                             "changeit", "letmein"})
ENTROPY_THRESHOLD = 4.5  # bits per character: 97 percent of random 40-character base64 strings pass (measured), a hex digest never exceeds 4.0
ASSIGNED_ENTROPY_THRESHOLD = 3.4


def shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    n = len(text)
    return -sum(count / n * math.log2(count / n) for count in Counter(text).values())


def is_placeholder(value: str) -> bool:
    low = value.lower()
    return any(word in low for word in PLACEHOLDER_WORDS) or len(set(value)) <= 3


@dataclass(frozen=True)
class Finding:
    rel: str
    line: int
    rule: str
    value: str = field(repr=False, compare=True)

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.value.encode("utf-8", "replace")).hexdigest()[:16]

    def redacted(self) -> str:
        return f"{self.value[:4]}... (length {len(self.value)}, fingerprint {self.fingerprint})"

    def __str__(self) -> str:
        return f"{self.rel}:{self.line}: {self.rule}: {self.redacted()}"


def _entropy_candidates(line: str) -> list[str]:
    found = []
    for match in BASE64ISH.finditer(line):
        token = match.group(0)
        if token.count("/") >= 3 or "//" in token:  # a path or a URL, not a key
            continue
        if not (re.search(r"[a-z]", token) and re.search(r"[A-Z]", token) and re.search(r"\d", token)):
            continue  # random keys mix all three; identifiers and words do not
        if shannon_entropy(token) >= ENTROPY_THRESHOLD:
            found.append(token)
    return found


def scan_line(line: str, rel: str, number: int) -> list[Finding]:
    """Findings in one line of text. A value found by a specific rule is not reported again by the entropy rule."""
    found: list[Finding] = []
    seen: set[str] = set()

    def add(rule: str, value: str) -> None:
        if value not in seen:
            seen.add(value)
            found.append(Finding(rel, number, rule, value))

    for name, pattern in PREFIX_RULES:
        for match in pattern.finditer(line):
            if name == "private-key-block" or not is_placeholder(match.group(0)):  # hf_xxxxxxxx in a document is a placeholder
                add(name, match.group(0))
    for match in URL_WITH_PASSWORD.finditer(line):
        if not is_placeholder(match.group(1)) and match.group(1).lower() not in DUMMY_PASSWORDS:
            add("url-with-password", match.group(0))
    for pattern, rule in ((QUOTED_ASSIGNMENT, "secret-assignment"), (ENV_ASSIGNMENT, "secret-assignment")):
        for match in pattern.finditer(line):
            value = match.group(1)
            if (not is_placeholder(value) and shannon_entropy(value) >= ASSIGNED_ENTROPY_THRESHOLD and re.search(r"[A-Za-z]", value)
                    and re.search(r"\d", value) and "/" not in value and ":" not in value):
                add(rule, value)
    for token in _entropy_candidates(line):
        if not any(token in value or value in token for value in seen):
            add("high-entropy-string", token)
    return found


def scan_text(text: str, rel: str) -> list[Finding]:
    found: list[Finding] = []
    for number, line in enumerate(text.splitlines(), 1):
        if len(line) > 4000:  # minified or embedded data: scan in slices so that nothing is skipped and nothing is quadratic
            for start in range(0, len(line), 3000):
                found += scan_line(line[start:start + 3500], rel, number)
        else:
            found += scan_line(line, rel, number)
    return found


def scan_files(paths: list[Path], root: Path = ROOT) -> list[Finding]:
    found: list[Finding] = []
    for path in paths:
        text = read_text_file(path)
        if text is not None:
            found += scan_text(text, path.relative_to(root).as_posix())
    return found


def scan_history(root: Path = ROOT, rev_range: str | None = None) -> list[Finding]:
    """Every added line of every commit (``git log -p``). The path in a finding carries the short commit id: ``file@abc1234``."""
    cmd = ["git", "-C", str(root), "log", "--no-color", "--no-ext-diff", "--no-textconv", "-p", "-U0", "--format=commit %H"]
    cmd += [rev_range] if rev_range else ["--all"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdout is not None
    found: list[Finding] = []
    seen: set[tuple[str, int, str, str]] = set()
    commit, current, number = "", None, 0
    for raw in proc.stdout:
        line = raw.decode("utf-8", "replace").rstrip("\n")
        if line.startswith("commit "):
            commit, current = line[7:15], None
        elif line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            match = re.match(r"@@ -\S+ \+(\d+)", line)
            number = int(match.group(1)) - 1 if match else 0
        elif line.startswith("+") and current is not None:
            number += 1
            for finding in scan_line(line[1:], f"{current}@{commit}", number):
                key = (current, finding.line, finding.rule, finding.fingerprint)
                if key not in seen:
                    seen.add(key)
                    found.append(finding)
    stderr = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError("git log failed: " + stderr.strip()[:300])
    return found


@dataclass(frozen=True)
class Allowed:
    pattern: str
    fingerprint: str
    reason: str

    def matches(self, finding: Finding) -> bool:
        path = finding.rel.split("@", 1)[0]
        return finding.fingerprint == self.fingerprint and fnmatch.fnmatchcase(path, self.pattern)


def load_allowlist(path: Path = ALLOWLIST) -> list[Allowed]:
    """Lines ``path glob | fingerprint | reason``; blank lines and lines starting with # are ignored. Raises ValueError on a bad line."""
    entries: list[Allowed] = []
    if not path.is_file():
        return entries
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = [part.strip() for part in line.split("|")]
        if len(parts) != 3 or not all(parts) or not re.fullmatch(r"[0-9a-f]{16}", parts[1]):
            raise ValueError(f"{path.name}:{number}: expected 'path glob | 16 hex digits | reason'")
        if parts[0].startswith("web/") or parts[0] in ("*", "**", "web/**"):
            raise ValueError(f"{path.name}:{number}: nothing under web/ may be allowed, and the path glob must name a file or folder")
        entries.append(Allowed(*parts))
    return entries


def apply_allowlist(findings: list[Finding], entries: list[Allowed]) -> tuple[list[Finding], list[Allowed]]:
    """(findings that remain, allowlist entries that matched nothing). Findings under web/ are never allowed."""
    used: set[Allowed] = set()
    remaining = []
    for finding in findings:
        if not finding.rel.startswith("web/"):
            hit = next((entry for entry in entries if entry.matches(finding)), None)
            if hit is not None:
                used.add(hit)
                continue
        remaining.append(finding)
    return remaining, [entry for entry in entries if entry not in used]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan for credential-shaped strings (output is redacted).")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--tree", action="store_true", help="scan tracked and new files")
    mode.add_argument("--history", action="store_true", help="scan every added line in the git history")
    parser.add_argument("--range", dest="rev_range", default=None, help="commit range for --history, for example origin/main..HEAD")
    parser.add_argument("--root", default=str(ROOT), help="repository root (default: the one holding this file)")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        entries = load_allowlist()
    except ValueError as error:
        print(f"allowlist error: {error}", file=sys.stderr)
        return 2
    findings = scan_files(repo_files(root), root) if args.tree else scan_history(root, args.rev_range)
    remaining, stale = apply_allowlist(findings, entries)
    for finding in remaining:
        print(finding)
    # The allowlist names paths of this repository, so a scan of another root (the CLI test scans a temporary folder) cannot judge it stale.
    check_stale = args.tree and root == ROOT
    if check_stale:
        for entry in stale:
            print(f"stale allowlist entry (matches nothing): {entry.pattern} | {entry.fingerprint}")
    print(f"{len(remaining)} finding(s) in {'the tree' if args.tree else 'the history'}; {len(findings) - len(remaining)} allowed")
    return 1 if remaining or (check_stale and stale) else 0


if __name__ == "__main__":
    sys.exit(main())
