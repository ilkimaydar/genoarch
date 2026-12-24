"""A small, safe expression language for the S19 rule table (task IMP17, S19 backlog task 3).

There is no `eval`, no `exec` and no attribute access on Python objects: an expression is tokenised and parsed by this module into a tree of
frozen dataclasses and walked by `evaluate`. The only things an expression can read are the values handed to it in an environment of plain
JSON-like data (dicts, lists, strings, integers, booleans, null) and frozen sets of strings.

Grammar (lowest precedence first)::

    or       :=  and ("or" and)*
    and      :=  not ("and" not)*
    not      :=  "not" not | compare
    compare  :=  sum [("==" | "!=" | "<" | "<=" | ">" | ">=" | "in" | "not" "in") sum]     one comparison only, no chaining
    sum      :=  unary (("+" | "-") unary)*
    unary    :=  "-" unary | postfix
    postfix  :=  primary ("." NAME)*
    primary  :=  INT | STRING | "true" | "false" | "null" | NAME | NAME "(" args ")" | "[" [expr ("," expr)*] "]" | "(" expr ")"

Functions: `len(x)`, `any_in(a, b)` (do two lists share a member), `first(list)` (first element or null), `values(dict)`, and the lazy
`if(condition, then, otherwise)`. Macros take a list, a bound variable name and a body: `exists`, `all`, `count`, `filter`, `map`.

Typing is strict so that a table cannot rely on Python truthiness: `and`, `or`, `not` and macro bodies need booleans, `<` `<=` `>` `>=` need two
integers or two strings, `+` and `-` need integers, and a missing field is an error. Evaluation has a step limit and the source has size and depth
limits, so a table entry cannot hang the engine.
"""
from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Optional, Union

MAX_SOURCE_CHARS = 2_000
MAX_NODES = 400
MAX_DEPTH = 40
MAX_STEPS = 200_000

KEYWORDS = frozenset({"and", "or", "not", "in", "true", "false", "null"})
FUNCTION_ARITY = {"len": 1, "any_in": 2, "first": 1, "values": 1, "if": 3}
MACROS = frozenset({"exists", "all", "count", "filter", "map"})
COMPARISONS = frozenset({"==", "!=", "<", "<=", ">", ">=", "in", "not in"})


class ExprError(ValueError):
    """A syntax error, a size limit, or a type error found while evaluating."""


# ---- syntax tree --------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Lit:
    """A literal: null, a boolean, an integer or a string."""

    value: Union[None, bool, int, str]


@dataclass(frozen=True)
class ListLit:
    """A list literal."""

    items: tuple["Node", ...]


@dataclass(frozen=True)
class Name:
    """A bare name: a root such as `case`, a table variable or a macro variable."""

    name: str


@dataclass(frozen=True)
class Attr:
    """A field read, `obj.attr`."""

    obj: "Node"
    attr: str


@dataclass(frozen=True)
class Call:
    """A function call (`len`, `any_in`, `first`, `values`, `if`)."""

    func: str
    args: tuple["Node", ...]


@dataclass(frozen=True)
class Macro:
    """A list macro: `kind(seq, var, body)` with `kind` one of exists, all, count, filter, map."""

    kind: str
    seq: "Node"
    var: str
    body: "Node"


@dataclass(frozen=True)
class Unary:
    """`not x` or `-x`."""

    op: str
    operand: "Node"


@dataclass(frozen=True)
class Binary:
    """`left op right` for and, or, comparisons, `in`, `not in`, `+` and `-`."""

    op: str
    left: "Node"
    right: "Node"


Node = Union[Lit, ListLit, Name, Attr, Call, Macro, Unary, Binary]


# ---- tokeniser ----------------------------------------------------------------------------------------------------------------
_TOKEN = re.compile(
    r"""
      (?P<ws>[ \t\r\n]+)
    | (?P<num>[0-9]+)
    | (?P<str>"(?:[^"\\]|\\["\\])*"|'(?:[^'\\]|\\['\\])*')
    | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
    | (?P<op>==|!=|<=|>=|<|>|\(|\)|\[|\]|,|\.|\+|-)
    """,
    re.VERBOSE,
)
_UNESCAPE = re.compile(r"\\(.)")


