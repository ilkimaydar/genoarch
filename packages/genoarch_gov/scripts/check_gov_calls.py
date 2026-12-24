#!/usr/bin/env python3
"""Egress-call guard: find outbound network calls in functions that do not call the governance gate.

This is the "CI grep for outbound calls without gov.check" half of SF1 section 10 task 4 (ENG-122); wiring the gate into the stages is not part of it.

    python check_gov_calls.py [--json] [--exclude GLOB] [--gate-call NAME] [--gated-decorator NAME] [--also-flag NAME] PATH [PATH ...]

It parses every `.py` file under the paths with `ast` (nothing is imported or run), resolves import aliases, and reports each call that can
leave the process (httpx, requests, urllib, urllib3, aiohttp, http.client, socket, ftplib, smtplib, and subprocess or os.system with a URL or a
network command in the literal arguments) unless the same function has already called `gov.check(...)` and used its result.

Codes:  GG001 outbound call with no gate call before it in the same function     GG002 outbound call at module or class level
        GG003 allow comment without a reason                                      GG004 file that cannot be parsed (the guard fails closed)

Allow comment (the only way to silence a finding, and it must say why):

    # gov-guard: allow <reason in a few words>

It applies to an outbound call when it is on a line the call spans, on a comment-only line directly above the call, or on the `def` line (or a
comment-only line directly above the decorators or `def`) of the enclosing function, where it covers the whole function body. Every use is
listed in the output (and in `--json`), so a reviewer can read them all.

Exit status: 0 when clean, 1 when there are findings, 2 on a usage error. Output is sorted and deterministic. Python 3.10 compatible, standard library only.

This is a lint, not a security boundary. Its blind spots are listed in the package README (calls through instances, libraries not on the list, computed
names, control flow, helpers that call on behalf of a gated function).
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import io
import json
import os
import re
import sys
import tokenize
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Sequence

HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options", "request", "stream")
OUTBOUND_CALLS: frozenset[str] = frozenset(
    {f"{lib}.{method}" for lib in ("httpx", "requests") for method in HTTP_METHODS}
    | {
        "httpx.Client", "httpx.AsyncClient", "requests.Session", "requests.sessions.Session",
        "urllib.request.urlopen", "urllib.request.urlretrieve", "urllib.request.build_opener",
        "urllib3.PoolManager", "urllib3.HTTPConnectionPool", "urllib3.HTTPSConnectionPool", "urllib3.connection_from_url", "urllib3.request",
        "aiohttp.ClientSession", "aiohttp.request",
        "http.client.HTTPConnection", "http.client.HTTPSConnection",
        "socket.socket", "socket.create_connection", "socket.getaddrinfo", "socket.gethostbyname",
        "ftplib.FTP", "ftplib.FTP_TLS", "smtplib.SMTP", "smtplib.SMTP_SSL", "telnetlib.Telnet", "xmlrpc.client.ServerProxy",
    }
)
SUBPROCESS_CALLS: frozenset[str] = frozenset(
    {f"subprocess.{name}" for name in ("run", "call", "check_call", "check_output", "Popen", "getoutput", "getstatusoutput")}
    | {"os.system", "os.popen", "asyncio.create_subprocess_exec", "asyncio.create_subprocess_shell"}
)
NETWORK_COMMANDS: frozenset[str] = frozenset({"curl", "wget", "nc", "ncat", "netcat", "telnet", "ssh", "scp", "sftp", "ftp", "rsync"})
NETWORK_MODULES: frozenset[str] = frozenset({"httpx", "requests", "urllib3", "aiohttp", "socket", "ftplib", "smtplib", "telnetlib"})
DYNAMIC_IMPORTS: frozenset[str] = frozenset({"importlib.import_module", "__import__"})
DEFAULT_GATE_CALLS: tuple[str, ...] = ("gov.check", "genoarch_gov.check", "genoarch_gov.gate.check")
SKIP_DIRS: frozenset[str] = frozenset(
    {"__pycache__", ".git", ".hg", ".svn", "venv", ".venv", "node_modules", "build", "dist", ".tox", ".mypy_cache", ".ruff_cache"}
)
URL_RE = re.compile(r"\b(?:https?|ftps?|sftp|ssh|wss?)://", re.IGNORECASE)
ALLOW_RE = re.compile(r"#\s*gov-guard:\s*allow\b(?P<rest>.*)$")
CODES: dict[str, str] = {
    "GG001": "outbound call with no gate call before it in the same function",
    "GG002": "outbound call at module or class level, where no gate call can come first",
    "GG003": "allow comment without a reason",
    "GG004": "file could not be parsed",
}


@dataclass(frozen=True, order=True)
class Finding:
    path: str
    line: int
    col: int
    code: str
    message: str
    reason: str = ""  # for an allowed call: the reason written in the comment

    def as_dict(self) -> dict[str, object]:
        data: dict[str, object] = {"code": self.code, "col": self.col, "line": self.line, "message": self.message, "path": self.path}
        if self.reason:
            data["reason"] = self.reason
        return data

    def render(self) -> str:
        suffix = "  [allowed: %s]" % self.reason if self.reason else ""
        return "%s:%d:%d: %s %s%s" % (self.path, self.line, self.col, self.code, self.message, suffix)


@dataclass(frozen=True)
class Config:
    gate_calls: tuple[str, ...] = DEFAULT_GATE_CALLS
    gated_decorators: tuple[str, ...] = ()
    also_flag: tuple[str, ...] = ()


@dataclass
class ScanResult:
    findings: list[Finding]
    allowed: list[Finding]
    files: int = 0


def _dotted(node: ast.AST) -> Optional[str]:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return base + "." + node.attr if base else None
    return None


def _aliases(tree: ast.AST) -> dict[str, str]:
    """Local name -> dotted target for every import in the file (module-wide; shadowing is a known blind spot)."""
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                if item.asname:
                    names[item.asname] = item.name
                else:
                    top = item.name.split(".")[0]
                    names[top] = top
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            for item in node.names:
                if item.name != "*":
                    names[item.asname or item.name] = node.module + "." + item.name
    return names


def _resolve(raw: Optional[str], aliases: dict[str, str]) -> Optional[str]:
    if not raw:
        return None
    head, _, tail = raw.partition(".")
    target = aliases.get(head)
    if target is None:
        return raw
    return target + ("." + tail if tail else "")


def _string_parts(node: ast.AST) -> list[str]:
    return [item.value for item in ast.walk(node) if isinstance(item, ast.Constant) and isinstance(item.value, str)]


def _command_reaches_network(call: ast.Call) -> bool:
    """True when the literal arguments of a subprocess-style call hold a URL or start with a network command."""
    targets: list[ast.AST] = list(call.args[:1]) + [kw.value for kw in call.keywords if kw.arg == "args"]
    for target in targets:
        parts = _string_parts(target)
        if any(URL_RE.search(part) for part in parts):
            return True
        first = parts[0] if parts else ""
        words = first.split()
        if words and os.path.basename(words[0]) in NETWORK_COMMANDS:
            return True
    return False


def _comments(text: str) -> list[tuple[int, str, bool]]:
    """(line, comment text, comment-only line) for every comment token. A file that cannot be tokenised gives none (it fails to parse anyway)."""
    found: list[tuple[int, str, bool]] = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.COMMENT:
                found.append((token.start[0], token.string, token.line[: token.start[1]].strip() == ""))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return []
    return found


def _is_discarded(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    parent = parents.get(node)
    while isinstance(parent, ast.Await):
        node, parent = parent, parents.get(parent)
    return isinstance(parent, ast.Expr)


def scan_source(text: str, path: str = "<source>", config: Optional[Config] = None) -> ScanResult:
    """Scan one file's text. Never raises for bad source: a file that does not parse is a GG004 finding."""
    cfg = config or Config()
    try:
        tree = ast.parse(text, filename=path)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        message = "%s: %s" % (CODES["GG004"], type(exc).__name__)
        return ScanResult([Finding(path, int(getattr(exc, "lineno", None) or 1), 1, "GG004", message)], [], 1)
    aliases = _aliases(tree)
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    allow_lines: dict[int, str] = {}
    standalone: set[int] = set()
    findings: list[Finding] = []
    for line, comment, alone in _comments(text):
        match = ALLOW_RE.search(comment)
        if not match:
            continue
        reason = match.group("rest").strip(" \t-:\u2013\u2014")
        if len(reason) < 3:
            findings.append(Finding(path, line, 1, "GG003", CODES["GG003"]))
            continue
        allow_lines[line] = reason
        if alone:
            standalone.add(line)

    gate_names = set(cfg.gate_calls)
    flagged = OUTBOUND_CALLS | set(cfg.also_flag)
    gates: dict[ast.AST, list[ast.Call]] = {}
    discarded: set[ast.AST] = set()  # scopes that hold a gate call whose result is thrown away
    outbound: list[tuple[ast.Call, ast.AST, str]] = []

    def scope_of(node: ast.AST) -> ast.AST:
        current = parents.get(node)
        while current is not None and not isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.Module, ast.ClassDef)):
            current = parents.get(current)
        return current if current is not None else tree

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        raw = _dotted(node.func)
        resolved = _resolve(raw, aliases)
        scope = scope_of(node)
        if raw in gate_names or resolved in gate_names:
            if _is_discarded(node, parents):
                discarded.add(scope)
            else:
                gates.setdefault(scope, []).append(node)
            continue
        label: Optional[str] = None
        if resolved in flagged:
            label = str(resolved)
        elif resolved in SUBPROCESS_CALLS and _command_reaches_network(node):
            label = str(resolved) + " with a URL or network command"
        elif resolved in DYNAMIC_IMPORTS and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            if node.args[0].value.split(".")[0] in NETWORK_MODULES:
                label = str(resolved) + " of " + node.args[0].value
        if label is not None:
            outbound.append((node, scope, label))

    def decorated_as_gated(scope: ast.AST) -> bool:
        if not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return False
        for decorator in scope.decorator_list:
            base = decorator.func if isinstance(decorator, ast.Call) else decorator
            name = _dotted(base)
            if name in cfg.gated_decorators or _resolve(name, aliases) in cfg.gated_decorators:
                return True
        return False

    def allow_reason(call: ast.Call, scope: ast.AST) -> Optional[str]:
        end = getattr(call, "end_lineno", call.lineno) or call.lineno
        for line in range(call.lineno, end + 1):
            if line in allow_lines:
                return allow_lines[line]
        if (call.lineno - 1) in standalone:
            return allow_lines[call.lineno - 1]
        if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)):
            first = min([scope.lineno] + [d.lineno for d in scope.decorator_list])
            for line in (scope.lineno, first - 1):
                if line in allow_lines and (line == scope.lineno or line in standalone):
                    return allow_lines[line]
        return None

    allowed: list[Finding] = []
    for call, scope, label in outbound:
        position = (call.lineno, call.col_offset)
        reason = allow_reason(call, scope)
        in_function = isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
        if reason is not None:
            allowed.append(Finding(path, call.lineno, call.col_offset + 1, "GG001" if in_function else "GG002", "outbound call %s" % label, reason))
            continue
        if not in_function:
            findings.append(Finding(path, call.lineno, call.col_offset + 1, "GG002", "%s: %s" % (CODES["GG002"], label)))
            continue
        if decorated_as_gated(scope):
            continue
        before = [g for g in gates.get(scope, []) if (g.lineno, g.col_offset) <= position]
        if before:
            continue
        note = " (a gate call is there but its result is discarded)" if scope in discarded else ""
        findings.append(Finding(path, call.lineno, call.col_offset + 1, "GG001", "%s: %s%s" % (CODES["GG001"], label, note)))
    return ScanResult(sorted(findings), sorted(allowed), 1)


