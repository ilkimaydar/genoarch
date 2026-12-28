"""The S19 rule table: a YAML file, a loader that validates it, and the compiled form the engine runs (task IMP17, S19 backlog task 3).

The loader refuses a table (by raising `TableError` with every problem it found, not just the first) when:

* the YAML has a duplicate key, an unknown key or a value of the wrong shape;
* a rule id is repeated, is not in the plan, or sits in a plan group of another scope;
* an expression does not parse, names something that is not defined, reads a field that does not exist on `CaseSpec`, `CaseIntake`, `PriorTest`,
  `PriorVariant` or `TriageConfig`, or compares an enumerated field with a value that is not one of its allowed values;
* a rule's `config` list differs from the configuration constants its expressions use;
* a code is not in the table's own code list, or the code lists differ from the `Literal` types of the shipped models;
* a rule row differs from `genoarch_schema.intake.RULES` (code, severity, consumers, ask key, effect), or a named set that the schema package
  defines differs from the schema package's constant.

Nothing here evaluates a case; `engine.py` does that.
"""
from __future__ import annotations

import types
import typing
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Optional, Union

import yaml
from genoarch_schema import CaseSpec, canonical_json, sha256_hex
from genoarch_schema.case import CASE_SPEC_RULES, EXOME_GENOME_METHODS, NEEDS_BUILD_METHODS, RAW_DATA_KINDS, SEQ_METHODS
from genoarch_schema.intake import (
    INTAKE_RULES,
    RULES,
    RULESET_VERSION,
    CaseIntake,
    ItemStatus,
    LedgerRow,
    Priority,
    PriorVariantRow,
    RerunReason,
    Severity,
    TriageAbstention,
    TriageConfig,
    Verdict,
)
from pydantic import BaseModel, ConfigDict, ValidationError

from . import expr
from .expr import Attr, Binary, Call, ExprError, ListLit, Lit, Macro, Name, Node, Unary

TABLE_FORMAT = "genoarch-intake-rule-table/1"
DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_TABLE_PATH = DATA_DIR / "s19_rules.yaml"
CASE_SCOPE = "case"
EXTRA_PROPERTIES = ("present_phenotypes", "absent_phenotypes")  # CaseSpec properties that the engine adds to the case view


class TableError(ValueError):
    """The rule table is not valid. `problems` lists every problem found, each starting with where it is."""

    def __init__(self, problems: list[str], what: str = "rule table") -> None:
        self.problems = list(problems)
        shown = "; ".join(self.problems[:8])
        more = f" (and {len(self.problems) - 8} more)" if len(self.problems) > 8 else ""
        super().__init__(f"{len(self.problems)} problem(s) in the {what}: {shown}{more}")


