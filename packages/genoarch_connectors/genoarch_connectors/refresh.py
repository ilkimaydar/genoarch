"""Fixture refresh: re-run the manifest's requests through a recording transport, print a diff against the committed fixtures, and
write only when asked.

The owner runs this where the network is open (Colab or a laptop), with GENOARCH_ALLOW_NETWORK=1. Nothing is written without
`--write`. A SYNTHETIC fixture is compared by shape (added, removed and retyped keys); a RECORDED one is compared by value as well. After
`--write`, a new RECORDED file supersedes the SYNTHETIC one with the same request key at load time; delete the synthetic file once you have
read the diff. The command-line wrapper is `scripts/refresh_fixtures.py`.
"""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping, Sequence, TextIO

from .errors import ConnectorError, FixtureFormatError, NetworkDisabledError, RequestBudgetExceededError
from .fixtures_io import RECORDED, Fixture, load_fixture, write_fixture
from .policy import E0, E1
from .registry import ADAPTERS, default_live_transport, get_adapter
from .transports import RecordingPlan, RecordingTransport, Transport
from .wire import Request, build_url, request_key

PACKAGE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_FIXTURES_DIR = PACKAGE_DIR / "fixtures"
BUDGET_PER_ENTRY = 2
"""Default request budget: this many requests per selected entry, retries included. `--max-requests` overrides it."""
ACK_EGRESS = "EGRESS_EXAMPLES_ONLY"
"""Needed to run an entry whose adapter sends variant strings (E2) or phenotype terms (E3): it says the manifest holds public documentation examples only."""
DIFF_LIMIT = 40


@dataclass(frozen=True)
class ManifestEntry:
    """One request the refresh script can re-run."""

    fixture_id: str
    adapter: str
    params: Mapping[str, Any]
    redactions: tuple[str, ...]
    refresh: bool
    requires_ack: str | None
    file: str
    compare_with: str | None = None


def load_manifest(path: Path) -> list[ManifestEntry]:
    """Read and validate the manifest. Unknown adapters, duplicate ids and paths that leave the fixtures folder are refused."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FixtureFormatError("manifest is missing or not valid JSON") from exc
    if not isinstance(data, dict) or data.get("manifest_format") != 1 or not isinstance(data.get("entries"), list):
        raise FixtureFormatError("manifest must be an object with manifest_format 1 and an entries list")
    entries: list[ManifestEntry] = []
    seen: set[str] = set()
    for raw in data["entries"]:
        try:
            entry = ManifestEntry(
                str(raw["fixture_id"]),
                str(raw["adapter"]),
                dict(raw["params"]),
                tuple(str(r) for r in raw.get("redactions", [])),
                bool(raw.get("refresh", True)),
                raw.get("requires_ack"),
                str(raw["file"]),
                raw.get("compare_with"),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise FixtureFormatError("a manifest entry is malformed") from exc
        if entry.adapter not in ADAPTERS:
            raise FixtureFormatError(f"{entry.fixture_id}: unknown adapter")
        if entry.fixture_id in seen:
            raise FixtureFormatError(f"{entry.fixture_id}: duplicate fixture_id")
        for name in (entry.file, entry.compare_with):
            if name is not None and (".." in Path(name).parts or Path(name).is_absolute()):
                raise FixtureFormatError(f"{entry.fixture_id}: file paths must stay inside the fixtures folder")
        if entry.file != f"recorded/RECORDED_{entry.fixture_id}.json":
            raise FixtureFormatError(f"{entry.fixture_id}: file must be recorded/RECORDED_<fixture_id>.json")
        seen.add(entry.fixture_id)
        entries.append(entry)
    return entries


def build_entry_request(entry: ManifestEntry) -> Request:
    """The request the adapter builds for this entry's params."""
    return get_adapter(entry.adapter).build_request(**entry.params)


# ----- diff ------------------------------------------------------------------------------------------------------


def _short(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True) if not isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= 60 else text[:57] + "..."


def _kind(value: Any) -> str:
    """Type name for the diff; int and float count as one kind (a number)."""
    if isinstance(value, bool):
        return "bool"
    return "number" if isinstance(value, (int, float)) else type(value).__name__


def _walk(old: Any, new: Any, path: str, shape_only: bool) -> Iterator[str]:
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(old.keys() - new.keys()):
            yield f"- {path}.{key}: removed"
        for key in sorted(new.keys() - old.keys()):
            yield f"+ {path}.{key}: added ({_kind(new[key])})"
        for key in sorted(old.keys() & new.keys()):
            yield from _walk(old[key], new[key], f"{path}.{key}", shape_only)
    elif isinstance(old, list) and isinstance(new, list):
        if len(old) != len(new) and not shape_only:
            yield f"~ {path}: length {len(old)} -> {len(new)}"
        for index, (a, b) in enumerate(zip(old, new)):
            if index >= 3 and shape_only:
                break
            yield from _walk(a, b, f"{path}[{index}]", shape_only)
    elif _kind(old) != _kind(new):
        yield f"~ {path}: type {_kind(old)} -> {_kind(new)}"
    elif old != new and not shape_only:
        yield f"~ {path}: {_short(old)} -> {_short(new)}"


