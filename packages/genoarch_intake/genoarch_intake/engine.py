"""The rule engine: runs the compiled S19 rule table and returns the shipped `genoarch_schema.TriageResult` (task IMP17, S19 backlog task 3).

The engine is the table-driven twin of `genoarch_schema.completeness_triage`. It reads every condition, severity, code, ledger class, rerun reason,
flag and priority from the rule table (`data/s19_rules.yaml`) and evaluates them with the safe expression language; only the assembly of the output
objects (verdict, abstention, requests, feeds) is Python. The equivalence tests compare the canonical JSON of both implementations byte for byte on
the shipped examples and on seeded generated cases.

Pure: the same inputs and table give the same result; no clock, no network, no environment.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Optional

from genoarch_schema import CaseIntake, CaseSpec, TriageConfig, TriageResult, sha256_hex
from genoarch_schema import triage_raw as schema_triage_raw
from genoarch_schema.intake import (
    DEFAULT_CONFIG,
    MESSAGES,
    Feeds,
    LedgerRow,
    PriorVariantRow,
    RerunReason,
    TriageAbstention,
    TriageItem,
    TriageRequest,
)
from pydantic import ValidationError

from .expr import evaluate
from .table import CompiledRule, CompiledValue, RuleTable, default_table

MAX_REFUSAL_PATHS = 20  # the shipped HOLD_SCHEMA result lists at most this many field paths


class EngineError(RuntimeError):
    """The table and the data disagree in a way the loader could not see (for example an expression returned the wrong type)."""


def _pick(rows: tuple[CompiledValue, ...], env: Mapping[str, Any]) -> str:
    """The value of the first row whose condition holds (a row without a condition always holds)."""
    for row in rows:
        if row.when is None or evaluate(row.when, env) is True:
            return row.value
    raise EngineError("no row matched; the loader requires a default last row")


def _as_list(value: Any, what: str) -> list[Any]:
    if not isinstance(value, list):
        raise EngineError(f"{what} did not give a list")
    return value


class RuleEngine:
    """Runs a compiled rule table (the shipped S19 table by default) over a CaseSpec and an optional CaseIntake."""

    def __init__(self, table: Optional[RuleTable] = None) -> None:
        self.table = table if table is not None else default_table()

    # ---- environment -------------------------------------------------------------------------------------------------------------
    def environment(self, case: CaseSpec, intake: CaseIntake, config: TriageConfig) -> dict[str, Any]:
        """The plain-data environment the table's expressions read: `case`, `intake`, `config`, `sets` and the case-level variables."""
        case_view = case.model_dump(mode="python")
        case_view["present_phenotypes"] = list(case.present_phenotypes)
        case_view["absent_phenotypes"] = list(case.absent_phenotypes)
        env: dict[str, Any] = {
            "case": case_view, "intake": intake.model_dump(mode="python"), "config": config.model_dump(mode="python"), "sets": dict(self.table.sets),
        }
        for name, node in self.table.vars:
            env[name] = evaluate(node, env)
        return env

    def scope_elements(self, scope_name: str, env: Mapping[str, Any]) -> list[dict[str, Any]]:
        """For a per-element scope: one environment per element, with the element and the scope's variables bound."""
        scope = self.table.scopes[scope_name]
        if scope.over is None or scope.var is None:
            return [dict(env)]
        out: list[dict[str, Any]] = []
        for element in _as_list(evaluate(scope.over, env), f"scope {scope_name}"):
            local = {**env, scope.var: element}
            for name, node in scope.vars:
                local[name] = evaluate(node, local)
            out.append(local)
        return out

    # ---- checklist ---------------------------------------------------------------------------------------------------------------
    def _run_rule(self, rule: CompiledRule, env: Mapping[str, Any], subject: Optional[str], items: list[TriageItem]) -> None:
        local = dict(env)
        for name, node in rule.vars:
            local[name] = evaluate(node, local)
        for outcome in rule.outcomes:
            if outcome.when is not None and evaluate(outcome.when, local) is not True:
                continue
            subjects: list[Optional[str]] = [subject] if outcome.each is None else list(_as_list(evaluate(outcome.each, local), f"{rule.id} each"))
            for spot in subjects:
                items.append(
                    TriageItem(
                        rule=rule.id, code=outcome.code or rule.code, status=outcome.status, severity=outcome.severity or rule.severity,  # type: ignore[arg-type]
                        subject=spot, consumers=list(rule.consumers),
                    )
                )
            return
        raise EngineError(f"rule {rule.id} has no outcome for this input")

    def checklist(self, env: Mapping[str, Any]) -> list[TriageItem]:
        """Run the plan: every rule in the table's order, per element for per-element scopes."""
        items: list[TriageItem] = []
        for scope_name, rule_ids in self.table.plan:
            scope = self.table.scopes[scope_name]
            for local in self.scope_elements(scope_name, env):
                subject = evaluate(scope.subject, local) if scope.subject is not None else None
                for rule_id in rule_ids:
                    self._run_rule(self.table.rules[rule_id], local, subject, items)
        return items

    # ---- ledger and prior variants -----------------------------------------------------------------------------------------------
    def ledger(self, env: Mapping[str, Any]) -> list[LedgerRow]:
        """One ledger row per prior test: elapsed class, strong negative, basis and restart reasons, all from the table."""
        section = self.table.ledger
        rows: list[LedgerRow] = []
        for local in self.scope_elements(section.scope, env):
            for name, node in section.vars:
                local[name] = evaluate(node, local)
            test = local[self.table.scopes[section.scope].var or "test"]
            local["elapsed_class"] = _pick(section.elapsed_class, local)
            reasons = [
                RerunReason(reason=r.reason, restart_stage=r.restart_stage)  # type: ignore[arg-type]
                for r in section.rerun
                if evaluate(r.when, local) is True
            ]
            rows.append(
                LedgerRow(
                    test_id=test["test_id"], method=test["method"], analysis_scope=test["analysis_scope"], result=test["result"],
                    report_year=test["report_year"], years_elapsed=evaluate(section.years_elapsed, local), elapsed_class=local["elapsed_class"],
                    strong_negative=evaluate(section.strong_negative, local), basis=_pick(section.basis, local), rerun=reasons,  # type: ignore[arg-type]
                )
            )
        return rows

    def prior_variant_rows(self, env: Mapping[str, Any]) -> list[PriorVariantRow]:
        """One row per prior variant: the flags that hold and the priority, all from the table."""
        section = self.table.prior_variants
        rows: list[PriorVariantRow] = []
        for local in self.scope_elements(section.scope, env):
            for name, node in section.vars:
                local[name] = evaluate(node, local)
            variant = local[self.table.scopes[section.scope].var or "pv"]
            flags = [f.flag for f in section.flags if evaluate(f.when, local) is True]
            local["flags"] = flags
            rows.append(
                PriorVariantRow(
                    variant_id=variant["variant_id"], test_id=variant["test_id"], gene=variant["gene"], reported_class=variant["reported_class"],
                    flags=flags, priority=_pick(section.priority, local),  # type: ignore[arg-type]
                )
            )
        return rows

    # ---- refusals ----------------------------------------------------------------------------------------------------------------
    def refusal_paths(self, env: Mapping[str, Any]) -> list[str]:
        """Field paths of the table's cross-object refusals (a prior variant that names a test the ledger does not have)."""
        paths: list[str] = []
        for refusal in self.table.refusals:
            for index, element in enumerate(_as_list(evaluate(refusal.over, env), refusal.id)):
                local = {**env, refusal.var: element, refusal.index: index}
                if evaluate(refusal.when, local) is True:
                    paths.append(refusal.path.replace("{" + refusal.index + "}", str(index)))
        return paths

    # ---- assembly ----------------------------------------------------------------------------------------------------------------
    def verdict(self, items: list[TriageItem]) -> str:
        """The first verdict whose severity has a MISSING item; the table's last entry is the default."""
        missing = {i.severity for i in items if i.status == "MISSING"}
        for verdict, severity in self.table.verdict:
            if severity is None or severity in missing:
                return verdict
        raise EngineError("the verdict list has no default")

    def abstention(self, items: list[TriageItem]) -> Optional[TriageAbstention]:
        """The abstention for the first MISSING BLOCKING item, whose rule names the code."""
        blocking = [i for i in items if i.status == "MISSING" and i.severity == "BLOCKING"]
        if not blocking:
            return None
        code = self.table.rules[blocking[0].rule].abstention_code
        if code is None:
            raise EngineError(f"rule {blocking[0].rule} is BLOCKING but names no abstention code")
        return TriageAbstention(code=code, message=MESSAGES[code])  # type: ignore[arg-type]

    def requests(self, items: list[TriageItem]) -> list[TriageRequest]:
        """One coded request per MISSING or unverified item, de-duplicated by item code, ordered by priority then code."""
        rank = {priority: index for index, priority in enumerate(self.table.priority_order)}
        seen: set[str] = set()
        unique: list[TriageRequest] = []
        for item in items:
            if item.status not in self.table.request_statuses:
                continue
            rule = self.table.rules[item.rule]
            item_code = rule.ask + (f":{item.subject}" if item.subject else "")
            if item_code in seen:
                continue
            seen.add(item_code)
            unique.append(
                TriageRequest(item_code=item_code, rule=item.rule, priority=self.table.priority_by_severity[item.severity], effect=rule.effect)  # type: ignore[arg-type]
            )
        return sorted(unique, key=lambda r: (rank[r.priority], r.item_code))

    def feeds(
        self, case: CaseSpec, intake: CaseIntake, env: Mapping[str, Any], ledger: list[LedgerRow], priors: list[PriorVariantRow], requests: list[TriageRequest]
    ) -> Feeds:
        """The summaries for S01 to S05 and S08 (their shapes are the S19 reference contract's; the S19 note does not specify them separately)."""
        seq = self.table.sets["SEQ_METHODS"]
        unstated = self.table.sets["COVERAGE_UNSTATED"]
        seq_tests = [t for t in case.prior_tests if t.method in seq]
        tests = {t.test_id: t for t in case.prior_tests}
        family = intake.family
        return Feeds(
            s01={
                "may_run": env["n_present"] > 0, "n_present": env["n_present"], "n_absent": len(case.absent_phenotypes),
                "onset_known": case.onset_hpo is not None, "phenotype_source": intake.phenotyping.source, "review_age_years": env["review_age"],
            },
            s02={
                "coverage_ingest_test_ids": [t.test_id for t in seq_tests if t.coverage not in unstated],
                "coverage_unknown_test_ids": [t.test_id for t in seq_tests if t.coverage in unstated],
                "pedigree_declared": family.pedigree in ("DRAWN_ONLY", "STRUCTURED_AVAILABLE"),
            },
            s03={
                "parents_available": family.parents_available, "affected_relatives": family.affected_relatives,
                "parental_consanguinity": family.parental_consanguinity, "pedigree": family.pedigree, "ancestry_status": intake.ancestry_status,
                "prior_negative_test_ids": [row.test_id for row in ledger if row.strong_negative],
            },
            s04={
                "prior_reports": [
                    {
                        "variant_id": v.variant_id, "gene": v.gene, "hgvs_g": v.hgvs_g, "hgvs_c": v.hgvs_c, "reported_class": v.reported_class,
                        "report_year": tests[v.test_id].report_year,
                    }
                    for v in intake.prior_variants
                ]
            },
            s05={
                "tests_done": [
                    {"test_id": r.test_id, "method": r.method, "analysis_scope": r.analysis_scope, "result": r.result, "elapsed_class": r.elapsed_class}
                    for r in ledger
                ],
                "samples": intake.samples.model_dump(), "open_request_codes": [r.item_code for r in requests],
            },
            s08={
                "baseline": [{"test_id": r.test_id, "report_year": r.report_year, "rerun": [x.model_dump() for x in r.rerun]} for r in ledger],
                "prior_variant_ids_high": [p.variant_id for p in priors if p.priority == "HIGH"], "phenotype_review_year": env["review_year"],
            },
        )

    def hold_schema(
        self, paths: list[str], *, case_id: Optional[str], f1_case_ref: Optional[str], spec_hash: Optional[str], intake_hash: Optional[str], supplied: bool
    ) -> TriageResult:
        """A HOLD_SCHEMA result: field paths only, no values, empty checklist and feeds."""
        empty: dict[str, Any] = {}
        return TriageResult(
            case_id=case_id, f1_case_ref=f1_case_ref, spec_hash=spec_hash, intake_hash=intake_hash, intake_supplied=supplied, verdict="HOLD",
            abstention=TriageAbstention(code="HOLD_SCHEMA", message=MESSAGES["HOLD_SCHEMA"], fields=sorted(paths)[:MAX_REFUSAL_PATHS]),
            checklist=[], ledger=[], prior_variants=[], requests=[], feeds=Feeds(s01=empty, s02=empty, s03=empty, s04=empty, s05=empty, s08=empty),
        )

    # ---- public entry points -----------------------------------------------------------------------------------------------------
    def triage(self, case: CaseSpec, intake: Optional[CaseIntake] = None, *, config: TriageConfig = DEFAULT_CONFIG) -> TriageResult:
        """The table-driven equivalent of `genoarch_schema.completeness_triage`: same inputs, same output, byte for byte."""
        supplied = intake is not None
        effective = intake if intake is not None else CaseIntake.unknown(case.created_year)
        intake_hash = "sha256:" + sha256_hex(effective)
        env = self.environment(case, effective, config)
        refused = self.refusal_paths(env)
        if refused:
            return self.hold_schema(
                refused, case_id=case.case_id, f1_case_ref=case.f1_case_ref, spec_hash=case.spec_hash(), intake_hash=intake_hash, supplied=supplied
            )
        items = self.checklist(env)
        ledger = self.ledger(env)
        priors = self.prior_variant_rows(env)
        requests = self.requests(items)
        return TriageResult(
            case_id=case.case_id, f1_case_ref=case.f1_case_ref, spec_hash=case.spec_hash(), intake_hash=intake_hash, intake_supplied=supplied,
            verdict=self.verdict(items),  # type: ignore[arg-type]
            abstention=self.abstention(items), checklist=items, ledger=ledger, prior_variants=priors, requests=requests,
            feeds=self.feeds(case, effective, env, ledger, priors, requests),
        )

    def triage_raw(self, raw_case: Mapping[str, Any], raw_intake: Optional[Mapping[str, Any]] = None, *, config: TriageConfig = DEFAULT_CONFIG) -> TriageResult:
        """Validate raw dictionaries, then `triage`. A schema failure is reported by the shipped `triage_raw` (field paths only, never values)."""
        try:
            case = CaseSpec.model_validate(raw_case)
            intake = CaseIntake.model_validate(raw_intake) if raw_intake is not None else None
        except ValidationError:
            return schema_triage_raw(raw_case, raw_intake, config=config)
        return self.triage(case, intake, config=config)


def triage(case: CaseSpec, intake: Optional[CaseIntake] = None, *, config: TriageConfig = DEFAULT_CONFIG, table: Optional[RuleTable] = None) -> TriageResult:
    """Triage with the shipped rule table (or `table`). See `RuleEngine.triage`."""
    return RuleEngine(table).triage(case, intake, config=config)


def triage_raw(
    raw_case: Mapping[str, Any], raw_intake: Optional[Mapping[str, Any]] = None, *, config: TriageConfig = DEFAULT_CONFIG, table: Optional[RuleTable] = None
) -> TriageResult:
    """Raw-dictionary triage with the shipped rule table (or `table`). See `RuleEngine.triage_raw`."""
    return RuleEngine(table).triage_raw(raw_case, raw_intake, config=config)


__all__ = ["EngineError", "RuleEngine", "triage", "triage_raw"]