def _python_files(paths: Iterable[str], excludes: Sequence[str]) -> list[Path]:
    found: set[Path] = set()
    for item in paths:
        root = Path(item)
        if root.is_file():
            found.add(root)
            continue
        for current, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                if name.endswith(".py"):
                    found.add(Path(current) / name)
    kept = [p for p in found if not any(fnmatch.fnmatch(p.as_posix(), pattern) for pattern in excludes)]
    return sorted(kept, key=lambda p: p.as_posix())


def scan_paths(paths: Sequence[str], config: Optional[Config] = None, excludes: Sequence[str] = ()) -> ScanResult:
    total = ScanResult([], [], 0)
    for file in _python_files(paths, excludes):
        try:
            text = file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            total.findings.append(Finding(file.as_posix(), 1, 1, "GG004", "%s: %s" % (CODES["GG004"], type(exc).__name__)))
            total.files += 1
            continue
        result = scan_source(text, file.as_posix(), config)
        total.findings.extend(result.findings)
        total.allowed.extend(result.allowed)
        total.files += 1
    total.findings.sort()
    total.allowed.sort()
    return total


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="check_gov_calls.py", description="Find outbound calls in functions that do not call gov.check.")
    parser.add_argument("paths", nargs="+", help="files or directories to scan")
    parser.add_argument("--json", action="store_true", help="print one JSON object instead of text")
    parser.add_argument("--exclude", action="append", default=[], metavar="GLOB", help="skip files whose path matches this pattern (repeatable)")
    parser.add_argument("--gate-call", action="append", default=[], metavar="NAME", help="another dotted name that counts as the gate call (repeatable)")
    parser.add_argument("--gated-decorator", action="append", default=[], metavar="NAME", help="a decorator that calls the gate for the function (repeatable)")
    parser.add_argument("--also-flag", action="append", default=[], metavar="NAME", help="another dotted call name to treat as outbound (repeatable)")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code not in (0, None) else 0
    missing = [p for p in args.paths if not Path(p).exists()]
    if missing:
        print("check_gov_calls: no such path: %s" % ", ".join(sorted(missing)), file=sys.stderr)
        return 2
    config = Config(DEFAULT_GATE_CALLS + tuple(args.gate_call), tuple(args.gated_decorator), tuple(args.also_flag))
    result = scan_paths(args.paths, config, args.exclude)
    if args.json:
        payload = {
            "allowed": [f.as_dict() for f in result.allowed], "files_scanned": result.files, "violations": [f.as_dict() for f in result.findings],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        for finding in result.findings:
            print(finding.render())
        for finding in result.allowed:
            print(finding.render())
        print("%d file(s) scanned, %d finding(s), %d allowed by comment" % (result.files, len(result.findings), len(result.allowed)))
    return 1 if result.findings else 0


if __name__ == "__main__":
    sys.exit(main())