# ---- YAML -----------------------------------------------------------------------------------------------------------------------
class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that refuses a duplicate mapping key (PyYAML silently keeps the last one)."""


def _construct_unique_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise yaml.constructor.ConstructorError(None, None, f"duplicate key {key!r}", key_node.start_mark)
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping)


def load_yaml_text(text: str, what: str = "rule table") -> Any:
    """Parse YAML with the safe loader and refuse duplicate keys. Raises TableError (naming `what`) for a YAML syntax problem."""
    try:
        return yaml.load(text, Loader=_UniqueKeyLoader)  # noqa: S506 - the loader is a SafeLoader subclass
    except yaml.YAMLError as exc:
        raise TableError([f"yaml: {str(exc).splitlines()[0] if str(exc) else 'syntax error'}"], what) from exc


# ---- shape of the table (pydantic, strict about keys) ---------------------------------------------------------------------------------
class _Row(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class OutcomeRow(_Row):
    when: Optional[str] = None
    status: str
    code: Optional[str] = None
    severity: Optional[str] = None
    each: Optional[str] = None
    resolves_with: Optional[str] = None


class RuleRow(_Row):
    id: str
    title: str
    source: str
    scope: str
    code: str
    severity: str
    consumers: list[str]
    ask: str
    effect: str
    abstention_code: Optional[str] = None
    config: list[str]
    resolves_with: str
    vars: dict[str, str] = {}
    outcomes: list[OutcomeRow]


class ScopeRow(_Row):
    over: Optional[str] = None
    var: Optional[str] = None
    subject: Optional[str] = None
    vars: dict[str, str] = {}


class PlanRow(_Row):
    scope: str
    rules: list[str]


class VerdictRow(_Row):
    verdict: str
    when_missing_severity: Optional[str] = None


class RequestsRow(_Row):
    statuses: list[str]
    priority_by_severity: dict[str, str]
    priority_order: list[str]


class ValueRow(_Row):
    when: Optional[str] = None
    value: str


class RerunRow(_Row):
    reason: str
    restart_stage: str
    when: str


class LedgerSection(_Row):
    scope: str
    vars: dict[str, str] = {}
    years_elapsed: str
    elapsed_class: list[ValueRow]
    strong_negative: str
    basis: list[ValueRow]
    rerun: list[RerunRow]


class FlagRow(_Row):
    flag: str
    when: str


class PriorVariantsSection(_Row):
    scope: str
    vars: dict[str, str] = {}
    flags: list[FlagRow]
    priority: list[ValueRow]


class RefusalRow(_Row):
    id: str
    title: str
    source: str
    code: str
    over: str
    var: str
    index: str
    when: str
    path: str


class SchemaRulesRow(_Row):
    intake: list[str]
    case_spec: list[str]


class CodesRow(_Row):
    item: list[str]
    abstention: list[str]
    status: list[str]
    severity: list[str]
    verdict: list[str]
    priority: list[str]
    flag: list[str]
    rerun_reason: list[str]
    restart_stage: list[str]
    elapsed_class: list[str]
    basis: list[str]


class TableRow(_Row):
    format: str
    ruleset_version: str
    profile: str
    sources: list[str]
    codes: CodesRow
    sets: dict[str, list[str]]
    vars: dict[str, str]
    scopes: dict[str, ScopeRow]
    plan: list[PlanRow]
    rules: list[RuleRow]
    verdict: list[VerdictRow]
    requests: RequestsRow
    ledger: LedgerSection
    prior_variants: PriorVariantsSection
    refusals: list[RefusalRow]
    schema_rules: SchemaRulesRow


# ---- compiled form ------------------------------------------------------------------------------------------------------------------
Binding = tuple[str, Node]


@dataclass(frozen=True)
class CompiledOutcome:
    when: Optional[Node]
    status: str
    code: Optional[str]
    severity: Optional[str]
    each: Optional[Node]
    resolves_with: Optional[str]


@dataclass(frozen=True)
class CompiledRule:
    id: str
    title: str
    source: str
    scope: str
    code: str
    severity: str
    consumers: tuple[str, ...]
    ask: str
    effect: str
    abstention_code: Optional[str]
    config: tuple[str, ...]
    resolves_with: str
    vars: tuple[Binding, ...]
    outcomes: tuple[CompiledOutcome, ...]


@dataclass(frozen=True)
class CompiledScope:
    name: str
    over: Optional[Node]
    var: Optional[str]
    subject: Optional[Node]
    vars: tuple[Binding, ...]


@dataclass(frozen=True)
class CompiledValue:
    when: Optional[Node]
    value: str


@dataclass(frozen=True)
class CompiledRerun:
    reason: str
    restart_stage: str
    when: Node


@dataclass(frozen=True)
class CompiledFlag:
    flag: str
    when: Node


@dataclass(frozen=True)
class CompiledRefusal:
    id: str
    code: str
    over: Node
    var: str
    index: str
    when: Node
    path: str


@dataclass(frozen=True)
class CompiledLedger:
    scope: str
    vars: tuple[Binding, ...]
    years_elapsed: Node
    elapsed_class: tuple[CompiledValue, ...]
    strong_negative: Node
    basis: tuple[CompiledValue, ...]
    rerun: tuple[CompiledRerun, ...]


@dataclass(frozen=True)
class CompiledPriorVariants:
    scope: str
    vars: tuple[Binding, ...]
    flags: tuple[CompiledFlag, ...]
    priority: tuple[CompiledValue, ...]


@dataclass(frozen=True)
class RuleTable:
    """A validated, compiled rule table. Build one with `load_table` or `compile_table`; the default is `default_table()`."""

    raw: Mapping[str, Any]
    digest: str
    ruleset_version: str
    profile: str
    codes: Mapping[str, tuple[str, ...]]
    sets: Mapping[str, frozenset[str]]
    vars: tuple[Binding, ...]
    scopes: Mapping[str, CompiledScope]
    plan: tuple[tuple[str, tuple[str, ...]], ...]
    rules: Mapping[str, CompiledRule]
    verdict: tuple[tuple[str, Optional[str]], ...]
    request_statuses: tuple[str, ...]
    priority_by_severity: Mapping[str, str]
    priority_order: tuple[str, ...]
    ledger: CompiledLedger
    prior_variants: CompiledPriorVariants
    refusals: tuple[CompiledRefusal, ...]
    schema_rules: Mapping[str, tuple[str, ...]]
    config_names: frozenset[str] = field(default_factory=frozenset)

    def rule(self, rule_id: str) -> CompiledRule:
        """The compiled rule with this id (KeyError when there is none)."""
        return self.rules[rule_id]

    def resolves_with(self, rule_id: str, code: Optional[str] = None) -> str:
        """The `resolves_with` text for a rule, or the outcome-specific text when an outcome with this item code has its own."""
        rule = self.rules[rule_id]
        for outcome in rule.outcomes:
            if code is not None and outcome.code == code and outcome.resolves_with:
                return outcome.resolves_with
        return rule.resolves_with

    def rule_ids(self) -> list[str]:
        """Rule ids in plan order (the order the checklist is emitted in)."""
        return [rule_id for _, ids in self.plan for rule_id in ids]


# ---- static types for the checker ---------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class T:
    """A static type. kind: model, list, dict, scalar, null, any, config, sets, setval."""

    kind: str
    cls: Optional[type] = None
    elem: Optional["T"] = None
    scalar: Optional[str] = None  # str, int or bool, for kind scalar and setval
    values: Optional[frozenset[Any]] = None  # allowed values of an enumerated field, or the members of a set
    names: Optional[frozenset[str]] = None  # the set names, for kind sets
    nullable: bool = False


ANY = T("any")
NULL = T("null")
STR = T("scalar", scalar="str")
INT = T("scalar", scalar="int")
BOOL = T("scalar", scalar="bool")


def _from_annotation(annotation: Any) -> T:
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is typing.Annotated:
        return _from_annotation(args[0])
    if origin in (Union, getattr(types, "UnionType", Union)):
        inner = [a for a in args if a is not type(None)]
        if len(inner) == 1:
            base = _from_annotation(inner[0])
            return T(**{**base.__dict__, "nullable": True})
        return ANY
    if origin is Literal:
        scalar = "int" if all(isinstance(a, int) and not isinstance(a, bool) for a in args) else "str"
        return T("scalar", scalar=scalar, values=frozenset(args))
    if origin in (list, set, frozenset):
        return T("list", elem=_from_annotation(args[0]) if args else ANY)
    if origin is dict:
        return T("dict", elem=_from_annotation(args[1]) if len(args) == 2 else ANY)
    if annotation is str:
        return STR
    if annotation is bool:
        return BOOL
    if annotation is int:
        return INT
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return T("model", cls=annotation)
    return ANY


def _field_type(cls: type, name: str) -> Optional[T]:
    fields = getattr(cls, "model_fields", {})
    if name in fields:
        return _from_annotation(fields[name].annotation)
    if cls is CaseSpec and name in EXTRA_PROPERTIES:
        return T("list", elem=STR)
    return None


def _unify(a: T, b: T) -> T:
    if a.kind == "null":
        return T(**{**b.__dict__, "nullable": True}) if b.kind != "null" else NULL
    if b.kind == "null":
        return T(**{**a.__dict__, "nullable": True})
    if a.kind == b.kind and a.scalar == b.scalar and a.cls == b.cls:
        return T(**{**a.__dict__, "nullable": a.nullable or b.nullable})
    return ANY


class _Checker:
    """Walks expressions, infers types, reports unknown names and fields, and collects the configuration constants that are read."""

    def __init__(self, sets: Mapping[str, frozenset[str]], problems: list[str]) -> None:
        self.sets = sets
        self.problems = problems
        self.config_refs: set[str] = set()
        self.roots: dict[str, T] = {
            "case": T("model", cls=CaseSpec),
            "intake": T("model", cls=CaseIntake),
            "config": T("config", cls=TriageConfig),
            "sets": T("sets", names=frozenset(sets)),
        }

    def problem(self, where: str, text: str) -> None:
        self.problems.append(f"{where}: {text}")

    def infer(self, node: Node, env: Mapping[str, T], where: str) -> T:
        if isinstance(node, Lit):
            if node.value is None:
                return NULL
            return BOOL if isinstance(node.value, bool) else INT if isinstance(node.value, int) else STR
        if isinstance(node, Name):
            if node.name in env:
                return env[node.name]
            if node.name in self.roots:
                return self.roots[node.name]
            self.problem(where, f"unknown name '{node.name}'")
            return ANY
        if isinstance(node, ListLit):
            elems = [self.infer(i, env, where) for i in node.items]
            return T("list", elem=elems[0] if elems and all(e == elems[0] for e in elems) else ANY)
        if isinstance(node, Attr):
            return self._attr(node, env, where)
        if isinstance(node, Call):
            return self._call(node, env, where)
        if isinstance(node, Macro):
            return self._macro(node, env, where)
        if isinstance(node, Unary):
            operand = self.infer(node.operand, env, where)
            if node.op == "-":
                self._need_int(operand, where, "unary '-'")
                return INT
            return BOOL
        return self._binary(node, env, where)

    def _attr(self, node: Attr, env: Mapping[str, T], where: str) -> T:
        obj = self.infer(node.obj, env, where)
        if obj.kind == "any":
            return ANY
        if obj.kind == "model" and obj.cls is not None:
            found = _field_type(obj.cls, node.attr)
            if found is None:
                self.problem(where, f"no field '{node.attr}' on {obj.cls.__name__}")
                return ANY
            return found
        if obj.kind == "config" and obj.cls is not None:
            if node.attr not in obj.cls.model_fields:
                self.problem(where, f"no configuration constant '{node.attr}'")
                return ANY
            self.config_refs.add(node.attr)
            return INT
        if obj.kind == "sets":
            if node.attr not in (obj.names or frozenset()):
                self.problem(where, f"no named set '{node.attr}'")
                return ANY
            return T("setval", scalar="str", values=self.sets[node.attr])
        if obj.kind == "dict":
            return obj.elem or ANY
        self.problem(where, f"cannot read field '{node.attr}' from a {obj.kind}")
        return ANY

    def _call(self, node: Call, env: Mapping[str, T], where: str) -> T:
        args = [self.infer(a, env, where) for a in node.args]
        if node.func == "len":
            return INT
        if node.func == "any_in":
            left, right = args
            if left.kind == "list" and left.elem is not None and left.elem.values is not None and right.kind == "setval" and right.values:
                extra = sorted(set(right.values) - set(left.elem.values))
                if extra:
                    self.problem(where, f"any_in compares with values that the field does not allow: {extra}")
            return BOOL
        if node.func == "first":
            if args[0].kind == "list" and args[0].elem is not None:
                return T(**{**args[0].elem.__dict__, "nullable": True})
            return ANY
        if node.func == "values":
            return T("list", elem=ANY)
        return _unify(args[1], args[2])  # if(cond, a, b)

    def _macro(self, node: Macro, env: Mapping[str, T], where: str) -> T:
        seq = self.infer(node.seq, env, where)
        if node.var in env or node.var in self.roots:
            self.problem(where, f"macro variable '{node.var}' hides another name")
        if seq.kind == "list":
            elem = seq.elem or ANY
        elif seq.kind == "setval":
            elem = T("scalar", scalar="str", values=seq.values)
        else:
            if seq.kind != "any":
                self.problem(where, f"{node.kind} needs a list, found a {seq.kind}")
            elem = ANY
        body = self.infer(node.body, {**env, node.var: elem}, where)
        if node.kind in ("exists", "all"):
            return BOOL
        if node.kind == "count":
            return INT
        if node.kind == "filter":
            return seq if seq.kind == "list" else T("list", elem=elem)
        return T("list", elem=body)

    def _need_int(self, typ: T, where: str, what: str) -> None:
        if typ.kind in ("list", "dict", "model", "sets", "setval", "config") or (typ.kind == "scalar" and typ.scalar != "int"):
            self.problem(where, f"{what} needs integers")

    def _binary(self, node: Binary, env: Mapping[str, T], where: str) -> T:
        left, right = self.infer(node.left, env, where), self.infer(node.right, env, where)
        op = node.op
        if op in ("and", "or"):
            return BOOL
        if op in ("+", "-"):
            self._need_int(left, where, f"'{op}'")
            self._need_int(right, where, f"'{op}'")
            return INT
        if op in ("<", "<=", ">", ">="):
            self._need_int(left, where, f"'{op}'")
            self._need_int(right, where, f"'{op}'")
            return BOOL
        if op in ("==", "!="):
            self._check_literal(left, node.right, where)
            self._check_literal(right, node.left, where)
        else:  # in, not in
            self._check_membership(left, node.left, right, node.right, where)
        return BOOL

    def _check_literal(self, typ: T, other: Node, where: str) -> None:
        if typ.kind == "scalar" and typ.values is not None and isinstance(other, Lit) and isinstance(other.value, str) and other.value not in typ.values:
            self.problem(where, f"'{other.value}' is not an allowed value of the field (allowed: {sorted(typ.values)})")

    def _check_membership(self, left: T, left_node: Node, right: T, right_node: Node, where: str) -> None:
        if left.kind == "scalar" and left.values is not None:
            if isinstance(right_node, ListLit):
                for item in right_node.items:
                    self._check_literal(left, item, where)
            elif right.kind == "setval" and right.values:
                extra = sorted(set(right.values) - set(left.values))
                if extra:
                    self.problem(where, f"the set holds values that the field does not allow: {extra}")
        if right.kind == "list" and right.elem is not None and right.elem.values is not None:
            self._check_literal(right.elem, left_node, where)


# ---- compile ------------------------------------------------------------------------------------------------------------------------
def literal_values(annotation: Any) -> tuple[Any, ...]:
    """The allowed values of a Literal annotation, or of a list of Literal items."""
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is typing.Annotated:
        return literal_values(args[0])
    if origin is list:
        return literal_values(args[0])
    return tuple(args) if origin is Literal else ()


MODEL_LITERALS: dict[str, tuple[Any, ...]] = {
    "status": typing.get_args(ItemStatus),
    "severity": typing.get_args(Severity),
    "verdict": typing.get_args(Verdict),
    "priority": typing.get_args(Priority),
    "abstention": literal_values(TriageAbstention.model_fields["code"].annotation),
    "flag": literal_values(PriorVariantRow.model_fields["flags"].annotation),
    "rerun_reason": literal_values(RerunReason.model_fields["reason"].annotation),
    "restart_stage": literal_values(RerunReason.model_fields["restart_stage"].annotation),
    "elapsed_class": literal_values(LedgerRow.model_fields["elapsed_class"].annotation),
    "basis": literal_values(LedgerRow.model_fields["basis"].annotation),
}
SCHEMA_SETS = {
    "SEQ_METHODS": SEQ_METHODS, "EXOME_GENOME_METHODS": EXOME_GENOME_METHODS, "NEEDS_BUILD_METHODS": NEEDS_BUILD_METHODS, "RAW_DATA_KINDS": RAW_DATA_KINDS,
}
NAME = r"^[a-z][a-z0-9_]{0,30}$"


class _Compiler:
    def __init__(self, row: TableRow, raw: Mapping[str, Any]) -> None:
        self.row = row
        self.raw = raw
        self.problems: list[str] = []
        self.sets: dict[str, frozenset[str]] = {name: frozenset(members) for name, members in row.sets.items()}
        self.checker = _Checker(self.sets, self.problems)

    # ---- helpers
    def problem(self, where: str, text: str) -> None:
        self.problems.append(f"{where}: {text}")

    def parse(self, text: str, where: str) -> Optional[Node]:
        try:
            return expr.parse(text)
        except ExprError as exc:
            self.problem(where, f"expression does not parse ({exc}): {text[:80]}")
            return None

    def bindings(
        self, raw: Mapping[str, str], env: dict[str, T], where: str
    ) -> tuple[Binding, ...]:
        """Parse and type a mapping of variable name to expression, in order, adding each variable to `env`."""
        out: list[Binding] = []
        for name, text in raw.items():
            spot = f"{where}.{name}"
            if not _name_ok(name):
                self.problem(spot, "a variable name is lower-case letters, digits and underscores")
            if name in env or name in self.checker.roots or name in expr.KEYWORDS:
                self.problem(spot, "a variable name must be new")
            node = self.parse(text, spot)
            if node is None:
                env[name] = ANY
                continue
            env[name] = self.checker.infer(node, env, spot)
            out.append((name, node))
        return tuple(out)

    def check_member(self, where: str, value: str, allowed: Union[list[str], tuple[Any, ...], frozenset[Any]], what: str) -> None:
        if value not in allowed:
            self.problem(where, f"{what} '{value}' is not in the code list")

    # ---- sections
    def check_header(self) -> None:
        if self.row.format != TABLE_FORMAT:
            self.problem("format", f"expected {TABLE_FORMAT}")
        if self.row.ruleset_version != RULESET_VERSION:
            self.problem("ruleset_version", f"the table says {self.row.ruleset_version}, the schema package says {RULESET_VERSION}")
        if self.row.profile != "s19-reference":
            self.problem("profile", "only the s19-reference profile is defined")
        for index, source in enumerate(self.row.sources):
            if not source.strip():
                self.problem(f"sources[{index}]", "empty")

    def check_codes(self) -> None:
        codes = self.row.codes.model_dump()
        for key, expected in MODEL_LITERALS.items():
            listed = codes[key]
            if len(set(listed)) != len(listed):
                self.problem(f"codes.{key}", "repeated code")
            if set(listed) != set(expected):
                self.problem(f"codes.{key}", f"differs from the shipped models: table {sorted(listed)}, models {sorted(expected)}")
        items = codes["item"]
        if len(set(items)) != len(items):
            self.problem("codes.item", "repeated code")
        for code in items:
            if not code.replace("_", "").isalnum() or code != code.upper():
                self.problem("codes.item", f"'{code}' is not an upper-case code")
        base = {values[0] for values in RULES.values()}
        missing = sorted(base - set(items))
        if missing:
            self.problem("codes.item", f"missing rule codes of the shipped models: {missing}")

    def check_sets(self) -> None:
        for name, members in self.row.sets.items():
            if not _upper_name_ok(name):
                self.problem(f"sets.{name}", "a set name is upper case with underscores")
            if len(set(members)) != len(members) or not members:
                self.problem(f"sets.{name}", "a set is non-empty and has no repeated member")
        for name, constant in SCHEMA_SETS.items():
            if name not in self.sets:
                self.problem(f"sets.{name}", "missing")
            elif self.sets[name] != frozenset(constant):
                self.problem(f"sets.{name}", f"differs from the schema package: {sorted(self.sets[name] ^ frozenset(constant))}")

    def compile_rules(self, global_env: dict[str, T], scope_envs: dict[str, dict[str, T]], scopes: dict[str, CompiledScope]) -> dict[str, CompiledRule]:
        rules: dict[str, CompiledRule] = {}
        codes = self.row.codes
        for rule in self.row.rules:
            where = f"rules.{rule.id}"
            if rule.id in rules:
                self.problem(where, "repeated rule id")
                continue
            if rule.id not in RULES:
                self.problem(where, "no such rule in the shipped models")
            else:
                shipped = RULES[rule.id]
                mine = (rule.code, rule.severity, rule.consumers, rule.ask, rule.effect)
                if mine != (shipped[0], shipped[1], shipped[2], shipped[3], shipped[4]):
                    self.problem(where, f"code, severity, consumers, ask key or effect differs from genoarch_schema.intake.RULES: {mine} against {shipped}")
            if rule.scope not in scopes:
                self.problem(where, f"unknown scope '{rule.scope}'")
                continue
            self.check_member(where, rule.code, codes.item, "code")
            self.check_member(where, rule.severity, codes.severity, "severity")
            if rule.severity == "BLOCKING":
                if rule.abstention_code is None:
                    self.problem(where, "a BLOCKING rule needs an abstention_code")
                else:
                    self.check_member(where, rule.abstention_code, codes.abstention, "abstention_code")
            elif rule.abstention_code is not None:
                self.problem(where, "only a BLOCKING rule has an abstention_code")
            if not rule.resolves_with.strip() or len(rule.resolves_with) > 300:
                self.problem(where, "resolves_with is 1 to 300 characters")
            if not rule.outcomes:
                self.problem(where, "a rule needs at least one outcome")
            env = dict(scope_envs[rule.scope])
            rule_vars = self.bindings(rule.vars, env, f"{where}.vars")
            outcomes: list[CompiledOutcome] = []
            for index, outcome in enumerate(rule.outcomes):
                spot = f"{where}.outcomes[{index}]"
                last = index == len(rule.outcomes) - 1
                if (outcome.when is None) != last:
                    self.problem(spot, "the last outcome, and only the last, has no 'when' (it is the default)")
                self.check_member(spot, outcome.status, codes.status, "status")
                if outcome.code is not None:
                    self.check_member(spot, outcome.code, codes.item, "code")
                if outcome.severity is not None:
                    self.check_member(spot, outcome.severity, codes.severity, "severity")
                when = self.parse(outcome.when, f"{spot}.when") if outcome.when is not None else None
                if when is not None:
                    self.checker.infer(when, env, f"{spot}.when")
                each = self.parse(outcome.each, f"{spot}.each") if outcome.each is not None else None
                if each is not None:
                    each_type = self.checker.infer(each, env, f"{spot}.each")
                    if each_type.kind not in ("list", "any"):
                        self.problem(f"{spot}.each", "'each' must be a list")
                    if rule.scope != CASE_SCOPE:
                        self.problem(f"{spot}.each", "'each' is for case-scope rules")
                outcomes.append(CompiledOutcome(when, outcome.status, outcome.code, outcome.severity, each, outcome.resolves_with))
            used = self.rule_config_use(rule, global_env, scopes)
            if set(rule.config) != used:
                self.problem(where, f"config list {sorted(rule.config)} differs from the constants the expressions use {sorted(used)}")
            rules[rule.id] = CompiledRule(
                rule.id, rule.title, rule.source, rule.scope, rule.code, rule.severity, tuple(rule.consumers), rule.ask, rule.effect, rule.abstention_code,
                tuple(rule.config), rule.resolves_with, rule_vars, tuple(outcomes),
            )
        missing = sorted(set(RULES) - set(rules))
        if missing:
            self.problem("rules", f"rules of the shipped models missing from the table: {missing}")
        return rules

    def rule_config_use(self, rule: RuleRow, global_env: Mapping[str, T], scopes: Mapping[str, CompiledScope]) -> set[str]:
        """Configuration constants used by a rule, following variable definitions (global, scope and rule level) transitively."""
        definitions: dict[str, str] = {}
        definitions.update(self.row.vars)
        if rule.scope in self.row.scopes:
            definitions.update(self.row.scopes[rule.scope].vars)
        definitions.update(rule.vars)
        texts = [o.when for o in rule.outcomes if o.when] + [o.each for o in rule.outcomes if o.each]
        return self.config_use(texts, definitions)

    def config_use(self, texts: list[str], definitions: Mapping[str, str]) -> set[str]:
        seen: set[str] = set()
        found: set[str] = set()
        pending = list(texts)
        while pending:
            text = pending.pop()
            try:
                node = expr.parse(text)
            except ExprError:
                continue
            for item in expr.walk(node):
                if isinstance(item, Attr) and isinstance(item.obj, Name) and item.obj.name == "config":
                    found.add(item.attr)
            for name in expr.free_names(node):
                if name in definitions and name not in seen:
                    seen.add(name)
                    pending.append(definitions[name])
        return found

    def check_plan(self, scopes: Mapping[str, CompiledScope], rules: Mapping[str, CompiledRule]) -> tuple[tuple[str, tuple[str, ...]], ...]:
        planned: list[str] = []
        groups: list[tuple[str, tuple[str, ...]]] = []
        for index, group in enumerate(self.row.plan):
            where = f"plan[{index}]"
            if group.scope not in scopes:
                self.problem(where, f"unknown scope '{group.scope}'")
            for rule_id in group.rules:
                planned.append(rule_id)
                if rule_id not in rules:
                    self.problem(where, f"unknown rule '{rule_id}'")
                elif rules[rule_id].scope != group.scope:
                    self.problem(where, f"rule {rule_id} has scope '{rules[rule_id].scope}' but sits in a '{group.scope}' group")
            groups.append((group.scope, tuple(group.rules)))
        repeated = sorted({r for r in planned if planned.count(r) > 1})
        if repeated:
            self.problem("plan", f"rules planned more than once: {repeated}")
        unplanned = sorted(set(rules) - set(planned))
        if unplanned:
            self.problem("plan", f"rules not in the plan: {unplanned}")
        return tuple(groups)

    def compile_scopes(self, global_env: dict[str, T]) -> tuple[dict[str, CompiledScope], dict[str, dict[str, T]]]:
        scopes: dict[str, CompiledScope] = {}
        envs: dict[str, dict[str, T]] = {}
        if CASE_SCOPE not in self.row.scopes:
            self.problem("scopes", "a 'case' scope is required")
        for name, scope in self.row.scopes.items():
            where = f"scopes.{name}"
            env = dict(global_env)
            over = subject = None
            if name == CASE_SCOPE:
                if scope.over or scope.var or scope.subject or scope.vars:
                    self.problem(where, "the case scope runs once and has no over, var, subject or vars")
            else:
                if not (scope.over and scope.var and scope.subject):
                    self.problem(where, "a per-element scope needs over, var and subject")
                    continue
                over = self.parse(scope.over, f"{where}.over")
                over_type = self.checker.infer(over, env, f"{where}.over") if over is not None else ANY
                if over_type.kind not in ("list", "any"):
                    self.problem(f"{where}.over", "must be a list")
                if not _name_ok(scope.var) or scope.var in env or scope.var in self.checker.roots:
                    self.problem(f"{where}.var", "must be a new lower-case name")
                env[scope.var] = over_type.elem if over_type.kind == "list" and over_type.elem is not None else ANY
                subject = self.parse(scope.subject, f"{where}.subject")
                if subject is not None:
                    self.checker.infer(subject, env, f"{where}.subject")
            bound = self.bindings(scope.vars, env, f"{where}.vars")
            scopes[name] = CompiledScope(name, over, scope.var, subject, bound)
            envs[name] = env
        return scopes, envs

    def compile_ledger(self, scopes: Mapping[str, CompiledScope], scope_envs: Mapping[str, dict[str, T]]) -> CompiledLedger:
        section = self.row.ledger
        where = "ledger"
        if section.scope not in scopes or section.scope == CASE_SCOPE:
            self.problem(where, "the ledger needs a per-element scope")
            return CompiledLedger(section.scope, (), Lit(None), (), Lit(False), (), ())
        env = dict(scope_envs[section.scope])
        bound = self.bindings(section.vars, env, f"{where}.vars")
        years = self.parse(section.years_elapsed, f"{where}.years_elapsed") or Lit(None)
        self.checker.infer(years, env, f"{where}.years_elapsed")
        strong = self.parse(section.strong_negative, f"{where}.strong_negative") or Lit(False)
        self.checker.infer(strong, env, f"{where}.strong_negative")
        elapsed = self.value_rows(section.elapsed_class, env, self.row.codes.elapsed_class, f"{where}.elapsed_class")
        basis = self.value_rows(section.basis, env, self.row.codes.basis, f"{where}.basis")
        env["elapsed_class"] = T("scalar", scalar="str", values=frozenset(self.row.codes.elapsed_class))
        rerun: list[CompiledRerun] = []
        for index, item in enumerate(section.rerun):
            spot = f"{where}.rerun[{index}]"
            self.check_member(spot, item.reason, self.row.codes.rerun_reason, "reason")
            self.check_member(spot, item.restart_stage, self.row.codes.restart_stage, "restart_stage")
            when = self.parse(item.when, f"{spot}.when")
            if when is not None:
                self.checker.infer(when, env, f"{spot}.when")
                rerun.append(CompiledRerun(item.reason, item.restart_stage, when))
        reasons = [r.reason for r in section.rerun]
        if len(set(reasons)) != len(reasons):
            self.problem(f"{where}.rerun", "a reason is listed twice")
        return CompiledLedger(section.scope, bound, years, tuple(elapsed), strong, tuple(basis), tuple(rerun))

    def value_rows(self, rows: list[ValueRow], env: Mapping[str, T], allowed: list[str], where: str) -> list[CompiledValue]:
        out: list[CompiledValue] = []
        for index, item in enumerate(rows):
            spot = f"{where}[{index}]"
            self.check_member(spot, item.value, allowed, "value")
            if (item.when is None) != (index == len(rows) - 1):
                self.problem(spot, "the last entry, and only the last, has no 'when' (it is the default)")
            node = self.parse(item.when, f"{spot}.when") if item.when is not None else None
            if node is not None:
                self.checker.infer(node, env, f"{spot}.when")
            out.append(CompiledValue(node, item.value))
        return out

    def compile_prior_variants(self, scopes: Mapping[str, CompiledScope], scope_envs: Mapping[str, dict[str, T]]) -> CompiledPriorVariants:
        section = self.row.prior_variants
        where = "prior_variants"
        if section.scope not in scopes or section.scope == CASE_SCOPE:
            self.problem(where, "the prior-variant section needs a per-element scope")
            return CompiledPriorVariants(section.scope, (), (), ())
        env = dict(scope_envs[section.scope])
        bound = self.bindings(section.vars, env, f"{where}.vars")
        flags: list[CompiledFlag] = []
        for index, item in enumerate(section.flags):
            spot = f"{where}.flags[{index}]"
            self.check_member(spot, item.flag, self.row.codes.flag, "flag")
            when = self.parse(item.when, f"{spot}.when")
            if when is not None:
                self.checker.infer(when, env, f"{spot}.when")
                flags.append(CompiledFlag(item.flag, when))
        names = [f.flag for f in section.flags]
        if len(set(names)) != len(names):
            self.problem(f"{where}.flags", "a flag is listed twice")
        if set(names) != set(self.row.codes.flag):
            self.problem(f"{where}.flags", "every flag of the code list needs a condition")
        env["flags"] = T("list", elem=STR)
        priority = self.value_rows(section.priority, env, self.row.codes.priority, f"{where}.priority")
        return CompiledPriorVariants(section.scope, bound, tuple(flags), tuple(priority))

    def compile_refusals(self, global_env: Mapping[str, T]) -> tuple[CompiledRefusal, ...]:
        out: list[CompiledRefusal] = []
        seen: set[str] = set()
        for index, item in enumerate(self.row.refusals):
            where = f"refusals[{index}]"
            if item.id in seen:
                self.problem(where, "repeated refusal id")
            seen.add(item.id)
            self.check_member(where, item.code, self.row.codes.abstention, "code")
            over = self.parse(item.over, f"{where}.over")
            over_type = self.checker.infer(over, dict(global_env), f"{where}.over") if over is not None else ANY
            env = dict(global_env)
            env[item.var] = over_type.elem if over_type.kind == "list" and over_type.elem is not None else ANY
            env[item.index] = INT
            when = self.parse(item.when, f"{where}.when")
            if when is not None:
                self.checker.infer(when, env, f"{where}.when")
            if "{" + item.index + "}" not in item.path:
                self.problem(f"{where}.path", f"the path must contain {{{item.index}}}")
            if over is not None and when is not None:
                out.append(CompiledRefusal(item.id, item.code, over, item.var, item.index, when, item.path))
        return tuple(out)

    def check_verdict_and_requests(self) -> tuple[tuple[tuple[str, Optional[str]], ...], dict[str, str]]:
        entries: list[tuple[str, Optional[str]]] = []
        for index, item in enumerate(self.row.verdict):
            where = f"verdict[{index}]"
            self.check_member(where, item.verdict, self.row.codes.verdict, "verdict")
            if item.when_missing_severity is not None:
                self.check_member(where, item.when_missing_severity, self.row.codes.severity, "severity")
            if (item.when_missing_severity is None) != (index == len(self.row.verdict) - 1):
                self.problem(where, "the last entry, and only the last, has no when_missing_severity (it is the default)")
            entries.append((item.verdict, item.when_missing_severity))
        if {v for v, _ in entries} != set(self.row.codes.verdict):
            self.problem("verdict", "every verdict must appear exactly once")
        req = self.row.requests
        for status in req.statuses:
            self.check_member("requests.statuses", status, self.row.codes.status, "status")
        if set(req.priority_by_severity) != set(self.row.codes.severity):
            self.problem("requests.priority_by_severity", "needs one priority per severity")
        for severity, priority in req.priority_by_severity.items():
            self.check_member("requests.priority_by_severity", priority, self.row.codes.priority, "priority")
        if sorted(req.priority_order) != sorted(self.row.codes.priority):
            self.problem("requests.priority_order", "must list every priority once")
        return tuple(entries), dict(req.priority_by_severity)

    def check_schema_rules(self) -> None:
        if set(self.row.schema_rules.intake) != set(INTAKE_RULES):
            self.problem("schema_rules.intake", f"differs from INTAKE_RULES: {sorted(set(self.row.schema_rules.intake) ^ set(INTAKE_RULES))}")
        if set(self.row.schema_rules.case_spec) != set(CASE_SPEC_RULES):
            self.problem("schema_rules.case_spec", f"differs from CASE_SPEC_RULES: {sorted(set(self.row.schema_rules.case_spec) ^ set(CASE_SPEC_RULES))}")

    def check_text(self) -> None:
        """Texts that reach people carry no address-like or very long content."""
        for rule in self.row.rules:
            for text in [rule.title, rule.effect, rule.resolves_with] + [o.resolves_with or "" for o in rule.outcomes]:
                if "@" in text or "http" in text.lower():
                    self.problem(f"rules.{rule.id}", "text must not contain an address or a link")
                if len(text) > 300:
                    self.problem(f"rules.{rule.id}", "text longer than 300 characters")

    def run(self) -> RuleTable:
        self.check_header()
        self.check_codes()
        self.check_sets()
        global_env: dict[str, T] = {}
        global_vars = self.bindings(self.row.vars, global_env, "vars")
        scopes, scope_envs = self.compile_scopes(global_env)
        rules = self.compile_rules(global_env, scope_envs, scopes)
        plan = self.check_plan(scopes, rules)
        verdict, priority_by_severity = self.check_verdict_and_requests()
        ledger = self.compile_ledger(scopes, scope_envs)
        priors = self.compile_prior_variants(scopes, scope_envs)
        refusals = self.compile_refusals(global_env)
        self.check_schema_rules()
        self.check_text()
        if self.problems:
            raise TableError(self.problems)
        return RuleTable(
            raw=self.raw, digest="sha256:" + sha256_hex(self.raw), ruleset_version=self.row.ruleset_version, profile=self.row.profile,
            codes={key: tuple(value) for key, value in self.row.codes.model_dump().items()}, sets=dict(self.sets), vars=global_vars, scopes=scopes,
            plan=plan, rules=rules, verdict=verdict, request_statuses=tuple(self.row.requests.statuses), priority_by_severity=priority_by_severity,
            priority_order=tuple(self.row.requests.priority_order), ledger=ledger, prior_variants=priors, refusals=refusals,
            schema_rules={"intake": tuple(self.row.schema_rules.intake), "case_spec": tuple(self.row.schema_rules.case_spec)},
            config_names=frozenset(TriageConfig.model_fields),
        )


def _name_ok(name: str) -> bool:
    import re

    return re.match(NAME, name) is not None


def _upper_name_ok(name: str) -> bool:
    import re

    return re.match(r"^[A-Z][A-Z0-9_]{0,40}$", name) is not None


def compile_table(raw: Any) -> RuleTable:
    """Validate a table given as parsed YAML (a dict) and compile its expressions. Raises TableError listing every problem."""
    if not isinstance(raw, Mapping):
        raise TableError(["the table must be a mapping"])
    try:
        row = TableRow.model_validate(raw)
    except ValidationError as exc:
        problems = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors(include_input=False, include_url=False)]
        raise TableError(problems) from exc
    try:
        canonical_json(raw)
    except (TypeError, ValueError) as exc:
        raise TableError([f"the table holds a value that is not plain JSON data: {exc}"]) from exc
    return _Compiler(row, raw).run()


def load_table(path: Union[str, Path, None] = None) -> RuleTable:
    """Read, validate and compile a rule table file (the shipped S19 table when no path is given)."""
    source = Path(path) if path is not None else DEFAULT_TABLE_PATH
    return compile_table(load_yaml_text(source.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def default_table() -> RuleTable:
    """The shipped S19 rule table, loaded and validated once per process."""
    return load_table()


__all__ = [
    "CompiledFlag", "CompiledLedger", "CompiledOutcome", "CompiledPriorVariants", "CompiledRefusal", "CompiledRerun", "CompiledRule", "CompiledScope",
    "CompiledValue", "DEFAULT_TABLE_PATH", "RuleTable", "TABLE_FORMAT", "TableError", "compile_table", "default_table", "literal_values", "load_table",
    "load_yaml_text",
]
_ = Call, Unary, canonical_json  # imported for the checker's isinstance dispatch and for the JSON-data check