def _tokenise(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    while pos < len(text):
        match = _TOKEN.match(text, pos)
        if match is None:
            raise ExprError(f"unexpected character at position {pos}")
        pos = match.end()
        kind = match.lastgroup or ""
        value = match.group()
        if kind == "ws":
            continue
        if kind == "str":
            tokens.append(("str", _UNESCAPE.sub(r"\1", value[1:-1])))
        elif kind == "name":
            if value.startswith("_"):
                raise ExprError("names must not start with an underscore")
            tokens.append(("kw" if value in KEYWORDS else "name", value))
        else:
            tokens.append((kind, value))
    tokens.append(("end", ""))
    return tokens


# ---- parser -------------------------------------------------------------------------------------------------------------------
class _Parser:
    def __init__(self, text: str) -> None:
        if not isinstance(text, str):
            raise ExprError("an expression is text")
        if len(text) > MAX_SOURCE_CHARS:
            raise ExprError(f"an expression is limited to {MAX_SOURCE_CHARS} characters")
        self.tokens = _tokenise(text)
        self.pos = 0
        self.nodes = 0
        self.depth = 0

    # token helpers
    def peek(self, offset: int = 0) -> tuple[str, str]:
        index = min(self.pos + offset, len(self.tokens) - 1)
        return self.tokens[index]

    def take(self) -> tuple[str, str]:
        token = self.tokens[self.pos]
        if token[0] != "end":
            self.pos += 1
        return token

    def accept(self, kind: str, value: str) -> bool:
        if self.peek() == (kind, value):
            self.take()
            return True
        return False

    def expect(self, kind: str, value: str) -> None:
        if not self.accept(kind, value):
            raise ExprError(f"expected {value!r}")

    def make(self, node: Node) -> Node:
        self.nodes += 1
        if self.nodes > MAX_NODES:
            raise ExprError(f"an expression is limited to {MAX_NODES} nodes")
        return node

    def enter(self) -> None:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise ExprError(f"an expression is limited to a nesting depth of {MAX_DEPTH}")

    def leave(self) -> None:
        self.depth -= 1

    # grammar
    def parse(self) -> Node:
        node = self.parse_or()
        if self.peek()[0] != "end":
            raise ExprError("unexpected text after the expression")
        return node

    def parse_or(self) -> Node:
        self.enter()
        node = self.parse_and()
        while self.accept("kw", "or"):
            node = self.make(Binary("or", node, self.parse_and()))
        self.leave()
        return node

    def parse_and(self) -> Node:
        node = self.parse_not()
        while self.accept("kw", "and"):
            node = self.make(Binary("and", node, self.parse_not()))
        return node

    def parse_not(self) -> Node:
        if self.accept("kw", "not"):
            self.enter()
            operand = self.parse_not()
            self.leave()
            return self.make(Unary("not", operand))
        return self.parse_compare()

    def parse_compare(self) -> Node:
        left = self.parse_sum()
        op = self._comparison_operator()
        if op is None:
            return left
        right = self.parse_sum()
        if self._comparison_operator(consume=False) is not None:
            raise ExprError("a comparison cannot be chained; use parentheses and 'and'")
        return self.make(Binary(op, left, right))

    def _comparison_operator(self, consume: bool = True) -> Optional[str]:
        kind, value = self.peek()
        if kind == "op" and value in COMPARISONS:
            op, width = value, 1
        elif (kind, value) == ("kw", "in"):
            op, width = "in", 1
        elif (kind, value) == ("kw", "not") and self.peek(1) == ("kw", "in"):
            op, width = "not in", 2
        else:
            return None
        if consume:
            for _ in range(width):
                self.take()
        return op

    def parse_sum(self) -> Node:
        node = self.parse_unary()
        while self.peek()[0] == "op" and self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            node = self.make(Binary(op, node, self.parse_unary()))
        return node

    def parse_unary(self) -> Node:
        if self.accept("op", "-"):
            self.enter()
            operand = self.parse_unary()
            self.leave()
            return self.make(Unary("-", operand))
        return self.parse_postfix()

    def parse_postfix(self) -> Node:
        node = self.parse_primary()
        while self.accept("op", "."):
            kind, value = self.take()
            if kind != "name":
                raise ExprError("a field name must follow '.'")
            node = self.make(Attr(node, value))
        return node

    def parse_primary(self) -> Node:
        kind, value = self.take()
        if kind == "num":
            return self.make(Lit(int(value)))
        if kind == "str":
            return self.make(Lit(value))
        if kind == "kw" and value in ("true", "false", "null"):
            return self.make(Lit({"true": True, "false": False, "null": None}[value]))
        if kind == "name":
            if self.peek() == ("op", "("):
                return self.parse_call(value)
            return self.make(Name(value))
        if (kind, value) == ("op", "("):
            node = self.parse_or()
            self.expect("op", ")")
            return node
        if (kind, value) == ("op", "["):
            items: list[Node] = []
            if not self.accept("op", "]"):
                items.append(self.parse_or())
                while self.accept("op", ","):
                    items.append(self.parse_or())
                self.expect("op", "]")
            return self.make(ListLit(tuple(items)))
        raise ExprError("an operand was expected")

    def parse_call(self, func: str) -> Node:
        self.expect("op", "(")
        args: list[Node] = []
        if not self.accept("op", ")"):
            args.append(self.parse_or())
            while self.accept("op", ","):
                args.append(self.parse_or())
            self.expect("op", ")")
        if func in MACROS:
            if len(args) != 3 or not isinstance(args[1], Name):
                raise ExprError(f"{func}(list, variable, condition) takes a list, a bare variable name and an expression")
            return self.make(Macro(func, args[0], args[1].name, args[2]))
        if func not in FUNCTION_ARITY:
            raise ExprError(f"unknown function {func!r}")
        if len(args) != FUNCTION_ARITY[func]:
            raise ExprError(f"{func} takes {FUNCTION_ARITY[func]} argument(s)")
        return self.make(Call(func, tuple(args)))


@lru_cache(maxsize=1024)
def parse(text: str) -> Node:
    """Parse expression text into a tree, or raise ExprError. Results are cached by text."""
    return _Parser(text).parse()


# ---- tree utilities -----------------------------------------------------------------------------------------------------------
def walk(node: Node) -> Iterator[Node]:
    """Every node of the tree, parents before children."""
    yield node
    if isinstance(node, ListLit):
        for item in node.items:
            yield from walk(item)
    elif isinstance(node, Attr):
        yield from walk(node.obj)
    elif isinstance(node, Call):
        for arg in node.args:
            yield from walk(arg)
    elif isinstance(node, Macro):
        yield from walk(node.seq)
        yield from walk(node.body)
    elif isinstance(node, Unary):
        yield from walk(node.operand)
    elif isinstance(node, Binary):
        yield from walk(node.left)
        yield from walk(node.right)


def free_names(node: Node, bound: frozenset[str] = frozenset()) -> frozenset[str]:
    """Names the expression reads from its environment (macro variables are excluded)."""
    if isinstance(node, Name):
        return frozenset() if node.name in bound else frozenset({node.name})
    if isinstance(node, Macro):
        return free_names(node.seq, bound) | free_names(node.body, bound | {node.var})
    found: frozenset[str] = frozenset()
    if isinstance(node, ListLit):
        for item in node.items:
            found |= free_names(item, bound)
    elif isinstance(node, Attr):
        found = free_names(node.obj, bound)
    elif isinstance(node, Call):
        for arg in node.args:
            found |= free_names(arg, bound)
    elif isinstance(node, Unary):
        found = free_names(node.operand, bound)
    elif isinstance(node, Binary):
        found = free_names(node.left, bound) | free_names(node.right, bound)
    return found


def unparse(node: Node) -> str:
    """Canonical text of a tree; every operator is parenthesised, so `parse(unparse(tree)) == tree` holds for trees the parser can produce."""
    if isinstance(node, Lit):
        value = node.value
        if value is None:
            return "null"
        if value is True:
            return "true"
        if value is False:
            return "false"
        if isinstance(value, int):
            return str(value)
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(node, ListLit):
        return "[" + ", ".join(unparse(i) for i in node.items) + "]"
    if isinstance(node, Name):
        return node.name
    if isinstance(node, Attr):
        return f"{unparse(node.obj)}.{node.attr}"
    if isinstance(node, Call):
        return f"{node.func}({', '.join(unparse(a) for a in node.args)})"
    if isinstance(node, Macro):
        return f"{node.kind}({unparse(node.seq)}, {node.var}, {unparse(node.body)})"
    if isinstance(node, Unary):
        return f"({node.op} {unparse(node.operand)})" if node.op == "not" else f"(-{unparse(node.operand)})"
    return f"({unparse(node.left)} {node.op} {unparse(node.right)})"


# ---- evaluation ---------------------------------------------------------------------------------------------------------------
def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _bool(value: Any, where: str) -> bool:
    if value is True or value is False:
        return value
    raise ExprError(f"{where} needs a boolean")


def _same(a: Any, b: Any) -> bool:
    """Equality that never treats a boolean as the integer 1 or 0."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return bool(a == b)


def _sequence(value: Any, where: str) -> list[Any]:
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, (frozenset, set)):
        return sorted(value, key=repr)
    raise ExprError(f"{where} needs a list")


def _contains(container: Any, item: Any) -> bool:
    if isinstance(container, Mapping):
        return any(_same(item, key) for key in container)
    if isinstance(container, (list, tuple, frozenset, set)):
        return any(_same(item, member) for member in container)
    raise ExprError("'in' needs a list, a set or a dict on the right")


class _Evaluator:
    def __init__(self) -> None:
        self.steps = 0

    def step(self) -> None:
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise ExprError(f"evaluation stopped after {MAX_STEPS} steps")

    def run(self, node: Node, env: Mapping[str, Any]) -> Any:
        self.step()
        if isinstance(node, Lit):
            return node.value
        if isinstance(node, Name):
            if node.name not in env:
                raise ExprError(f"unknown name {node.name!r}")
            return env[node.name]
        if isinstance(node, ListLit):
            return [self.run(item, env) for item in node.items]
        if isinstance(node, Attr):
            obj = self.run(node.obj, env)
            if not isinstance(obj, Mapping) or node.attr not in obj:
                raise ExprError(f"no field {node.attr!r}")
            return obj[node.attr]
        if isinstance(node, Unary):
            return self._unary(node, env)
        if isinstance(node, Binary):
            return self._binary(node, env)
        if isinstance(node, Call):
            return self._call(node, env)
        return self._macro(node, env)

    def _unary(self, node: Unary, env: Mapping[str, Any]) -> Any:
        value = self.run(node.operand, env)
        if node.op == "not":
            return not _bool(value, "'not'")
        if not _is_int(value):
            raise ExprError("unary '-' needs an integer")
        return -value

    def _binary(self, node: Binary, env: Mapping[str, Any]) -> Any:
        op = node.op
        if op in ("and", "or"):
            left = _bool(self.run(node.left, env), f"'{op}'")
            if (op == "and") != left:  # and: stop on False; or: stop on True
                return left
            return _bool(self.run(node.right, env), f"'{op}'")
        left, right = self.run(node.left, env), self.run(node.right, env)
        if op == "==":
            return _same(left, right)
        if op == "!=":
            return not _same(left, right)
        if op in ("in", "not in"):
            return _contains(right, left) == (op == "in")
        if op in ("<", "<=", ">", ">="):
            if not ((_is_int(left) and _is_int(right)) or (isinstance(left, str) and isinstance(right, str))):
                raise ExprError(f"'{op}' needs two integers or two strings")
            return {"<": left < right, "<=": left <= right, ">": left > right, ">=": left >= right}[op]
        if not (_is_int(left) and _is_int(right)):
            raise ExprError(f"'{op}' needs two integers")
        return left + right if op == "+" else left - right

    def _call(self, node: Call, env: Mapping[str, Any]) -> Any:
        if node.func == "if":
            return self.run(node.args[1] if _bool(self.run(node.args[0], env), "if") else node.args[2], env)
        args = [self.run(arg, env) for arg in node.args]
        if node.func == "len":
            if not isinstance(args[0], (str, list, tuple, frozenset, set, Mapping)):
                raise ExprError("len needs a string, list, set or dict")
            return len(args[0])
        if node.func == "any_in":
            right = _sequence(args[1], "any_in")
            return any(_contains(right, item) for item in _sequence(args[0], "any_in"))
        if node.func == "first":
            items = _sequence(args[0], "first")
            return items[0] if items else None
        if not isinstance(args[0], Mapping):
            raise ExprError("values needs a dict")
        return list(args[0].values())

    def _macro(self, node: Macro, env: Mapping[str, Any]) -> Any:
        items = _sequence(self.run(node.seq, env), node.kind)
        kept: list[Any] = []
        hits = 0
        for item in items:
            scope = {**env, node.var: item}
            if node.kind == "map":
                kept.append(self.run(node.body, scope))
                continue
            truth = _bool(self.run(node.body, scope), node.kind)
            if truth:
                hits += 1
                kept.append(item)
            if node.kind == "exists" and truth:
                return True
            if node.kind == "all" and not truth:
                return False
        if node.kind == "exists":
            return False
        if node.kind == "all":
            return True
        return hits if node.kind == "count" else kept


def evaluate(expression: Union[str, Node], env: Mapping[str, Any]) -> Any:
    """Evaluate an expression (text or a parsed tree) against an environment of plain data. Raises ExprError on any problem."""
    node = parse(expression) if isinstance(expression, str) else expression
    return _Evaluator().run(node, env)


__all__ = [
    "Attr", "Binary", "Call", "ExprError", "FUNCTION_ARITY", "Lit", "ListLit", "MACROS", "Macro", "Name", "Node", "Unary", "evaluate", "free_names",
    "parse", "unparse", "walk",
]
