"""The UNVERIFIED flag grammar and the machine-readable register (S15 task 4, sections 4.3 and 2; owner decision D-S15-1, label DEFAULT_ASSUMED).

S15 section 4.3 lists every UNVERIFIED item with pointer and reason, and proposes a flag a program can read: ``UNVERIFIED:<scope>:<reason>``. Stage
specifications mark UNVERIFIED in prose today. This module holds the grammar (one definition, the one the SB12 blocks already use), a scanner that
tells a well-formed flag from a prose mention, the register rows built from either, and an adoption table: a stage has adopted the grammar when none of
its UNVERIFIED mentions is prose.

Default (D-S15-1, owner decision OD-044 option a): the grammar applies to every stage. The other allowed value, ``prose_only``, accepts any mention.
The scanner never rewrites a stage string and never invents a scope: a prose mention stays prose in the register.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

from genoarch_translation.models import UnverifiedFlag
from pydantic import TypeAdapter, ValidationError

from .assumptions import DEFAULTS, Assumptions

TOKEN = "UNVERIFIED"
_FLAG = re.compile(r"\AUNVERIFIED:([a-z0-9_]+):([a-z0-9_ ,.()-]+)\Z")
_MENTION = re.compile(r"\bUNVERIFIED\b")
_VALIDATOR = TypeAdapter(UnverifiedFlag)  # the same pattern the SB12 blocks use; a test keeps the two definitions equal


class FlagError(ValueError):
    """A scope or reason that the grammar does not allow."""


@dataclass(frozen=True)
class Flag:
    """A well-formed flag: a scope word and a reason phrase."""

    scope: str
    reason: str

    @property
    def text(self) -> str:
        return f"{TOKEN}:{self.scope}:{self.reason}"


@dataclass(frozen=True)
class Mention:
    """One string that holds the token UNVERIFIED, with where it was found and whether it follows the grammar."""

    pointer: str
    stage: str
    text: str
    grammar: str  # "flag" or "prose"
    scope: Optional[str]
    reason: Optional[str]


@dataclass(frozen=True)
class RegisterRow:
    """One row of the machine-readable register. ``scope`` is ``None`` for a prose mention (no scope is guessed)."""

    unverified_id: str
    pointer: str
    stage: str
    grammar: str
    scope: Optional[str]
    reason: str


def format_flag(scope: str, reason: str) -> str:
    """The flag text for a scope and a reason. Raises ``FlagError`` when the pair does not fit the grammar (lower-case words, digits, underscores)."""
    text = f"{TOKEN}:{scope}:{reason}"
    try:
        _VALIDATOR.validate_python(text)
    except ValidationError:
        raise FlagError("scope must be lower-case words with digits or underscores; reason must be lower-case words, digits and , . ( ) -") from None
    return text


def parse_flag(text: str) -> Optional[Flag]:
    """The flag in a string that is exactly one flag, else ``None`` (a prose mention or no mention)."""
    match = _FLAG.match(text) if isinstance(text, str) else None
    return Flag(match.group(1), match.group(2)) if match else None


def is_prose_mention(text: str) -> bool:
    """True for a string that holds the token UNVERIFIED but is not exactly one well-formed flag."""
    return isinstance(text, str) and bool(_MENTION.search(text)) and parse_flag(text) is None


def _walk(node: Any, pointer: str = "") -> Iterator[Tuple[str, Any]]:
    yield pointer, node
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _walk(value, f"{pointer}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk(value, f"{pointer}/{index}")


def collect(tree: Any, stage: str = "") -> List[Mention]:
    """Every string of a JSON-like tree that holds the token UNVERIFIED, in tree order.

    A string that is exactly one flag is a ``flag``; any other is ``prose``.
    """
    found: List[Mention] = []
    for pointer, node in _walk(tree):
        if isinstance(node, str) and _MENTION.search(node):
            flag = parse_flag(node)
            found.append(Mention(pointer, stage, node, "flag" if flag else "prose", flag.scope if flag else None, flag.reason if flag else None))
    return found


def build_register(trees: Mapping[str, Any]) -> List[RegisterRow]:
    """The register for several trees (stage id to tree): rows ``U001`` upward in stage order then tree order, pointer written ``<stage>:<pointer>``."""
    rows: List[RegisterRow] = []
    for stage in sorted(trees):
        for mention in collect(trees[stage], stage):
            reason = mention.reason if mention.grammar == "flag" else mention.text
            rows.append(RegisterRow(f"U{len(rows) + 1:03d}", f"{stage}:{mention.pointer}", stage, mention.grammar, mention.scope, str(reason)))
    return rows


def conforms(mentions: Sequence[Mention], assumptions: Assumptions = DEFAULTS) -> bool:
    """True when every mention is allowed: under the default grammar no prose mention is; under ``prose_only`` any mention is."""
    if assumptions.flag_grammar == "prose_only":
        return True
    return all(m.grammar == "flag" for m in mentions)


def adoption_table(trees: Mapping[str, Any], assumptions: Assumptions = DEFAULTS) -> List[Dict[str, Any]]:
    """One row per stage: counts of flags and prose mentions, and whether the stage has adopted the grammar (no prose mention). Carries the label block."""
    rows: List[Dict[str, Any]] = []
    for stage in sorted(trees):
        mentions = collect(trees[stage], stage)
        flags = sum(1 for m in mentions if m.grammar == "flag")
        prose = len(mentions) - flags
        rows.append(
            {
                "stage": stage,
                "flags": flags,
                "prose": prose,
                "adopted": conforms(mentions, assumptions),
                "assumed": assumptions.stamp("flag_grammar"),
            }
        )
    return rows


def spec_adoption(spec_texts: Mapping[str, str]) -> List[Dict[str, Any]]:
    """The same count over the text of specification files (name to text): well-formed flags, other mentions of the token, and a verdict per file.

    A line of prose that merely names the token (for example a sentence about the grammar) counts as a mention;
    the table is a count to read, not a verdict on a spec.
    """
    pattern = re.compile(r"UNVERIFIED:[a-z0-9_]+:[a-z0-9_ ,.()-]+")
    rows: List[Dict[str, Any]] = []
    for name in sorted(spec_texts):
        text = spec_texts[name]
        flags = len(pattern.findall(text))
        mentions = len(_MENTION.findall(text))
        rows.append({"spec": name, "flags": flags, "token_mentions": mentions, "prose_mentions": max(mentions - flags, 0)})
    return rows
