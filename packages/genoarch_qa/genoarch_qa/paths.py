"""Field paths of the golden suite: `genes[0:3]`, `diseases[0]`, `abstention.code`, `calibrated_confidence`.

Grammar: keys joined by dots, each key optionally followed by non-negative indexes `[2]`; the last step may be a half-open slice `[0:3]`
(start below stop). A slice is only legal at the end because the rule that reads a slice (`rank_set` or `exact`) compares the whole list.
"""
from __future__ import annotations

import re
from typing import Any, Union

_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_BRACKET = re.compile(r"\[([0-9]+)(?::([0-9]+))?\]")
MAX_PATH_LENGTH = 120

Step = tuple[str, Union[str, int, tuple[int, int]]]  # ("key", name), ("index", i) or ("slice", (start, stop))

_MISSING = object()


def parse_path(path: str) -> list[Step]:
    """Split a path into steps, or raise ValueError when it breaks the grammar."""
    if not isinstance(path, str) or not path or len(path) > MAX_PATH_LENGTH:
        raise ValueError("a field path is a non-empty string of at most 120 characters")
    steps: list[Step] = []
    pos = 0
    while True:
        match = _KEY.match(path, pos)
        if match is None:
            raise ValueError("a field path is keys joined by dots, each key optionally followed by [index]")
        steps.append(("key", match.group()))
        pos = match.end()
        while pos < len(path) and path[pos] == "[":
            bracket = _BRACKET.match(path, pos)
            if bracket is None:
                raise ValueError("an index is [n] and a slice is [a:b] with non-negative whole numbers")
            if bracket.group(2) is None:
                steps.append(("index", int(bracket.group(1))))
            else:
                start, stop = int(bracket.group(1)), int(bracket.group(2))
                if start >= stop:
                    raise ValueError("a slice [a:b] needs a below b")
                steps.append(("slice", (start, stop)))
            pos = bracket.end()
            if steps[-1][0] == "slice" and pos < len(path):
                raise ValueError("a slice may only end a path")
        if pos == len(path):
            return steps
        if path[pos] != ".":
            raise ValueError("a field path is keys joined by dots, each key optionally followed by [index]")
        pos += 1


def ends_with_slice(path: str) -> bool:
    """True when the last step of a valid path is a slice."""
    return parse_path(path)[-1][0] == "slice"


def get_path(data: Any, path: str) -> tuple[bool, Any]:
    """(found, value) of `path` in nested dicts and lists. A missing key or index gives (False, None); nothing is raised for absent data."""
    node: Any = data
    for kind, arg in parse_path(path):
        if kind == "key":
            if not isinstance(node, dict) or arg not in node:
                return False, None
            node = node[arg]
        elif kind == "index":
            if not isinstance(node, list) or arg >= len(node):  # type: ignore[operator]
                return False, None
            node = node[arg]  # type: ignore[index]
        else:
            if not isinstance(node, list):
                return False, None
            start, stop = arg  # type: ignore[misc]
            node = node[start:stop]
    return True, node