def diff_json(old: Any, new: Any, *, shape_only: bool = False, limit: int = DIFF_LIMIT) -> list[str]:
    """Structural differences, at most `limit` lines then a count of the rest. `shape_only` ignores values and list lengths."""
    lines = list(_walk(old, new, "$", shape_only))
    if len(lines) > limit:
        lines = lines[:limit] + [f"... {len(lines) - limit} more differences"]
    return lines


def diff_bodies(old: bytes | None, new: bytes, *, shape_only: bool = False, limit: int = DIFF_LIMIT) -> list[str]:
    """Diff two response bodies: structurally when both are JSON, as unified text otherwise. An empty list means no difference."""
    if old is None:
        return []
    try:
        return diff_json(json.loads(old), json.loads(new), shape_only=shape_only, limit=limit)
    except ValueError:
        pass
    if shape_only:
        return []
    before, after = old.decode("utf-8", "replace").splitlines(), new.decode("utf-8", "replace").splitlines()
    lines = list(difflib.unified_diff(before, after, "committed", "fresh", lineterm="", n=1))
    return lines[:limit] + ([f"... {len(lines) - limit} more lines"] if len(lines) > limit else [])


# ----- run -------------------------------------------------------------------------------------------------------


@dataclass
class RefreshReport:
    """Counts printed at the end of a run."""

    requested: int = 0
    unchanged: int = 0
    changed: int = 0
    new: int = 0
    written: int = 0
    skipped: int = 0
    failed: int = 0


def _committed(entry: ManifestEntry, fixtures_dir: Path) -> Fixture | None:
    """The fixture to diff against: the entry's own file if it exists, else the SYNTHETIC stand-in named in `compare_with`."""
    for name in (entry.file, entry.compare_with):
        if name is not None and (fixtures_dir / name).exists():
            return load_fixture(fixtures_dir / name)
    return None


def _note(entry: ManifestEntry, old: Fixture | None) -> str:
    """Keep the hand-written note of a RECORDED fixture that is being refreshed; say which stand-in a new recording replaces."""
    if old is not None and old.kind == RECORDED and old.header.get("note"):
        return str(old.header["note"])
    if old is not None:
        return f"Recorded by the refresh script for manifest entry {entry.fixture_id}; replaces the SYNTHETIC stand-in {old.fixture_id}."
    return f"Recorded by the refresh script for manifest entry {entry.fixture_id}."


def _plan_sections(entry: ManifestEntry, old: Fixture | None) -> tuple[str, ...]:
    """Keep the plan sections of a RECORDED fixture that is being refreshed; otherwise use the adapter policy's."""
    if old is not None and old.kind == RECORDED and old.header.get("plan_sections"):
        return tuple(str(section) for section in old.header["plan_sections"])
    return ADAPTERS[entry.adapter].policy.plan_sections


def _egress_needs_ack(entry: ManifestEntry) -> bool:
    return ADAPTERS[entry.adapter].policy.egress_level not in (E0, E1)


def select_entries(entries: Sequence[ManifestEntry], only: Sequence[str] | None) -> list[ManifestEntry]:
    """Entries to run: those named in `only`, else every entry whose `refresh` flag is true. An unknown id is an error."""
    if only:
        known = {e.fixture_id: e for e in entries}
        missing = [name for name in only if name not in known]
        if missing:
            raise FixtureFormatError("unknown fixture id in --only")
        return [known[name] for name in only]
    return [e for e in entries if e.refresh]


def run_refresh(
    entries: Sequence[ManifestEntry],
    transport: Transport,
    *,
    fixtures_dir: Path,
    clock: Callable[[], datetime],
    out: TextIO,
    write: bool = False,
    acks: Sequence[str] = (),
) -> RefreshReport:
    """Send each entry's request, print how the response differs from the committed fixture, and write RECORDED files only if `write`."""
    report = RefreshReport()
    for entry in entries:
        if _egress_needs_ack(entry) and ACK_EGRESS not in acks:
            reason = f"its adapter sends variant strings or phenotype terms; pass --ack {ACK_EGRESS} if the manifest holds examples only"
            print(f"SKIP  {entry.fixture_id}: {reason}", file=out)
            report.skipped += 1
            continue
        request = build_entry_request(entry)
        old = _committed(entry, fixtures_dir)
        plan = RecordingPlan(
            entry.fixture_id, entry.adapter, f"RECORDED_{entry.fixture_id}.json", _note(entry, old), entry.redactions, _plan_sections(entry, old)
        )
        recorder = RecordingTransport(transport, {request_key(request): plan}, clock=clock, out_dir=None)
        report.requested += 1
        try:
            response = recorder.send(request)
        except NetworkDisabledError:
            raise
        except RequestBudgetExceededError:
            print(f"STOP  {entry.fixture_id}: the request budget is spent; later entries were not run", file=out)
            report.failed += 1
            break
        except ConnectorError as exc:
            print(f"FAIL  {entry.fixture_id}: {type(exc).__name__}", file=out)
            report.failed += 1
            continue
        if response.status != 200:
            print(f"FAIL  {entry.fixture_id}: HTTP {response.status}; nothing stored", file=out)
            report.failed += 1
            continue
        fresh = recorder.fixtures[-1]
        if old is None:
            status, lines = "NEW", []
            report.new += 1
        else:
            lines = diff_bodies(old.response.body, fresh.response.body, shape_only=old.kind != RECORDED)
            status = "UNCHANGED" if not lines else "CHANGED"
            report.unchanged += not lines
            report.changed += bool(lines)
        print(f"{status:<9} {entry.fixture_id} ({build_url(request, include_secrets=False)})", file=out)
        for line in lines:
            print(f"    {line}", file=out)
        if write:
            if entry.requires_ack and entry.requires_ack not in acks:
                print(f"    not written: needs --ack {entry.requires_ack}", file=out)
                continue
            target = fixtures_dir / "recorded" / plan.file_name
            write_fixture(target, fresh, overwrite=True)
            report.written += 1
            print(f"    written: recorded/{plan.file_name}", file=out)
            if old is not None and old.kind != RECORDED:
                print(f"    the SYNTHETIC fixture {old.fixture_id} is now superseded; delete {entry.compare_with} after reading the diff", file=out)
    tail = "" if write else " (dry run: nothing written; pass --write to store)"
    print(
        f"done: {report.requested} requested, {report.unchanged} unchanged, {report.changed} changed, {report.new} new, "
        f"{report.written} written, {report.skipped} skipped, {report.failed} failed{tail}",
        file=out,
    )
    return report


def list_plan(entries: Sequence[ManifestEntry], out: TextIO) -> None:
    """Print what a run would request. No network and no environment variable needed."""
    for entry in entries:
        request = build_entry_request(entry)
        policy = ADAPTERS[entry.adapter].policy
        flags = [f"egress {policy.egress_level}", "refresh" if entry.refresh else "manual"]
        if entry.requires_ack:
            flags.append(f"write needs --ack {entry.requires_ack}")
        print(f"{entry.fixture_id}: {request.method} {build_url(request, include_secrets=False)} [{', '.join(flags)}]", file=out)


def main(
    argv: Sequence[str] | None = None,
    *,
    transport_factory: Callable[[int], Transport] | None = None,
    clock: Callable[[], datetime] | None = None,
    out: TextIO | None = None,
) -> int:
    """Command-line entry. Returns 0 on success, 2 for usage errors and when the network is switched off."""
    parser = argparse.ArgumentParser(description="Re-record fixtures for the connectors package and diff them against the committed ones.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_FIXTURES_DIR / "manifest.json")
    parser.add_argument("--fixtures-dir", type=Path, default=DEFAULT_FIXTURES_DIR)
    parser.add_argument("--only", action="append", default=[], metavar="FIXTURE_ID", help="run only this entry (repeatable)")
    parser.add_argument("--list", action="store_true", help="print the planned requests and exit; no network")
    parser.add_argument("--write", action="store_true", help="store fresh RECORDED fixtures; without it nothing is written")
    parser.add_argument("--ack", action="append", default=[], metavar="NAME", help="acknowledge a named condition (SHARE_ALIKE, EGRESS_EXAMPLES_ONLY)")
    parser.add_argument(
        "--max-requests",
        type=int,
        default=None,
        help=f"stop after this many requests in total, retries included (default: {BUDGET_PER_ENTRY} per selected entry)",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    stream = out if out is not None else sys.stdout
    try:
        entries = select_entries(load_manifest(args.manifest), args.only)
    except ConnectorError as exc:
        print(f"error: {exc}", file=stream)
        return 2
    if args.list:
        list_plan(entries, stream)
        return 0
    factory = transport_factory if transport_factory is not None else (lambda budget: default_live_transport(max_requests=budget))
    budget = args.max_requests if args.max_requests is not None else BUDGET_PER_ENTRY * len(entries)
    try:
        run_refresh(
            entries,
            factory(budget),
            fixtures_dir=args.fixtures_dir,
            clock=clock if clock is not None else (lambda: datetime.now(timezone.utc)),
            out=stream,
            write=args.write,
            acks=args.ack,
        )
    except NetworkDisabledError as exc:
        print(f"error: {exc}", file=stream)
        return 2
    return 0
